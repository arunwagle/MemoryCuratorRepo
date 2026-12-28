"""Headless coordinator. The child owns a separate service lease for its lifetime."""

import asyncio
import fcntl
import json
import os
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from . import compatibility, repair
from .health import observe, publish
from .locking import coordinator
from .postgres import Postgres
from .postgres_identity import Hold, atomic, birth_us, private_dir
from .resources import CORE, Ledger, capacity
from .state import check_private
from .telemetry import report


@contextmanager
def service_lease(state):
    fd = os.open(
        state / "supervisor.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
    )
    try:
        check_private(os.fstat(fd))
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Hold("supervisor_busy") from None
        yield
    finally:
        os.close(fd)


def reacquire(root, journal):
    state = root / "state"
    return coordinator(
        os.open(state / "installation.lock", os.O_RDWR | os.O_NOFOLLOW),
        os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW),
        journal.installation_id,
        journal.revision,
    )


def request_stop(root, timeout=90):
    state = root / "state"
    if not os.path.lexists(root):
        return report("stopped")
    private_dir(root)
    private_dir(state)
    current = observe(root)
    if current["state"] == "stopped":
        return current
    if not os.path.lexists(state / "supervisor.lock"):
        return report("installation_incomplete")
    # A failed start may have exited without a supervisor. Never leave a
    # delayed stop request that would drain a later healthy generation.
    try:
        with service_lease(state):
            return report("installation_incomplete")
    except Hold as error:
        if str(error) != "supervisor_busy":
            raise
    atomic(state / "stop", b"drain")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = observe(root)
        if current["state"] == "stopped":
            return current
        time.sleep(0.25)
    return report("draining")


async def supervise(pg, manifest, assets, release, reply):
    from ..persistence.schema import prepare_application
    from ..workers.probe import quick, worker
    from .temporal import Temporal

    state = pg.root / "state"
    started = time.monotonic()
    compatibility.preflight(pg.root, pg.journal)
    ledger = Ledger(state, capacity(pg.root))
    key = UUID(pg.journal.installation_id)
    ledger.reserve(key, CORE)
    stage = "database_unavailable"
    app = None
    service = None
    released = False
    try:
        app = prepare_application(pg, manifest)
        publish(state, "starting")
        ident = pg.inspect_cluster()
        stage = "temporal_unavailable"
        service = Temporal(pg, assets)
        client = await service.start()
        stage = "worker_unavailable"
        async with worker(client, app):
            await asyncio.wait_for(quick(client, uuid4()), 65)
            compatibility.activate(pg.root, pg.journal)
            executable = Path(sys.executable).resolve()
            live = [
                [ident.pid, str(pg.exe), ident.birth_us],
                [service.server.pid, str(assets / "temporal-server"), service.birth],
                [os.getpid(), str(executable), birth_us(os.getpid(), executable)],
            ]
            atomic(state / "live.json", json.dumps(live).encode())
            release()
            released = True
            repair.recovered(state)

            def ready():
                return publish(
                    state,
                    "ready",
                    components=("postgres", "temporal", "worker"),
                    capabilities=("cpu",),
                    elapsed_ms=(time.monotonic() - started) * 1000,
                )

            reply(ready())
            last = time.monotonic()
            while not (state / "stop").exists():
                await asyncio.sleep(0.25)
                if time.monotonic() - last < 10:
                    continue
                if service.server.poll() is not None:
                    raise Hold("temporal_unavailable")
                await asyncio.wait_for(client.count_workflows(), 4)
                await asyncio.wait_for(service.check_pollers(client), 5)
                await asyncio.to_thread(
                    app._transaction,
                    lambda db: db.exec_driver_sql("SELECT 1").scalar_one(),
                )
                last = time.monotonic()
                ready()
            publish(state, "draining")
        app.close()
        service.stop()
        with reacquire(pg.root, pg.journal):
            pg.stop_postgres()
            ledger.release(key, confirmed=True)
            (state / "stop").unlink(missing_ok=True)
            publish(state, "stopped")
    except BaseException as error:
        if app is not None:
            app.close()
        if service is not None:
            service.stop()
        if released and (state / "stop").exists():
            stage = "draining"
        if isinstance(error, Hold) and str(error) in (
            "temporal_unavailable",
            "incompatible",
        ):
            stage = str(error)
        publish(state, stage)
        raise


def main():
    # The sealed launcher passes lock and state descriptors, then canonical manifest bytes.
    root = Path(sys.argv[1])
    installation, revision = sys.argv[2:]
    manifest = sys.stdin.buffer.read(1048577)
    sent = False

    def reply(event):
        nonlocal sent
        if not sent:
            print(json.dumps(event), flush=True)
            sent = True

    async def run():
        # ContextVar tokens must be released in the task that acquired them.
        with ExitStack() as lease:
            lease.enter_context(coordinator(3, 4, installation, int(revision)))
            pg = Postgres(root)
            state = root / "state"
            with service_lease(state):
                previous = observe(root)
                if previous["reason_code"] not in (
                    "stopped",
                    "absent",
                    "installation_incomplete",
                ):
                    repair.begin(state)
                await supervise(
                    pg, manifest, pg.runtime.parent / "temporal", lease.close, reply
                )

    try:
        asyncio.run(run())
    except Hold as error:
        reply(observe(root) if str(error) == "supervisor_busy" else report(str(error)))
    except Exception:  # noqa: BLE001 - never print dependency errors across the process boundary
        reply(report("blocked"))


if __name__ == "__main__":
    main()
