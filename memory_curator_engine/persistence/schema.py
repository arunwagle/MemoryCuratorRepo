"""Initialize one release-pinned application schema under C05 ownership."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from ..operations.postgres_identity import Hold, atomic, read
from .engine import Runtime, _migration

TARGET = "0001_probe"
ASSETS = {
    "env.py": "0e9f87dc331cd676f695a2c78fe082480990b5d0b52fa11f8c03bb75322801bb",
    "versions/0001_probe.py": "f2ba3b888cc589b479fe79363b9339c488bad7a1bcd78abf7af0a4d696613111",
}
SOURCE = Path(__file__).parent / "migrations"


def _config(journal, manifest, directory):
    # Rebind the exact C04 manifest bytes to the sealed C05 generation.
    if hashlib.sha256(manifest).hexdigest() != journal.manifest_sha256:
        raise Hold("schema_manifest_mismatch")
    release = json.loads(manifest)
    if (
        release["Requires"]["ApplicationSchema"] != TARGET
        or release["Release"] != journal.release
        or release["SHA256"] != journal.artifact_sha256
    ):
        raise Hold("schema_release_mismatch")
    if SOURCE.resolve() != SOURCE or (SOURCE / "versions").is_symlink():
        raise Hold("schema_assets_changed")
    files = {
        p.relative_to(SOURCE).as_posix()
        for p in SOURCE.rglob("*")
        if "__pycache__" not in p.parts and (p.is_symlink() or not p.is_dir())
    }
    if files != set(ASSETS) | {"__init__.py", "versions/__init__.py"}:
        raise Hold("schema_assets_changed")
    (directory / "versions").mkdir()
    for name, expected in ASSETS.items():
        path = SOURCE / name
        if path.is_symlink():
            raise Hold("schema_assets_changed")
        content = path.read_bytes()
        if (
            hashlib.sha256(content).hexdigest() != expected
            or release["Files"]["migrations/" + name]["SHA256"] != expected
        ):
            raise Hold("schema_assets_changed")
        (directory / name).write_bytes(content)
    config = Config()
    config.set_main_option("script_location", str(directory).replace("%", "%%"))
    if ScriptDirectory.from_config(config).get_heads() != [TARGET]:
        raise Hold("schema_heads_mismatch")
    return config


def check_schema(db):
    """Inspect the application portion only, under the migration owner."""
    sql = db.exec_driver_sql
    if sql("SELECT version_num FROM mc_probe.alembic_version").scalars().all() != [
        TARGET
    ]:
        raise Hold("schema_revision_mismatch")
    if sql("""SELECT current_database(), current_user,
            (SELECT extversion FROM pg_extension WHERE extname='vector'),
            has_schema_privilege('mc_app_runtime','mc_probe','USAGE'),
            has_schema_privilege('mc_app_runtime','mc_probe','CREATE'),
            has_table_privilege('mc_app_runtime','mc_probe.alembic_version',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'),
            has_table_privilege('mc_app_runtime','mc_probe.operations','SELECT'),
            has_table_privilege('mc_app_runtime','mc_probe.operations','INSERT'),
            has_table_privilege('mc_app_runtime','mc_probe.operations',
                'UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')""").one() != (
        "memorycurator",
        "mc_app_owner",
        "0.6.2",
        True,
        False,
        False,
        True,
        True,
        False,
    ):
        raise Hold("schema_access_mismatch")
    # Detect drift even when the version row was left intact.
    rows = sql("""SELECT c.relname,c.relkind,c.relowner::regrole::text,c.relacl::text,
        a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,
        pg_get_expr(d.adbin,d.adrelid)
        FROM pg_class c LEFT JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0
        LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
        WHERE c.relnamespace='mc_probe'::regnamespace ORDER BY c.relname,a.attnum""").all()
    constraints = sql("""SELECT conname,pg_get_constraintdef(oid)
        FROM pg_constraint WHERE connamespace='mc_probe'::regnamespace ORDER BY conname""").all()
    return hashlib.sha256(
        json.dumps([tuple(r) for r in rows + constraints]).encode()
    ).hexdigest()


def _install(pg, ident, config):
    marker = pg.root / "state/application-schema.json"
    identity = [ident.installation, ident.system, pg.journal.manifest_sha256, TARGET]
    with _migration(pg, ident) as db:
        exists = db.exec_driver_sql(
            "SELECT to_regnamespace('mc_probe') IS NOT NULL"
        ).scalar_one()
        previous = json.loads(read(marker)) if os.path.lexists(marker) else None
        if exists:
            fingerprint = check_schema(db)
            if previous not in [
                identity + [status, fingerprint] for status in ("pending", "ready")
            ]:
                raise Hold("schema_identity_mismatch")
        else:
            if pg.journal.active_generation or (
                previous is not None and previous[:-1] != identity + ["pending"]
            ):
                raise Hold("schema_missing")
            db.exec_driver_sql("CREATE SCHEMA mc_probe AUTHORIZATION mc_app_owner")
            config.attributes["connection"] = db
            command.upgrade(config, TARGET)
            fingerprint = check_schema(db)
            atomic(marker, json.dumps(identity + ["pending", fingerprint]).encode())
    ready = identity + ["ready", fingerprint]
    if previous != ready:
        atomic(marker, json.dumps(ready).encode())


def prepare_application(pg, manifest: bytes) -> Runtime:
    """Coordinator entry point. Only the returned runtime outlives the lease."""
    try:
        with TemporaryDirectory() as directory:
            config = _config(pg.journal, manifest, Path(directory))
            ident = pg.ensure_cluster()
            _install(pg, ident, config)
        runtime = Runtime(pg, ident)
        try:
            runtime._transaction(
                lambda db: db.exec_driver_sql(
                    "SELECT operation_id FROM mc_probe.operations LIMIT 0"
                )
            )
        except Exception:
            runtime.close()
            raise
        return runtime
    except Hold:
        raise
    except Exception:  # noqa: BLE001 - coordinator must never expose driver details
        raise Hold("application_setup_failed") from None
