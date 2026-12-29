"""Private studio retention and shared production reservations."""

import json
import math
import re

from sqlalchemy import text

from .storage import Hold, digest

RETENTION = "derived-retention-v1"
MAX_DISK_MIB = 256 * 1024
MAX_SECONDS = 3 * 6 * 5400


def migrate(db):
    # ALTER sets an initial timestamp for existing tenants under forced RLS.
    # Only derived rows expire. Explicit user controls and privacy settings persist.
    db.exec_driver_sql("""ALTER TABLE mc_studio.memory ADD COLUMN expires
        timestamptz NOT NULL DEFAULT (now()+interval '30 days')""")
    db.exec_driver_sql("""CREATE TABLE mc_studio.scene_vectors(
        tenant uuid NOT NULL,experience uuid NOT NULL,product text NOT NULL,
        moment text NOT NULL, frame text NOT NULL, model text NOT NULL,
        embedding public.vector(512) NOT NULL, expires timestamptz NOT NULL,
        PRIMARY KEY(tenant,experience,product,moment))""")
    db.exec_driver_sql("ALTER TABLE mc_studio.scene_vectors ENABLE ROW LEVEL SECURITY")
    db.exec_driver_sql("ALTER TABLE mc_studio.scene_vectors FORCE ROW LEVEL SECURITY")
    db.exec_driver_sql("""CREATE POLICY tenant_scope ON mc_studio.scene_vectors
        USING(tenant=CAST(NULLIF(current_setting('mc.tenant',true),'') AS uuid))
        WITH CHECK(tenant=CAST(NULLIF(current_setting('mc.tenant',true),'') AS uuid))""")
    db.exec_driver_sql(
        "GRANT SELECT,INSERT,DELETE ON mc_studio.scene_vectors TO mc_app_runtime"
    )
    db.exec_driver_sql("UPDATE mc_studio.alembic_version SET version_num='studio_002'")


def lock(db, scope):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,0))"),
        {"scope": digest(scope)},
    )


def retention(store, experience, request=None):
    """Erase derived data and opted-in learning, preserving privacy policy and audit."""
    if request is not None and (
        type(request) is not dict
        or set(request) != {"memory"}
        or request["memory"] not in ("forget", "resume", "inspect")
    ):
        raise Hold("invalid_preferences")
    action = (request or {}).get("memory", "inspect")
    args = {"tenant": store.tenant, "exp": experience, "model": RETENTION}

    def transaction(db):
        lock(db, [store.tenant.hex, experience.hex, "retention"])
        db.execute(
            text(
                "DELETE FROM mc_studio.memory WHERE tenant=:tenant AND kind IN ('working','experiential') AND expires<=now()"
            ),
            args,
        )
        db.execute(
            text(
                "DELETE FROM mc_studio.scene_vectors WHERE tenant=:tenant AND expires<=now()"
            ),
            args,
        )
        if action == "forget":
            db.execute(
                text("""DELETE FROM mc_studio.memory WHERE tenant=:tenant AND experience=:exp
                AND (kind IN ('working','experiential') OR provenance='editor-example-v1')"""),
                args,
            )
            db.execute(
                text(
                    "DELETE FROM mc_studio.scene_vectors WHERE tenant=:tenant AND experience=:exp"
                ),
                args,
            )
            db.execute(
                text("""INSERT INTO mc_studio.memory
            (tenant,experience,asset,kind,provenance,snapshot,content,embedding)
            VALUES (:tenant,:exp,:exp,'personal',:model,'current','disabled',CAST('[0,0,0]' AS public.vector))
            ON CONFLICT DO NOTHING"""),
                args,
            )
        if action == "resume":
            db.execute(
                text(
                    "DELETE FROM mc_studio.memory WHERE tenant=:tenant AND experience=:exp AND provenance=:model"
                ),
                args,
            )
        enabled = db.execute(
            text("""SELECT NOT EXISTS(SELECT 1 FROM mc_studio.memory
        WHERE tenant=:tenant AND experience=:exp AND provenance=:model)"""),
            args,
        ).scalar_one()
        return {
            "enabled": enabled,
            "days": 30,
            "vectors": db.execute(
                text(
                    "SELECT count(*) FROM mc_studio.scene_vectors WHERE tenant=:tenant AND experience=:exp"
                ),
                args,
            ).scalar_one(),
        }

    return store._run(transaction)


