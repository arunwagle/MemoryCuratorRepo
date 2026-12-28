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
    ident = pg.inspect_cluster()
    with _migration(pg, ident) as db:
        if db.exec_driver_sql("SELECT to_regnamespace('mc_studio')").scalar():
            if db.exec_driver_sql(
                "SELECT version_num FROM mc_studio.alembic_version"
            ).scalars().all() != ["studio_001"]:
                raise Hold("studio_schema_skew")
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
          (tenant,experience,asset,kind,provenance,snapshot,content,embedding)
          VALUES(:tenant,:experience,:asset,:kind,:model,:snapshot,:content,CAST(:vector AS public.vector))
          ON CONFLICT DO NOTHING RETURNING asset"""),
                args,
            ).scalar()
        )

    def search(self, experience, kind, model, query, vector):
        return self._run(
            lambda db: db.execute(
                text("""SELECT asset,snapshot,content FROM mc_studio.memory
            WHERE experience=:experience AND kind=:kind AND provenance=:model
            ORDER BY ts_rank(document,plainto_tsquery('simple',:query))+
            1/(1+(embedding OPERATOR(public.<->) CAST(:vector AS public.vector))) DESC,asset LIMIT 12"""),
                {
                    "experience": experience,
                    "kind": kind,
                    "model": model,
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
