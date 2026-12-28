"""Private C02 harness for disposable test data. Invoked by build_local_bundle."""

import asyncio
import errno
import importlib
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import psycopg
import yaml
from temporalio.api.workflowservice.v1 import ListNamespacesRequest
from temporalio.client import Client
from temporalio.service import RPCError

ROOT = Path.cwd()
BIN = ROOT / "pg/bin"
HOST = "127.0.0.1"


def ports(count):
    sockets = []
    try:
        for _ in range(count):
            s = socket.socket()
            sockets.append(s)
            # Temporal stores membership ports in a PostgreSQL signed smallint.
            for _attempt in range(64):
                try:
                    s.bind((HOST, 10000 + secrets.randbelow(22000)))
                    break
                except OSError as exc:
                    if exc.errno != errno.EADDRINUSE:
                        raise
            else:
                raise RuntimeError("No free probe port in the smallint range")
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:
            s.close()


def command(*args, **kwargs):
    subprocess.run(
        args,
        check=True,
        timeout=40,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL if "env" in kwargs else None,
        **kwargs,
    )


def configure(port, password):
    config = yaml.safe_load(Path("config/development-postgres12.yaml").read_text())
    for k in ("archival", "namespaceDefaults", "dynamicConfigClient"):
        config.pop(k, None)
    config["global"] = {
        "membership": {"maxJoinDuration": "15s", "broadcastAddress": HOST}
    }
    config["log"]["level"] = "error"
    for entry in config["persistence"]["datastores"].values():
        entry["sql"].update(
            connectAddr=f"{HOST}:{port}",
            user="probe",
            password=password,
            maxConns=4,
            maxIdleConns=2,
        )
    numbers = iter(ports(9))
    for service in config["services"].values():
        service["rpc"] = {
            k: next(numbers) if k.endswith("Port") else v
            for k, v in service["rpc"].items()
        }
    endpoint = f"{HOST}:{config['services']['frontend']['rpc']['grpcPort']}"
    config["clusterMetadata"]["clusterInformation"]["active"]["rpcAddress"] = endpoint
    Path("probe.yaml").write_text(yaml.safe_dump(config))
    return endpoint


async def check_rpc(server, endpoint):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("Temporal exited before readiness")
        try:
            client = await asyncio.wait_for(Client.connect(endpoint), timeout=3)
            response = await asyncio.wait_for(
                client.workflow_service.list_namespaces(
                    ListNamespacesRequest(page_size=10)
                ),
                timeout=3,
            )
            if response.namespaces:
                print("Temporal ListNamespaces OK", len(response.namespaces))
                return
        except (RuntimeError, TimeoutError, RPCError):
            pass
        await asyncio.sleep(0.5)
    raise RuntimeError("Temporal RPC deadline exceeded")


def probe(port, password):
    def connect(db):
        return psycopg.connect(
            host=HOST,
            port=port,
            user="probe",
            password=password,
            dbname=db,
            autocommit=True,
            connect_timeout=5,
        )

    with connect("postgres") as db:
        print("PostgreSQL", db.execute("show server_version").fetchone()[0])
        for name in ("memorycurator", "temporal", "temporal_visibility"):
            db.execute(
                psycopg.sql.SQL("CREATE DATABASE {}").format(
                    psycopg.sql.Identifier(name)
                )
            )
    with connect("memorycurator") as db:
        db.execute("CREATE EXTENSION vector")
        distance = db.execute("SELECT '[1,0]'::vector <-> '[1,0]'::vector").fetchone()[
            0
        ]
        if distance != 0:
            raise RuntimeError("Invalid vector result")
        print(
            "pgvector",
            db.execute(
                "SELECT extversion FROM pg_extension WHERE extname='vector'"
            ).fetchone()[0],
        )
    for store, db_name in [
        ("temporal", "temporal"),
        ("visibility", "temporal_visibility"),
    ]:
        env = dict(
            os.environ,
            SQL_HOST=HOST,
            SQL_PORT=str(port),
            SQL_USER="probe",
            SQL_PASSWORD=password,
            SQL_DATABASE=db_name,
            SQL_PLUGIN="postgres12",
        )
        command(ROOT / "temporal-sql-tool", "setup-schema", "-v", "0.0", env=env)
        command(
            ROOT / "temporal-sql-tool",
            "update-schema",
            "-d",
            ROOT / "schemas" / store / "versioned",
            env=env,
        )
        with connect(db_name) as db:
            print(
                store,
                db.execute("SELECT curr_version FROM schema_version").fetchone()[0],
            )
    endpoint = configure(port, password)
    with open("temporal.log", "w") as log:
        server = subprocess.Popen(
            [
                ROOT / "temporal-server",
                "--config-file",
                "probe.yaml",
                "--allow-no-auth",
                "start",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            asyncio.run(check_rpc(server, endpoint))
        except Exception:
            print(
                Path("temporal.log")
                .read_text()[-1600:]
                .replace(password, "[redacted]"),
                file=sys.stderr,
            )
            raise
        finally:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


def main():
    if (
        not sys.executable.startswith(str(ROOT / "python/bin") + "/")
        or (ROOT / "data").exists()
    ):
        raise RuntimeError("Run only through the disposable C02 builder")
    os.umask(0o077)
    # PyAV and OpenCV package different libavdevice builds on macOS.
    command(sys.executable, "-I", "-c", "import av; assert av.library_versions")
    for module in (
        "sqlalchemy",
        "alembic",
        "opentelemetry.sdk",
        "cv2",
        "imageio_ffmpeg",
        "pillow_heif",
        "reportlab",
    ):
        importlib.import_module(module)
    print("Bundled Python", sys.version.split()[0], "imports OK")
    password = secrets.token_hex(24)
    Path("secret").write_text(password + "\n")
    command(
        BIN / "initdb",
        "-D",
        "data",
        "-U",
        "probe",
        "--auth=scram-sha-256",
        "--pwfile=secret",
        "--locale=C",
        "-E",
        "UTF8",
    )
    port = ports(1)[0]
    with open("data/postgresql.conf", "a") as f:
        f.write(
            f"\nport={port}\nlisten_addresses='{HOST}'\nunix_socket_directories=''\nshared_buffers='32MB'\n"
        )
    try:
        command(
            BIN / "pg_ctl",
            "-D",
            "data",
            "-w",
            "-t",
            "20",
            "-l",
            "postgres.log",
            "start",
        )
        probe(port, password)
    finally:
        if (ROOT / "data/postmaster.pid").exists():
            command(BIN / "pg_ctl", "-D", "data", "-w", "-m", "fast", "stop")


if __name__ == "__main__":
    main()
