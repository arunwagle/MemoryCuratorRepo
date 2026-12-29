"""Native hosts, disposable C07 fixture. No user data or real keychain."""

import fcntl
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.operations.credentials import CredentialHold
from memory_curator_engine.operations.locking import coordinator
from memory_curator_engine.operations.postgres import Postgres
from memory_curator_engine.operations.postgres_identity import Hold
from memory_curator_engine.operations.postgres_roles import STORES

ROOT = Path(__file__).resolve().parents[2]
SOURCE = os.environ.get("MC_TEST_PG")


class Vault:
    def __init__(self):
        self.items = {}

    def add(self, reference, value):
        if reference in self.items:
            raise CredentialHold("duplicate")
        self.items[reference] = value

    def get(self, reference):
        if reference not in self.items:
            raise CredentialHold("missing")
        return self.items[reference]


@unittest.skipUnless(
    SOURCE
    and (platform.system(), platform.machine())
    in {("Darwin", "arm64"), ("Linux", "x86_64")},
    "set MC_TEST_PG to the verified native fixture",
)
class ClusterCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="C07 private ")
        self.root = Path(self.temp.name).resolve()
        state = self.root / "state"
        state.mkdir(mode=0o700)
        from memory_curator_engine.persistence.schema import ASSETS, TARGET

        self.manifest = json.dumps(
            {
                "Release": 1,
                "SHA256": "c" * 64,
                "Requires": {"ApplicationSchema": TARGET},
                "Files": {"migrations/" + k: {"SHA256": v} for k, v in ASSETS.items()},
            }
        ).encode()
        manifest_digest = hashlib.sha256(self.manifest).hexdigest()
        journal = {
            "schema_version": 1,
            "installation_id": "a" * 32,
            "revision": 4,
            "active_generation": "",
            "previous_generation": "",
            "candidate_generation": "b" * 32,
            "phase": "staged",
            "artifact_sha256": "c" * 64,
            "manifest_sha256": manifest_digest,
            "release": 1,
        }
        path = state / "installation.json"
        path.write_text(json.dumps(journal, separators=(",", ":")))
        path.chmod(0o600)
        self.runtime = self.root / "runtimes" / ("b" * 32) / "postgres"
        shutil.copytree(SOURCE, self.runtime)
        marker = self.runtime.parent / "generation.json"
        marker.write_text(
            json.dumps(
                ["a" * 32, "b" * 32, manifest_digest, "c" * 64], separators=(",", ":")
            )
        )
        marker.chmod(0o400)
        for name in ("loopback.cnf", "pg_hba.conf"):
            shutil.copy(ROOT / "deploy/local/postgres" / name, self.runtime / name)
        self.vault = Vault()
        lock = os.open(state / "installation.lock", os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX)
        self.lease = coordinator(lock, os.open(state, os.O_RDONLY), "a" * 32, 4)
        self.lease.__enter__()
        self.addCleanup(self.lease.__exit__, None, None, None)
        self.pg = Postgres(self.root, self.vault)
        self.addCleanup(self.stop)

    def stop(self):
        # Clean up exclusively the server launched inside this throwaway root.
        if (self.pg.data / "postmaster.pid").exists():
            subprocess.run(
                [
                    self.pg.bin / "pg_ctl",
                    "-D",
                    self.pg.data,
                    "-m",
                    "fast",
                    "-w",
                    "stop",
                ],
                check=True,
                capture_output=True,
                timeout=20,
            )
        self.temp.cleanup()

    def application(self):
        from memory_curator_engine.persistence.schema import prepare_application

        runtime = prepare_application(self.pg, self.manifest)
        self.addCleanup(runtime.close)
        return runtime

    def sample(self):
        from uuid import uuid4

        from memory_curator_engine.persistence.probe import Probe, Reference

        def file(name, data):
            path = self.root / name
            path.write_bytes(data)
            return Reference(
                uuid4(), len(data), hashlib.sha256(path.read_bytes()).hexdigest()
            )

        return Probe(
            uuid4(),
            file("original", b"original-media\x00"),
            file("render", b"rendered-media"),
            "sunny mountain",
            (1, 2, 3),
        )


