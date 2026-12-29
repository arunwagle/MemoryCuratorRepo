"""C07 managed storage. Call within the inherited C05 coordinator lease."""

import hashlib
import json
import os
import socket
from contextlib import contextmanager
from pathlib import Path

from . import host
from .credentials import Broker, FileBroker, Keychain, generate, resolve_credential
from .locking import require_coordinator
from .postgres_identity import (
    Hold,
    Identity,
    atomic,
    birth_us,
    command,
    digest,
    directory_id,
    private_dir,
    process,
    read,
    system_id,
)
from .postgres_roles import ADMIN, LOGINS, STORES, provision

HOST = "127.0.0.1"
FILES = (
    "postgresql.conf",
    "postgresql.auto.conf",
    "pg_hba.conf",
    "server.crt",
    "server.key",
)


def settings(memory):
    buffers = min(256, max(32, memory // (64 * 1024 * 1024)))
    return f"""listen_addresses = '127.0.0.1'
unix_socket_directories = ''
password_encryption = 'scram-sha-256'
ssl = on
ssl_min_protocol_version = 'TLSv1.2'
ssl_cert_file = 'server.crt'
ssl_key_file = 'server.key'
fsync = on
synchronous_commit = on
full_page_writes = on
wal_level = replica
shared_buffers = '{buffers}MB'
work_mem = '4MB'
maintenance_work_mem = '64MB'
max_connections = 40
superuser_reserved_connections = 4
max_parallel_workers_per_gather = 1
log_statement = 'none'
log_min_error_statement = 'panic'
log_parameter_max_length_on_error = 0
""".encode()


def port(preferred):
    with socket.socket() as s:
        if preferred:
            try:
                s.bind((HOST, preferred))
                return preferred
            except OSError:
                pass
        s.bind((HOST, 0))
        return s.getsockname()[1]


def configuration(data):
    return hashlib.sha256(
        b"".join(hashlib.sha256(read(data / name)).digest() for name in FILES)
    ).hexdigest()


def connect_local(data, ident, db, role, secret, *, autocommit):
    import psycopg

    return psycopg.connect(
        host=HOST,
        hostaddr=HOST,
        port=ident.port,
        dbname=db,
        user=role,
        password=secret.decode(),
        sslmode="verify-full",
        sslrootcert=str(data / "server.crt"),
        channel_binding="require",
        require_auth="scram-sha-256",
        gssencmode="disable",
        connect_timeout=3,
        options="-c statement_timeout=10000 -c lock_timeout=3000 -c idle_in_transaction_session_timeout=30000",
        autocommit=autocommit,
    )


class Postgres:
    def __init__(self, root: Path, broker: Broker | None = None):
        if not host.supported() or root.resolve() != root:
            raise Hold("unsupported_installation")
        self.root = private_dir(root)
        self.journal = require_coordinator(root)
        self.record = root / "state/postgres.json"
        self.data = root / "data/postgres/cluster"
        self.runtime = (
            root / "runtimes" / self.journal.candidate_generation / "postgres"
        )
        self._check_generation()
        self.bin = self.runtime / "bin"
        self.exe = self.bin / "postgres"
        if broker is None and host.target() == host.LINUX:
            broker = FileBroker(private_dir(root / "state/credentials", create=True))
        self.broker = (
            Keychain(self.bin / "keychain-helper") if broker is None else broker
        )
        if self.bin.resolve() != self.bin or any(
            (self.bin / name).is_symlink()
            for name in ("initdb", "pg_ctl", "pg_controldata", "postgres")
        ):
            raise Hold("unsafe_database_tools")
        self._tools = {
            name: digest(self.bin / name)
            for name in ("initdb", "pg_ctl", "pg_controldata", "postgres")
        }
        if not command(self.bin / "pg_controldata", "--version").startswith(
            "pg_controldata (PostgreSQL) 16."
        ):
            raise Hold("unqualified_identity_tool")
        if command(self.exe, "--version").strip() != "postgres (PostgreSQL) 16.16":
            raise Hold("unqualified_runtime")

    def _check_generation(self):
        # Match the exact C05 marker. C05 owns verification of the signed tree.
        generation = self.runtime.parent
        if generation.resolve() != generation:
            raise Hold("unsafe_generation")
        j = self.journal
        expected = json.dumps(
            [
                j.installation_id,
                j.candidate_generation,
                j.manifest_sha256,
                j.artifact_sha256,
            ],
            separators=(",", ":"),
        ).encode()
        if read(generation / "generation.json") != expected:
            raise Hold("generation_mismatch")

    def _lease(self):
        self._check_generation()
        if any(
            digest(self.bin / name) != expected
            for name, expected in self._tools.items()
        ):
            raise Hold("database_tools_changed")
        if require_coordinator(self.root) != self.journal:
            raise Hold("wrong_coordinator")

    def _reference(self, role):
        if role not in LOGINS:
            raise Hold("unknown_login")
        return self.journal.installation_id + "." + role

    def _secret(self, role):
        return resolve_credential(self.broker, self._reference(role))

    def _space(self):
        info = os.statvfs(self.root)
        if info.f_bavail * info.f_frsize < 512 * 1024 * 1024:
            raise Hold("insufficient_space")

    def _initialize(self):
        if self.journal.active_generation or any(
            os.path.lexists(self.root / name)
            for name in ("data", "state/services.json", "state/repair.json")
        ):
            raise Hold("existing_storage")
        for parent in (self.data.parent.parent, self.data.parent, self.data):
            parent.mkdir(mode=0o700)
            private_dir(parent)
        ident = Identity(
            self.journal.installation_id,
            self.journal.candidate_generation,
            digest(self.exe),
            directory_id(self.data),
        )
        ident.save(self.record)
        for role in LOGINS:
            generate(self.broker, self._reference(role))
        if any(self.data.iterdir()):
            raise Hold("nonempty_cluster")
        command(
            self.bin / "initdb",
            "-D",
            self.data,
            "-U",
            ADMIN,
            "--auth=scram-sha-256",
            "--pwfile=/dev/stdin",
            "--locale=C",
            "-E",
            "UTF8",
            "--data-checksums",
            stdin=self._secret(ADMIN) + b"\n",
            timeout=60,
        )
        ident.system = system_id(self.bin, self.data)
        # A dedicated self-signed server certificate is pinned per cluster.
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
            self.runtime / "loopback.cnf",
            "-keyout",
            self.data / "server.key",
            "-out",
            self.data / "server.crt",
        )
        for name in ("server.key", "server.crt"):
            (self.data / name).chmod(0o600)
        atomic(self.data / "pg_hba.conf", (self.runtime / "pg_hba.conf").read_bytes())
        memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        atomic(self.data / "postgresql.conf", settings(memory))
        ident.config = configuration(self.data)
        ident.phase = "provisioning"
        ident.save(self.record)

    def inspect_cluster(self):
        self._lease()
        ident = Identity.load(self.record)
        for parent in (self.data.parent.parent, self.data.parent, self.data):
            if not os.path.lexists(parent):
                raise Hold("missing_cluster")
            private_dir(parent)
        if (
            ident.installation != self.journal.installation_id
            or ident.generation != self.journal.candidate_generation
            or ident.directory != directory_id(self.data)
            or ident.executable != digest(self.exe)
            or ident.config != configuration(self.data)
            or ident.system != system_id(self.bin, self.data)
        ):
            raise Hold("cluster_mismatch")
        return ident

    def _connect(self, ident, db, role):
        return connect_local(
            self.data, ident, db, role, self._secret(role), autocommit=True
        )

    def _live(self, ident):
        process(self.data, self.exe, ident)
        with self._connect(ident, "postgres", ADMIN) as db:
            row = db.execute("""SELECT system_identifier::text,current_setting('data_directory'),
                floor(extract(epoch from pg_postmaster_start_time()))::bigint,inet_server_port(),
                current_setting('data_checksums'),current_setting('fsync'),
                current_setting('full_page_writes'),current_setting('synchronous_commit')
                FROM pg_control_system()""").fetchone()
            if (
                row[:2] != (ident.system, str(self.data))
                or abs(row[2] - ident.started) > 1
                or row[3:] != (ident.port, "on", "on", "on", "on")
            ):
                raise Hold("wrong_live_cluster")

    def _start(self, ident):
        # A bind race is retryable only with no pidfile and a busy endpoint.
        # Never replace or remove a pidfile, even on timeout.
        for _ in range(3):
            ident.port = port(ident.port)
            ident.pid = ident.started = ident.birth_us = 0
            ident.save(self.record)
            try:
                command(
                    self.bin / "pg_ctl",
                    "-D",
                    self.data,
                    "-w",
                    "-t",
                    "15",
                    "-o",
                    f"-p {ident.port}",
                    "-l",
                    "/dev/null",
                    "start",
                    timeout=20,
                )
            except Hold:
                if (
                    os.path.lexists(self.data / "postmaster.pid")
                    or port(ident.port) == ident.port
                ):
                    raise
                ident.port = 0
                continue
            lines = read(self.data / "postmaster.pid").decode().splitlines()
            if len(lines) < 8 or not lines[0].isdigit() or not lines[2].isdigit():
                raise Hold("invalid_pidfile")
            ident.pid, ident.started = int(lines[0]), int(lines[2])
            ident.birth_us = birth_us(ident.pid, self.exe)
            ident.save(self.record)
            return
        raise Hold("endpoint_busy")

    def ensure_cluster(self):
        import psycopg

        self._lease()
        self._space()
        if not os.path.lexists(self.record):
            self._initialize()
        ident = self.inspect_cluster()
        for name in LOGINS:
            self._secret(name)
        if not os.path.lexists(self.data / "postmaster.pid"):
            if ident.pid:
                # Missing pidfile does not prove that a recorded process exited.
                try:
                    os.kill(ident.pid, 0)
                except ProcessLookupError:
                    pass
                else:
                    raise Hold("ambiguous_process")
            self._start(ident)
        try:
            self._live(ident)
            provision(
                lambda name, role: self._connect(ident, name, role),
                self._secret,
                ident.phase == "provisioning",
            )
        except psycopg.Error:
            raise Hold("storage_verification_failed") from None
        if ident.phase != "ready":
            ident.phase = "ready"
            ident.save(self.record)
        return ident

    @contextmanager
    def runtime_connection(self, name):
        ident = self.inspect_cluster()
        if ident.phase != "ready" or name not in STORES:
            raise Hold("storage_not_ready")
        process(self.data, self.exe, ident)
        with self._connect(ident, name, STORES[name] + "_runtime") as db:
            yield db

    def stop_postgres(self):
        ident = self.inspect_cluster()
        if ident.phase == "stopped" and not os.path.lexists(
            self.data / "postmaster.pid"
        ):
            return
        import psycopg

        try:
            self._live(ident)
        except psycopg.Error:
            raise Hold("shutdown_identity_failed") from None
        process(self.data, self.exe, ident)
        command(
            self.bin / "pg_ctl",
            "-D",
            self.data,
            "-w",
            "-t",
            "15",
            "-m",
            "smart",
            "stop",
            timeout=20,
        )
        ident.pid = ident.started = ident.birth_us = 0
        ident.phase = "stopped"
        ident.save(self.record)
