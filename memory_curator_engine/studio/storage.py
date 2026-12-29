"""Tenant-scoped, append-only transitions. No media, paths or model credentials in SQL."""

import hashlib
import json
from uuid import UUID

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from ..operations.postgres_identity import Hold
from ..persistence.engine import _migration


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def install(pg):
    """Isolated development migration. Never upgrade an active release here."""
    from .governance import migrate

    ident = pg.inspect_cluster()
    with _migration(pg, ident) as db:
        if db.exec_driver_sql("SELECT to_regnamespace('mc_studio')").scalar():
            versions = (
                db.exec_driver_sql("SELECT version_num FROM mc_studio.alembic_version")
                .scalars()
                .all()
            )
            if versions == ["studio_002"]:
                return
            if versions != ["studio_001"]:
                raise Hold("studio_schema_skew")
            if pg.journal.active_generation or (pg.root / "state/active.json").exists():
                raise Hold("upgrade_required")
            migrate(db)
            return
        if pg.journal.active_generation or (pg.root / "state/active.json").exists():
            raise Hold("upgrade_required")
        op = Operations(MigrationContext.configure(db))
        op.execute("CREATE SCHEMA mc_studio")
        op.execute(
            "CREATE TABLE mc_studio.alembic_version(version_num varchar(32) PRIMARY KEY)"
        )
        op.execute("INSERT INTO mc_studio.alembic_version VALUES ('studio_001')")
        op.execute("""CREATE TABLE mc_studio.events (
            tenant uuid NOT NULL, production uuid NOT NULL, product text NOT NULL,
            revision integer NOT NULL CHECK(revision>0), stage text NOT NULL,
            fingerprint text NOT NULL CHECK(fingerprint ~ '^[a-f0-9]{64}$'),
            payload jsonb NOT NULL, recorded timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(tenant,production,product,revision))""")
        op.execute("""CREATE TABLE mc_studio.memory(
            tenant uuid NOT NULL, experience uuid NOT NULL, asset uuid NOT NULL,
            kind text NOT NULL CHECK(kind IN ('personal','experiential','editorial','working')),
            provenance text NOT NULL, snapshot text NOT NULL, content text NOT NULL,
            embedding public.vector(3) NOT NULL, document tsvector GENERATED ALWAYS AS
            (to_tsvector('pg_catalog.simple',content)) STORED,
            PRIMARY KEY(tenant,experience,asset,kind,provenance,snapshot))""")
        for table in ("events", "memory"):
            name = "mc_studio." + table
            op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
            op.execute(f"""CREATE POLICY tenant_scope ON {name}
              USING(tenant=CAST(NULLIF(current_setting('mc.tenant',true),'') AS uuid))
              WITH CHECK(tenant=CAST(NULLIF(current_setting('mc.tenant',true),'') AS uuid))""")
            op.execute(f"GRANT SELECT,INSERT ON {name} TO mc_app_runtime")
        op.execute("GRANT DELETE ON mc_studio.memory TO mc_app_runtime")
        op.execute("GRANT USAGE ON SCHEMA mc_studio TO mc_app_runtime")
        migrate(db)


