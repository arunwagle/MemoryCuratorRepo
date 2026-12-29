"""Managed single-host Temporal. Only trusted coordinator code has both SQL roles."""

import asyncio
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import time

import yaml
from google.protobuf.duration_pb2 import Duration
from temporalio.api.workflowservice.v1 import (
    DescribeNamespaceRequest,
    RegisterNamespaceRequest,
)
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode, TLSConfig

from .postgres import HOST
from .postgres_identity import (
    ENV,
    Hold,
    atomic,
    birth_us,
    command,
    digest,
    private_dir,
    read,
)
from .postgres_roles import STORES

VERSIONS = {"temporal": "1.19", "temporal_visibility": "1.15"}
PINS = {
    "identity.cnf": "73d922c349269ba13ee4df351b136bbd528d334c2619bf4ddd17f1ff2c3b5462",
    "temporal-server": "b11225af3e2a136e5fe694ff928d2fc2b32a8f5f734945f4009e7d358014995c",
    "temporal-sql-tool": "e486f4527cc8a145d9dd2fed7a9c5155fa2723d1b981afb039b26025b58f6108",
    "config/development-postgres12.yaml": "a1ff7c05cc7ff52dd683f4106fa1409389cd0dd7c683d8534451574d270fc301",
}
if sys.platform == "linux":
    PINS.update(
        {
            "temporal-server": "1bee42ac9fde6172a55df0c781d612fa07bb6ee74e3e209820fdb4688396ceed",
            "temporal-sql-tool": "80c671da33edf483bb22a81561544c93c47f9443ba830a6bf675dcb7e219e37d",
        }
    )
SCHEMAS = "9a23e3d92e4e1be62fee39508bd7b276c8babc124c570f17007e230be770b40e"


def verify_assets(root):
    if root.resolve() != root or any(
        digest(root / name) != expected or (root / name).resolve() != root / name
        for name, expected in PINS.items()
    ):
        raise Hold("temporal_binary_mismatch")
    h = hashlib.sha256()
    for f in sorted((root / "schemas").rglob("*")):
        if f.is_symlink():
            raise Hold("temporal_schema_link")
        if f.is_file():
            h.update(
                f.relative_to(root).as_posix().encode()
                + b"\0"
                + bytes.fromhex(digest(f))
            )
    if h.hexdigest() != SCHEMAS:
        raise Hold("temporal_assets_mismatch")


def migrate(pg, ident, root):
    marker = pg.root / "state/temporal-schemas.json"
    expected = json.dumps([ident.system, VERSIONS]).encode()
    known = os.path.lexists(marker)
    if known and read(marker) != expected:
        raise Hold("temporal_identity_mismatch")
    for name, version in VERSIONS.items():
        with pg.runtime_connection(name) as db:
            exists = db.execute(
                "SELECT to_regclass('public.schema_version')"
            ).fetchone()[0]
        if not exists:
            if known or pg.journal.active_generation:
                raise Hold("temporal_schema_missing")
            prefix = STORES[name]
            env = dict(
                ENV,
                SQL_HOST=HOST,
                SQL_PORT=str(ident.port),
                SQL_USER=prefix + "_migrator",
                SQL_PASSWORD=pg._secret(prefix + "_migrator").decode(),
                SQL_DATABASE=name,
                SQL_PLUGIN="postgres12",
                SQL_TLS="true",
                SQL_TLS_CA_FILE=str(pg.data / "server.crt"),
                SQL_TLS_SERVER_NAME=HOST,
                SQL_CONNECT_ATTRIBUTES="role=" + prefix + "_owner",
            )
            folder = "temporal" if name == "temporal" else "visibility"
            for args in [
                ("setup-schema", "-v", "0.0"),
                ("update-schema", "-d", root / "schemas" / folder / "versioned"),
            ]:
                result = subprocess.run(
                    [root / "temporal-sql-tool", *args],
                    env=env,
                    check=False,
                    capture_output=True,
                    timeout=60,
                )
                if result.returncode:
                    raise Hold("temporal_migration_failed")
        with pg.runtime_connection(name) as db:
            if db.execute("SELECT curr_version FROM schema_version").fetchall() != [
                (version,)
            ]:
                raise Hold("temporal_schema_skew")
    if not known:
        atomic(marker, expected)


def ports():
    sockets = []
    try:
        for _ in range(8):
            s = socket.socket()
            sockets.append(s)
            for _ in range(64):
                try:
                    s.bind((HOST, 10000 + secrets.randbelow(22000)))
                    break
                except OSError:
                    continue
            else:
                raise Hold("temporal_ports_busy")
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:
            s.close()