class Contracts(ClusterCase):
    def test_schema(self):
        import psycopg
        from alembic import command

        from memory_curator_engine.persistence import schema
        from memory_curator_engine.persistence.engine import _migration

        pg = self.pg
        ident = pg.ensure_cluster()
        with self.assertRaisesRegex(Hold, "manifest_mismatch"):
            schema.prepare_application(pg, self.manifest + b" ")
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "assets"
            shutil.copytree(schema.SOURCE, copy)
            with patch.object(schema, "SOURCE", copy):
                extra = copy / "versions/0002_extra.py"
                extra.write_text("raise AssertionError")
                with self.assertRaisesRegex(Hold, "assets_changed"):
                    self.application()
                extra.unlink()
                (copy / "env.py").write_text("raise AssertionError")
                with self.assertRaisesRegex(Hold, "assets_changed"):
                    self.application()

        upgrade = command.upgrade

        def interrupted(*args):
            upgrade(*args)
            raise OSError

        with patch.object(command, "upgrade", interrupted), self.assertRaises(Hold):
            self.application()
        with _migration(pg, ident) as db:
            self.assertIsNone(
                db.exec_driver_sql("SELECT to_regnamespace('mc_probe')").scalar()
            )
            with ThreadPoolExecutor(1) as pool:

                def compete():
                    with _migration(pg, ident):
                        return True

                future = pool.submit(compete)
                from sqlalchemy.exc import OperationalError

                with self.assertRaises(OperationalError) as timeout:
                    future.result(timeout=8)
                self.assertEqual(timeout.exception.orig.sqlstate, "55P03")
        # SQL committed, but the ready marker was never acknowledged.
        atomic = schema.atomic

        def fail_ready(path, data):
            if json.loads(data)[-2] == "ready":
                raise OSError
            atomic(path, data)

        with patch.object(schema, "atomic", fail_ready), self.assertRaises(Hold):
            self.application()
        with patch.object(command, "upgrade", side_effect=AssertionError):
            self.application()
            self.application()
        with pg.runtime_connection("memorycurator") as app:
            for sql in (
                "CREATE TABLE mc_probe.forbidden(id int)",
                "DELETE FROM mc_probe.alembic_version",
                "DELETE FROM mc_probe.operations",
                "SET ROLE mc_app_owner",
            ):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    app.execute(sql)
        with _migration(pg, ident) as db:
            db.exec_driver_sql(
                "INSERT INTO mc_probe.alembic_version VALUES ('unexpected')"
            )
        with self.assertRaisesRegex(Hold, "revision_mismatch"):
            self.application()
        with _migration(pg, ident) as db:
            db.exec_driver_sql(
                "DELETE FROM mc_probe.alembic_version WHERE version_num='unexpected'"
            )
            db.exec_driver_sql(
                "UPDATE mc_probe.alembic_version SET version_num='future'"
            )
        with self.assertRaisesRegex(Hold, "revision_mismatch"):
            self.application()
        with _migration(pg, ident) as db:
            db.exec_driver_sql("DROP SCHEMA mc_probe CASCADE")
        with self.assertRaisesRegex(Hold, "schema_missing"):
            self.application()

    def test_l17(self):
        """Application rows only. Workflow payload and manifest checks follow later."""
        from dataclasses import replace

        from memory_curator_engine.persistence.probe import persist

        app = self.application()
        probe = self.sample()
        with self.assertRaises(Hold):
            persist(app, replace(probe, source=b"media"))
        with self.assertRaises(Hold):
            persist(app, replace(probe, render=replace(probe.render, digest=b"media")))
        self.assertEqual(persist(app, probe), probe.render)
        row = app._transaction(
            lambda db: db.exec_driver_sql("SELECT * FROM mc_probe.operations").one()
        )
        for name in ("source", "render"):
            ref = getattr(probe, name)
            self.assertEqual(
                (
                    getattr(row, name + "_id"),
                    getattr(row, name + "_size"),
                    getattr(row, name + "_digest"),
                ),
                (ref.id, ref.size, ref.digest),
            )
        self.assertFalse(any(isinstance(value, bytes) for value in row))
        self.assertEqual(
            hashlib.sha256((self.root / "original").read_bytes()).hexdigest(),
            probe.source.digest,
        )

    def test_pool(self):
        from contextlib import ExitStack

        from memory_curator_engine.operations.postgres_roles import ADMIN
        from memory_curator_engine.persistence.probe import _INSERT, persist

        app = self.application()
        probe = self.sample()
        with app._engine.connect() as conn:
            conn.execute(_INSERT, probe.parameters())
        self.assertEqual(
            app._transaction(
                lambda db: db.exec_driver_sql(
                    "SELECT count(*) FROM mc_probe.operations"
                ).scalar()
            ),
            0,
        )
        with ExitStack() as stack:
            for _ in range(4):
                stack.enter_context(app._engine.connect())
            with self.assertRaisesRegex(Hold, "database_busy"):
                persist(app, probe)
        pg = self.pg
        with pg._connect(pg.inspect_cluster(), "memorycurator", ADMIN) as admin:
            killed = admin.execute("""SELECT pg_terminate_backend(pid) FROM pg_stat_activity
                WHERE usename='mc_app_runtime' AND datname='memorycurator' AND state='idle'""").fetchall()
            self.assertTrue(killed)
        self.assertEqual(persist(app, probe), probe.render)
        ref = pg._reference("mc_app_runtime")
        self.vault.items[ref] = b"a" * 64
        with self.assertRaisesRegex(Hold, "stale_database_binding"):
            persist(app, probe)
        with self.assertRaisesRegex(Hold, "pool_retired"):
            persist(app, probe)
        with self.assertRaises(Hold) as error:
            self.application()
        self.assertNotIn("a" * 64, str(error.exception))

    def test_l03(self):
        import psycopg

        pg = self.pg
        ident = pg.ensure_cluster()
        self.assertEqual(ident, pg.ensure_cluster())
        self.assertEqual(len(set(self.vault.items.values())), 7)
        for name, prefix in STORES.items():
            with pg._connect(ident, name, prefix + "_migrator") as db:
                db.execute(f"SET ROLE {prefix}_owner")
                db.execute("CREATE TABLE sentinel(n int)")
            with pg.runtime_connection(name) as db:
                db.execute("INSERT INTO sentinel VALUES (42)")
                self.assertTrue(db.pgconn.ssl_in_use)
                for sql in (
                    "CREATE TABLE unsafe(n int)",
                    "CREATE TEMP TABLE unsafe(n int)",
                    "DROP TABLE sentinel",
                    f"SET ROLE {prefix}_migrator",
                    "SET ROLE mc_bootstrap",
                    "CREATE ROLE bad",
                ):
                    with (
                        self.subTest(name=name, sql=sql),
                        self.assertRaises(psycopg.errors.InsufficientPrivilege),
                    ):
                        db.execute(sql)
            for other in set(STORES) - {name}:
                with self.assertRaises(psycopg.OperationalError):
                    pg._connect(ident, other, prefix + "_runtime")
        with pg.runtime_connection("memorycurator") as db:
            self.assertEqual(
                db.execute("SELECT '[0,1]'::vector <-> '[0,2]'::vector").fetchone(),
                (1.0,),
            )
            self.assertTrue(
                db.execute(
                    "SELECT to_tsvector('simple','mountain lake') @@ plainto_tsquery('simple','lake')"
                ).fetchone()[0]
            )
        with pg.runtime_connection("temporal_visibility") as db:
            self.assertEqual(
                db.execute(
                    "SELECT extversion FROM pg_extension WHERE extname='btree_gin'"
                ).fetchone(),
                ("1.3",),
            )
        empty_pass = self.root / "empty.pass"
        empty_pass.touch(mode=0o600)
        for password, sslmode in [
            ("wrong", "require"),
            ("", "require"),
            ("wrong", "disable"),
        ]:
            with self.assertRaises(psycopg.OperationalError):
                psycopg.connect(
                    host="127.0.0.1",
                    port=ident.port,
                    user="mc_app_runtime",
                    dbname="memorycurator",
                    password=password,
                    sslmode=sslmode,
                    connect_timeout=2,
                    passfile=str(empty_pass),
                )
        for secret in self.vault.items.values():
            for f in (
                pg.record,
                pg.data / "postgresql.conf",
                pg.data / "pg_hba.conf",
                pg.data / "postmaster.opts",
            ):
                self.assertNotIn(secret, f.read_bytes())
        pg.stop_postgres()
        pg.stop_postgres()
        with socket.socket() as foreign:
            foreign.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            foreign.bind(("127.0.0.1", ident.port))
            foreign.listen()
            restarted = pg.ensure_cluster()
            self.assertNotEqual(ident.port, restarted.port)
            self.assertEqual(ident.system, restarted.system)
            with pg.runtime_connection("memorycurator") as db:
                self.assertEqual(db.execute("SELECT n FROM sentinel").fetchone(), (42,))
                db.execute("INSERT INTO sentinel VALUES (99)")
            # Immediate mode is for this isolated crash test only.
            pg._live(restarted)
            subprocess.run(
                [pg.bin / "pg_ctl", "-D", pg.data, "-m", "immediate", "-w", "stop"],
                check=True,
                capture_output=True,
                timeout=20,
            )
            recovered = pg.ensure_cluster()
            self.assertEqual(recovered.system, ident.system)
            with pg.runtime_connection("memorycurator") as db:
                self.assertEqual(
                    db.execute("SELECT sum(n) FROM sentinel").fetchone(), (141,)
                )
            pg.stop_postgres()
            with socket.create_connection(foreign.getsockname(), timeout=1):
                pass

    def test_safe_holds(self):
        pg = self.pg
        with (
            patch.object(pg, "_space", side_effect=Hold("insufficient_space")),
            self.assertRaises(Hold),
        ):
            pg.ensure_cluster()
        self.assertFalse(pg.record.exists())
        with (
            patch(
                "memory_curator_engine.operations.postgres.provision",
                side_effect=Hold("interrupted"),
            ),
            self.assertRaises(Hold),
        ):
            pg.ensure_cluster()
        ident = pg.inspect_cluster()
        self.assertEqual(ident.phase, "provisioning")
        ready = pg.ensure_cluster()
        self.assertEqual(ready.system, ident.system)
        ref = pg._reference("mc_app_runtime")
        secret = self.vault.items.pop(ref)
        with self.assertRaises(CredentialHold):
            pg.ensure_cluster()
        self.vault.add(ref, secret)
        for attr, value in (
            ("system", "1"),
            ("pid", os.getpid()),
            ("started", 1),
            ("birth_us", 1),
            ("directory", "other"),
            ("executable", "other"),
        ):
            with self.subTest(field=attr):
                forged = pg.inspect_cluster()
                setattr(forged, attr, value)
                forged.save(pg.record)
                try:
                    with self.assertRaises(Hold):
                        pg.stop_postgres()
                finally:
                    ready.save(pg.record)
        with pg._connect(ready, "postgres", "mc_bootstrap") as admin:
            admin.execute("GRANT CONNECT ON DATABASE temporal TO mc_app_runtime")
        with self.assertRaisesRegex(Hold, "database_grant_mismatch"):
            pg.ensure_cluster()
        pg.stop_postgres()
        version = pg.data / "PG_VERSION"
        version.write_text("17\n")
        with self.assertRaises(Hold):
            pg.ensure_cluster()
        self.assertEqual(version.read_text(), "17\n")
        pg.data.rename(pg.data.with_name("missing"))
        with self.assertRaises((ValueError, Hold)):
            pg.ensure_cluster()
        self.assertFalse(pg.data.exists())

    def test_preserve_foreign_state(self):
        self.pg.data.mkdir(parents=True, mode=0o700)
        f = self.pg.data / "keep"
        f.write_text("unchanged")
        with self.assertRaises(Hold):
            self.pg.ensure_cluster()
        self.assertEqual(f.read_text(), "unchanged")
        self.assertFalse(self.vault.items)
        (self.runtime.parent / "generation.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.pg.ensure_cluster()

    def test_competing_initialization_and_foreign_server(self):
        state = self.root / "state"

        def compete():
            with (
                self.assertRaises(BlockingIOError),
                coordinator(
                    os.open(state / "installation.lock", os.O_RDWR),
                    os.open(state, os.O_DIRECTORY),
                    "a" * 32,
                    4,
                ),
            ):
                self.fail("second coordinator entered")
            with self.assertRaises(ValueError):
                self.pg.ensure_cluster()

        with ThreadPoolExecutor(max_workers=1) as pool:
            attempt = pool.submit(compete)
            first = self.pg.ensure_cluster()
            attempt.result()
        other = Contracts("test_preserve_foreign_state")
        try:
            other.setUp()
            second = other.pg.ensure_cluster()
            self.assertNotEqual(first.system, second.system)
            self.assertNotEqual(first.port, second.port)
            other.pg.stop_postgres()
        finally:
            self.assertTrue(other.doCleanups())
        self.assertEqual(first, self.pg.ensure_cluster())

    def test_interrupted_initialization_is_not_reset(self):
        pg = self.pg
        with (
            patch(
                "memory_curator_engine.operations.postgres.generate",
                side_effect=CredentialHold("locked"),
            ),
            self.assertRaises(CredentialHold),
        ):
            pg.ensure_cluster()
        before = pg.record.read_bytes()
        with self.assertRaises(Hold):
            pg.ensure_cluster()
        self.assertEqual(pg.record.read_bytes(), before)