class Store:
    def __init__(self, runtime, tenant: UUID):
        if type(tenant) is not UUID:
            raise Hold("tenant_required")
        self.runtime = runtime
        self.tenant = tenant

    def _run(self, fn):
        def scoped(db):
            db.execute(
                text("SELECT set_config('mc.tenant',:tenant,true)"),
                {"tenant": str(self.tenant)},
            )
            return fn(db)

        return self.runtime._transaction(scoped)

    def latest(self, production, product):
        return self._run(
            lambda db: (
                db.execute(
                    text("""SELECT revision,stage,payload,fingerprint
            FROM mc_studio.events WHERE production=:id AND product=:product ORDER BY revision DESC LIMIT 1"""),
                    {"id": production, "product": product},
                )
                .mappings()
                .first()
            )
        )

    def previous_draft(self, operation, product, parent, plan):
        """Find a sibling's exact input revision under the tenant RLS policy."""
        return self._run(
            lambda db: (
                db.execute(
                    text("""
            SELECT d.production,d.payload FROM mc_studio.events d
            JOIN mc_studio.events r USING(tenant,production,product)
            WHERE d.production<>:key AND d.product=:product
            AND d.stage='draft' AND d.revision=2
            AND r.revision=1 AND r.stage='requested'
            AND r.payload->>'parent'=:parent AND r.payload->>'plan'=:plan
            AND EXISTS (SELECT 1 FROM mc_studio.events checks
                WHERE checks.production=d.production AND checks.tenant=d.tenant
                AND checks.product=:checks AND checks.stage='assessed'
                AND checks.payload->>'revision'=d.payload->>'revision')
            ORDER BY d.recorded DESC LIMIT 1"""),
                    {
                        "key": operation,
                        "product": product,
                        "checks": "checks-" + product,
                        "parent": parent,
                        "plan": plan,
                    },
                )
                .mappings()
                .first()
            )
        )

    def append(self, production, product, revision, stage, payload):
        fingerprint = digest([stage, payload])
        args = {
            "tenant": self.tenant,
            "id": production,
            "product": product,
            "revision": revision,
            "stage": stage,
            "digest": fingerprint,
            "payload": json.dumps(payload),
        }

        def write(db):
            db.execute(
                text("""INSERT INTO mc_studio.events
            (tenant,production,product,revision,stage,fingerprint,payload)
            SELECT :tenant,:id,:product,:revision,:stage,:digest,CAST(:payload AS jsonb)
            WHERE :revision=1 OR EXISTS(SELECT 1 FROM mc_studio.events WHERE
                production=:id AND product=:product AND revision=:revision-1)
            ON CONFLICT DO NOTHING"""),
                args,
            )
            actual = db.execute(
                text("""SELECT fingerprint FROM mc_studio.events WHERE
                production=:id AND product=:product AND revision=:revision"""),
                args,
            ).scalar()
            if actual != fingerprint:
                raise Hold("stale_revision")
            return actual

        return self._run(write)

    def remember(self, experience, asset, kind, model, snapshot, content, vector):
        args = {
            "tenant": self.tenant,
            "experience": experience,
            "asset": asset,
            "kind": kind,
            "model": model,
            "snapshot": snapshot,
            "content": content,
            "vector": json.dumps(vector, allow_nan=False),
        }
        return self._run(
            lambda db: db.execute(
                text("""INSERT INTO mc_studio.memory
          (tenant,experience,asset,kind,provenance,snapshot,content,embedding,expires)
          SELECT :tenant,:experience,:asset,:kind,:model,:snapshot,:content,CAST(:vector AS public.vector),now()+interval '30 days'
          WHERE NOT EXISTS (SELECT 1 FROM mc_studio.memory WHERE tenant=:tenant AND experience=:experience AND provenance='derived-retention-v1')
          ON CONFLICT DO NOTHING RETURNING asset"""),
                args,
            ).scalar()
        )

    def search(self, experience, kind, model, query, vector):
        return self._run(
            lambda db: db.execute(
                text("""SELECT asset,snapshot,content FROM mc_studio.memory
            WHERE tenant=:tenant AND experience=:experience AND kind=:kind AND provenance=:model
            AND (kind NOT IN ('working','experiential') OR expires>now())
            ORDER BY ts_rank(document,CASE WHEN :model LIKE 'scene-presence-v1/%'
                THEN websearch_to_tsquery('simple',:query)
                ELSE plainto_tsquery('simple',:query) END)+
            1/(1+(embedding OPERATOR(public.<->) CAST(:vector AS public.vector))) DESC,asset LIMIT 12"""),
                {
                    "experience": experience,
                    "kind": kind,
                    "model": model,
                    "tenant": self.tenant,
                    "query": query,
                    "vector": json.dumps(vector),
                },
            ).all()
        )

    def forget(self, experience, asset):
        return self._run(
            lambda db: (
                db.execute(
                    text("""DELETE FROM mc_studio.memory
            WHERE experience=:experience AND asset=:asset"""),
                    {"experience": experience, "asset": asset},
                ).rowcount
            )
        )

    def preference(self, experience, provenance, replacement=...):
        """A replaceable, tenant-scoped preference, never appended to the immutable ledger."""
        from uuid import uuid5

        asset = uuid5(experience, provenance)
        params = {
            "experience": experience,
            "asset": asset,
            "tenant": self.tenant,
            "model": provenance,
        }
        where = "tenant=:tenant AND experience=:experience AND asset=:asset AND kind='personal' AND provenance=:model"

        def transaction(db):
            if replacement is not ...:
                db.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,0))"),
                    {"scope": digest([self.tenant.hex, experience.hex, provenance])},
                )
                db.execute(text("DELETE FROM mc_studio.memory WHERE " + where), params)
                if replacement is not None:
                    db.execute(
                        text("""INSERT INTO mc_studio.memory
                    (tenant,experience,asset,kind,provenance,snapshot,content,embedding)
                    VALUES (:tenant,:experience,:asset,'personal',:model,'current',:content,CAST('[0,0,0]' AS public.vector))"""),
                        {**params, "content": json.dumps(replacement, allow_nan=False)},
                    )
            value = db.execute(
                text("SELECT content FROM mc_studio.memory WHERE " + where), params
            ).scalar_one_or_none()
            return json.loads(value) if value else None

        return self._run(transaction)

    def examples(self):
        """Two matching examples prove consensus. Keep every distinct veto."""
        return self._run(
            lambda db: [
                json.loads(row)
                for row in db.execute(
                    text("""
          SELECT content FROM (
              SELECT content, row_number() OVER (PARTITION BY content ORDER BY experience) AS vote
              FROM mc_studio.memory WHERE tenant=:tenant
              AND kind='personal' AND provenance='editor-example-v1' AND snapshot='current'
          ) examples WHERE vote<=2 ORDER BY content,vote"""),
                    {"tenant": self.tenant},
                ).scalars()
            ]
        )

    def sync_projection(self, experience, product, rows):
        """Atomically reconcile one product's replaceable, tenant-local search index."""
        provenance = "scene-presence-v1/" + product
        params = {"tenant": self.tenant, "experience": experience, "model": provenance}

        def sync(db):
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
                {"scope": digest([self.tenant.hex, experience.hex, provenance])},
            )
            where = "tenant=:tenant AND experience=:experience AND kind='experiential' AND provenance=:model"
            current = dict(
                db.execute(
                    text("SELECT asset,snapshot FROM mc_studio.memory WHERE " + where),
                    params,
                ).all()
            )
            stale = [
                {**params, "asset": key}
                for key, revision in current.items()
                if key not in rows or rows[key][0] != revision
            ]
            if stale:
                db.execute(
                    text(
                        "DELETE FROM mc_studio.memory WHERE "
                        + where
                        + " AND asset=:asset"
                    ),
                    stale,
                )
            new = [
                {
                    **params,
                    "asset": key,
                    "snapshot": revision,
                    "content": content,
                    "vector": json.dumps(vector, allow_nan=False),
                }
                for key, (revision, content, vector) in rows.items()
                if current.get(key) != revision
            ]
            if new:
                db.execute(
                    text("""INSERT INTO mc_studio.memory
                (tenant,experience,asset,kind,provenance,snapshot,content,embedding,expires)
                SELECT :tenant,:experience,:asset,'experiential',:model,:snapshot,:content,CAST(:vector AS public.vector),now()+interval '30 days'
                WHERE NOT EXISTS (SELECT 1 FROM mc_studio.memory WHERE tenant=:tenant AND experience=:experience AND provenance='derived-retention-v1')"""),
                    new,
                )
            return len(stale), len(new)

        return self._run(sync)