class Temporal:
    def __init__(self, pg, root):
        self.pg = pg
        self.root = root
        self.state = private_dir(pg.root / "state/temporal", create=True)
        self.namespace = "mc-" + pg.journal.installation_id
        self.server = None

    def config(self, ident):
        cfg = yaml.safe_load(
            (self.root / "config/development-postgres12.yaml").read_text()
        )
        cert = str(self.state / "rpc.crt")
        key = str(self.state / "rpc.key")
        tls = {
            "server": {
                "certFile": cert,
                "keyFile": key,
                "requireClientAuth": True,
                "clientCaFiles": [cert],
            },
            "client": {"serverName": "localhost", "rootCaFiles": [cert]},
        }
        cfg["global"] = {
            "membership": {"maxJoinDuration": "15s", "broadcastAddress": HOST},
            "tls": {"internode": tls, "frontend": tls},
        }
        for k in ("archival", "namespaceDefaults", "dynamicConfigClient"):
            cfg.pop(k, None)
        cfg["log"]["level"] = "error"
        for entry in cfg["persistence"]["datastores"].values():
            sql = entry["sql"]
            role = STORES[sql["databaseName"]] + "_runtime"
            sql.update(
                connectAddr=f"{HOST}:{ident.port}",
                user=role,
                password=self.pg._secret(role).decode(),
                maxConns=2,
                maxIdleConns=1,
                tls={
                    "enabled": True,
                    "enableHostVerification": True,
                    "caFile": str(self.pg.data / "server.crt"),
                    "serverName": HOST,
                },
            )
        numbers = iter(ports())
        for service in cfg["services"].values():
            service["rpc"] = {
                "bindOnLocalHost": True,
                "grpcPort": next(numbers),
                "membershipPort": next(numbers),
            }
        self.endpoint = f"{HOST}:{cfg['services']['frontend']['rpc']['grpcPort']}"
        cfg["clusterMetadata"]["clusterInformation"]["active"]["rpcAddress"] = (
            self.endpoint
        )
        return yaml.safe_dump(cfg).encode()

    async def connect(self, create=False):
        cert = read(self.state / "rpc.crt")
        tls = TLSConfig(
            server_root_ca_cert=cert,
            domain="localhost",
            client_cert=cert,
            client_private_key=read(self.state / "rpc.key"),
        )
        client = await Client.connect(self.endpoint, namespace=self.namespace, tls=tls)
        service = client.workflow_service
        req = DescribeNamespaceRequest(namespace=self.namespace)
        try:
            response = await service.describe_namespace(req)
        except RPCError as e:
            if not create or e.status != RPCStatusCode.NOT_FOUND:
                raise
            await service.register_namespace(
                RegisterNamespaceRequest(
                    namespace=self.namespace,
                    workflow_execution_retention_period=Duration(seconds=259200),
                )
            )
            response = await service.describe_namespace(req)
        info = response.namespace_info
        if info.name != self.namespace or info.state != 1:
            raise Hold("namespace_invalid")
        record = self.state / "namespace"
        if create and not record.exists():
            atomic(record, info.id.encode())
        if info.id.encode() != read(record):
            raise Hold("namespace_identity_mismatch")
        # Namespace registration is asynchronous across frontend and matching.
        from temporalio.api.taskqueue.v1 import TaskQueue
        from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest

        await service.describe_task_queue(
            DescribeTaskQueueRequest(
                namespace=self.namespace,
                task_queue=TaskQueue(name="memorycurator-probe-v1"),
                task_queue_type=1,
            )
        )
        await client.count_workflows()
        return client

    async def check_pollers(self, client):
        from temporalio.api.taskqueue.v1 import TaskQueue
        from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest

        for queue_type in (1, 2):
            response = await client.workflow_service.describe_task_queue(
                DescribeTaskQueueRequest(
                    namespace=self.namespace,
                    task_queue=TaskQueue(name="memorycurator-probe-v1"),
                    task_queue_type=queue_type,
                )
            )
            if not any(
                0 <= time.time() - p.last_access_time.seconds < 120
                for p in response.pollers
            ):
                raise Hold("worker_unavailable")

    async def start(self):
        verify_assets(self.root)
        owner = self.state / "owner.json"
        if os.path.lexists(owner):
            pid = json.loads(read(owner))["pid"]
            if type(pid) is not int or pid < 2:
                raise Hold("temporal_owner_unknown")
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                pass
            else:
                raise Hold("temporal_owner_busy")
        ident = self.pg.inspect_cluster()
        migrate(self.pg, ident, self.root)
        create = not (self.state / "namespace").exists()
        if create and any(
            os.path.lexists(self.state / name) for name in ("rpc.key", "rpc.crt")
        ):
            raise Hold("temporal_incomplete_identity")
        if create:
            if self.pg.journal.active_generation:
                raise Hold("namespace_missing")
            command(
                "/usr/bin/openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "365",
                "-config",
                self.root / "identity.cnf",
                "-keyout",
                self.state / "rpc.key",
                "-out",
                self.state / "rpc.crt",
            )
            for name in ("rpc.key", "rpc.crt"):
                (self.state / name).chmod(0o600)
        command(
            "/usr/bin/openssl",
            "x509",
            "-in",
            self.state / "rpc.crt",
            "-checkend",
            "60",
            "-noout",
        )
        path = self.state / "server.yaml"
        atomic(path, self.config(ident))
        atomic(owner, b'{"pid":null}')
        try:
            self.server = subprocess.Popen(  # noqa: ASYNC220 - capture child identity before yielding
                [self.root / "temporal-server", "--config-file", path, "start"],
                env=ENV,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.birth = birth_us(self.server.pid, self.root / "temporal-server")
            atomic(
                owner,
                json.dumps({"pid": self.server.pid, "birth": self.birth}).encode(),
            )
            deadline = time.monotonic() + 50
            while time.monotonic() < deadline:
                if self.server.poll() is not None:
                    raise Hold("temporal_exited")
                try:
                    return await asyncio.wait_for(self.connect(create), 4)
                except (RuntimeError, RPCError, TimeoutError) as error:
                    if isinstance(error, Hold):
                        raise
                    await asyncio.sleep(0.4)
            raise Hold("temporal_timeout")
        except BaseException:
            self.stop()
            raise
        finally:
            path.unlink(missing_ok=True)

    def stop(self):
        if self.server and self.server.poll() is None:
            if birth_us(self.server.pid, self.root / "temporal-server") != self.birth:
                raise Hold("temporal_identity_mismatch")
            self.server.terminate()
            self.server.wait(timeout=45)
        if self.server:
            (self.state / "owner.json").unlink(missing_ok=True)
            self.server = None
