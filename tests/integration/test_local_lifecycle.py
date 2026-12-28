import asyncio
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4, uuid5

from test_local_storage import SOURCE, ClusterCase


class Contracts(ClusterCase):
    def test_l04(self):
        from temporalio.client import Client
        from temporalio.service import TLSConfig

        from memory_curator_engine.operations.compatibility import replay
        from memory_curator_engine.operations.temporal import Temporal
        from memory_curator_engine.workers.probe import (
            RecoveryProbe,
            quick,
            start,
            worker,
        )

        app = self.application()
        service = Temporal(self.pg, Path(SOURCE).parent)
        self.addCleanup(service.stop)

        async def run():
            client = await service.start()
            self.assertEqual(client.namespace, service.namespace)
            cert = (service.state / "rpc.crt").read_bytes()
            with self.assertRaises((RuntimeError, TimeoutError)):
                await asyncio.wait_for(
                    Client.connect(
                        service.endpoint,
                        tls=TLSConfig(server_root_ca_cert=cert, domain="localhost"),
                    ),
                    4,
                )
            key = uuid4()
            async with worker(client, app):
                await quick(client, uuid4())
                await service.check_pollers(client)
                handle = await start(client, key, waiting=True)
                for _ in range(100):
                    if await handle.query(RecoveryProbe.committed):
                        break
                    await asyncio.sleep(0.2)
                self.assertTrue(await handle.query(RecoveryProbe.committed))
                original = (await handle.describe()).run_id
            service.stop()
            client = await service.start()
            async with worker(client, app):
                attached = await start(client, key, waiting=True)
                self.assertEqual((await attached.describe()).run_id, original)
                await attached.signal(RecoveryProbe.release)
                self.assertEqual(await attached.result(), str(uuid5(key, "render")))
                history = await attached.fetch_history()
                await replay([history])
            self.assertEqual(
                app._transaction(
                    lambda db: db.exec_driver_sql(
                        "SELECT count(*) FROM mc_probe.operations"
                    ).scalar_one()
                ),
                2,
            )

        asyncio.run(asyncio.wait_for(run(), 150))

    def test_l06(self):
        from memory_curator_engine.operations.health import observe
        from memory_curator_engine.operations.lifecycle import (
            reacquire,
            request_stop,
            service_lease,
            supervise,
        )
        from memory_curator_engine.operations.postgres_identity import Hold

        self.lease.__exit__(None, None, None)

        async def run():
            with service_lease(self.root / "state"):
                with self.assertRaises(Hold), service_lease(self.root / "state"):
                    self.fail("duplicate owner")
                started = asyncio.Event()

                async def run_service():
                    with ExitStack() as stack:
                        stack.enter_context(reacquire(self.root, self.pg.journal))
                        await supervise(
                            self.pg,
                            self.manifest,
                            Path(SOURCE).parent,
                            stack.close,
                            lambda _: started.set(),
                        )

                task = asyncio.create_task(run_service())
                while not started.is_set() and not task.done():
                    await asyncio.sleep(0.1)
                if task.done():
                    await task
                observed = observe(self.root)
                stopped = await asyncio.to_thread(request_stop, self.root, 90)
                await task
                self.assertTrue(observed["ready"], observed)
                self.assertEqual(stopped["state"], "stopped")
                self.assertEqual(request_stop(self.root)["state"], "stopped")

        asyncio.run(asyncio.wait_for(run(), 180))

    def test_l02(self):
        from memory_curator_engine.operations.lifecycle import Hold, service_lease

        state = self.root / "state"
        with service_lease(state), self.assertRaises(Hold), service_lease(state):
            self.fail("duplicate supervisor")
        with service_lease(state):
            self.assertFalse((state / "services.json").exists())

    def test_l07(self):
        from memory_curator_engine.operations.compatibility import Hold, preflight

        preflight(self.root, self.pg.journal)
        (self.root / "data").mkdir()
        with self.assertRaises(Hold):
            preflight(self.root, self.pg.journal)
        self.assertFalse((self.root / "state/postgres.json").exists())

    def test_l19(self):
        from memory_curator_engine.operations.health import observe, publish
        from memory_curator_engine.operations.lifecycle import (
            request_stop,
            service_lease,
        )

        with service_lease(self.root / "state"):
            publish(self.root / "state", "starting")
            self.assertEqual(request_stop(self.root, timeout=0)["state"], "draining")
            self.assertEqual(observe(self.root)["admission"], "closed")

    def test_l21(self):
        from memory_curator_engine.operations.health import publish
        from memory_curator_engine.operations.lifecycle import request_stop

        plan = self.root / "state/intent"
        plan.write_text("paused")
        publish(self.root / "state", "stopped")
        self.assertEqual(request_stop(self.root)["state"], "stopped")
        self.assertEqual(plan.read_text(), "paused")