def scenes(store, experience, product, model, rows, anchor):
    """Replace one bounded working set atomically. Return only same-collection references."""
    from .semantic import REVISION

    if (
        product not in ("timeline", "documentary", "reels")
        or model != REVISION
        or not 1 <= len(rows) <= 256
        or anchor not in rows
    ):
        raise Hold("invalid_projection")
    args = {
        "tenant": store.tenant,
        "exp": experience,
        "product": product,
        "model": model,
        "anchor": anchor,
    }
    batch = []
    for moment, (frame, v) in rows.items():
        if (
            not re.fullmatch(r"[a-f0-9]{16}-[0-9]+", moment)
            or not re.fullmatch("[a-f0-9]{64}", frame)
            or len(v) != 512
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in v)
            or abs(math.hypot(*v) - 1) > 0.001
        ):
            raise Hold("invalid_projection")
        batch.append(
            {
                **args,
                "moment": moment,
                "frame": frame,
                "vector": json.dumps(v, allow_nan=False),
            }
        )

    def transaction(db):
        lock(db, [store.tenant.hex, experience.hex, "retention"])
        if db.execute(
            text(
                "SELECT 1 FROM mc_studio.memory WHERE tenant=:tenant AND experience=:exp AND provenance=:marker"
            ),
            {**args, "marker": RETENTION},
        ).first():
            raise Hold("memory_disabled")
        where = "tenant=:tenant AND experience=:exp AND product=:product"
        db.execute(
            text(
                "DELETE FROM mc_studio.scene_vectors WHERE "
                + where
                + " AND (model<>:model OR NOT (moment=ANY(:ids)) OR expires<=now())"
            ),
            {**args, "ids": list(rows)},
        )
        db.execute(
            text(
                "DELETE FROM mc_studio.scene_vectors WHERE "
                + where
                + " AND moment=:moment AND frame<>:frame"
            ),
            batch,
        )
        db.execute(
            text("""INSERT INTO mc_studio.scene_vectors
        (tenant,experience,product,moment,frame,model,embedding,expires)
        VALUES (:tenant,:exp,:product,:moment,:frame,:model,CAST(:vector AS public.vector),now()+interval '30 days')
        ON CONFLICT DO NOTHING"""),
            batch,
        )
        return list(
            db.execute(
                text("""SELECT b.moment FROM mc_studio.scene_vectors a JOIN mc_studio.scene_vectors b
          USING(tenant,experience,product,model) WHERE a.tenant=:tenant AND a.experience=:exp AND a.product=:product
          AND a.model=:model AND a.moment=:anchor AND b.moment<>:anchor AND b.expires>now()
          ORDER BY a.embedding OPERATOR(public.<=>) b.embedding,b.moment LIMIT 3"""),
                args,
            ).scalars()
        )

    return store._run(transaction)


def reserve(store, parent, claims):
    """One reservation per distinct per-product edit. Replay does not consume revisions."""
    from .policy import Limits

    args = {"tenant": store.tenant, "parent": parent, "stream": "production-budget-v1"}

    def transaction(db):
        lock(db, [store.tenant.hex, parent.hex, "budget"])
        rows = list(
            db.execute(
                text("""SELECT payload FROM mc_studio.events
          WHERE tenant=:tenant AND production=:parent AND product=:stream ORDER BY revision"""),
                args,
            ).scalars()
        )
        for product, (revision, mib) in sorted(claims.items()):
            if (
                product
                not in (
                    "albums",
                    "capsule",
                    "slideshows",
                    "timeline",
                    "documentary",
                    "reels",
                )
                or type(mib) is not int
                or mib <= 0
                or not re.fullmatch("[a-f0-9]{64}", revision)
            ):
                raise Hold("budget_exceeded")
            previous = [r for r in rows if r["product"] == product]
            if any(r["edit"] == revision for r in previous):
                continue
            limits = Limits()
            revision_cap = (
                limits.reel_revisions if product == "reels" else limits.revisions
            )
            if (
                len(previous) >= revision_cap
                or sum(r["disk_mib"] for r in rows) + mib > MAX_DISK_MIB
                or sum(r["seconds"] for r in rows) + Limits().seconds > MAX_SECONDS
            ):
                raise Hold("budget_exceeded")
            payload = {
                "product": product,
                "edit": revision,
                "disk_mib": mib,
                "seconds": Limits().seconds,
                "tokens": 0,
                "nano_usd": 0,
            }
            rows.append(payload)
            db.execute(
                text("""INSERT INTO mc_studio.events (tenant,production,product,revision,stage,fingerprint,payload)
            VALUES (:tenant,:parent,:stream,:rev,'reserved',:hash,CAST(:data AS jsonb))"""),
                {
                    **args,
                    "rev": len(rows),
                    "hash": digest(["reserved", payload]),
                    "data": json.dumps(payload),
                },
            )
        return len(rows)

    return store._run(transaction)
