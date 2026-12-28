"""C08 covers the SQL boundary only. Temporal faults belong to C10."""

import multiprocessing
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

from test_local_storage import ClusterCase

from memory_curator_engine.operations.postgres_identity import Hold


def _lose_reply(binding, ident, probe):
    """New process with only the synthetic runtime credential. Exit before ACK."""
    from memory_curator_engine.persistence.engine import Runtime
    from memory_curator_engine.persistence.probe import persist

    binding._reference = lambda role: ident.installation + "." + role
    persist(Runtime(binding, ident), probe)
    os._exit(42)


class Contracts(ClusterCase):
    def test_l14(self):
        from memory_curator_engine.operations.postgres_roles import ADMIN
        from memory_curator_engine.persistence.probe import (
            _INSERT,
            persist,
            reconcile,
            search,
        )

        app = self.application()
        probe = self.sample()
        pg = self.pg
        ident = pg.inspect_cluster()
        with pg._connect(ident, "memorycurator", ADMIN) as admin:

            def crash(db):
                db.execute(_INSERT, probe.parameters())
                pid = db.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
                self.assertTrue(
                    admin.execute(
                        "SELECT pg_terminate_backend(%s,3000)", (pid,)
                    ).fetchone()[0]
                )

            with self.assertRaisesRegex(Hold, "reconciliation_required"):
                app._transaction(crash)
        app = self.application()
        self.assertEqual(search(app, probe), (None, None))
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(
                list(pool.map(lambda _: persist(app, probe), range(12))),
                [probe.render] * 12,
            )
        self.assertEqual(
            app._transaction(
                lambda db: db.exec_driver_sql(
                    "SELECT count(*) FROM mc_probe.operations"
                ).scalar_one()
            ),
            1,
        )
        with self.assertRaisesRegex(Hold, "input_conflict"):
            persist(app, replace(probe, source=replace(probe.source, size=7)))
        with self.assertRaisesRegex(Hold, "result_conflict"):
            reconcile(app, replace(probe, caption="other"))
        other = replace(
            probe, operation_id=uuid4(), caption="desert", embedding=(10, 0, 1)
        )
        # Lose the acknowledgement and discard the process-local pool.
        key = pg._reference("mc_app_runtime")
        binding = SimpleNamespace(
            data=pg.data,
            record=pg.record,
            exe=pg.exe,
            broker={key: self.vault.items[key]},
        )
        child = multiprocessing.get_context("spawn").Process(
            target=_lose_reply, args=(binding, ident, other)
        )
        child.start()
        child.join(20)
        if child.is_alive():
            child.terminate()
            child.join(5)
        self.assertEqual(child.exitcode, 42)
        app.close()
        app = self.application()
        self.assertEqual(search(app, other), (other.operation_id,) * 2)
        self.assertEqual(reconcile(app, other), other.render)
        app.close()
        pg.stop_postgres()
        app = self.application()
        self.assertEqual(search(app, other), (other.operation_id,) * 2)
        # Unexpected service loss with pooled sockets still present.
        from memory_curator_engine.operations.postgres_identity import command

        ident = pg.inspect_cluster()
        command(pg.bin / "pg_ctl", "-D", pg.data, "-m", "fast", "-w", "stop")
        with socket.socket() as occupied:
            occupied.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            occupied.bind(("127.0.0.1", ident.port))
            occupied.listen()
            fresh = self.application()
            self.assertNotEqual(pg.inspect_cluster().port, ident.port)
            with self.assertRaisesRegex(Hold, "stale_database_binding"):
                persist(app, probe)
        self.assertEqual(reconcile(fresh, probe), probe.render)
        self.assertEqual(search(fresh, probe), (probe.operation_id,) * 2)
        self.assertEqual(
            fresh._transaction(
                lambda db: db.exec_driver_sql(
                    "SELECT count(*) FROM mc_probe.operations"
                ).scalar_one()
            ),
            2,
        )

    def test_after_lease_and_retry_limits(self):
        from memory_curator_engine.operations.locking import require_coordinator
        from memory_curator_engine.persistence.probe import reconcile

        app = self.application()
        self.lease.__exit__(None, None, None)
        with self.assertRaises(ValueError):
            require_coordinator(self.root)
        probe = self.sample()
        self.assertEqual(reconcile(app, probe), probe.render)
        for code in ("40001", "40P01"):
            attempts = []

            def abort(db, attempts=attempts, code=code):
                attempts.append(1)
                db.exec_driver_sql(
                    f"DO $$ BEGIN RAISE EXCEPTION 'fault' USING ERRCODE='{code}'; END $$"
                )

            with self.assertRaisesRegex(Hold, "retry_exhausted"):
                app._transaction(abort)
            self.assertEqual(len(attempts), 3)
        self.assertEqual(reconcile(app, probe), probe.render)
