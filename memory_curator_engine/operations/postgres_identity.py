"""Private PostgreSQL state and native process identity. No SQL dependencies."""

import ctypes
import hashlib
import json
import os
import secrets
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from .state import check_private

ENV = {"TZ": "UTC", "LC_ALL": "C", "PATH": "/usr/bin:/bin"}


class Hold(RuntimeError):
    """A stable, non-secret reason for refusing to mutate database state."""


def private_dir(path, create=False):
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    check_private(path.lstat(), directory=True)
    return path


def atomic(path, data):
    tmp = path.with_name(".pending-" + secrets.token_hex(16))
    with os.fdopen(
        os.open(tmp, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb"
    ) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read(path, limit=16384):
    check_private(path.lstat())
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as f:
        check_private(os.fstat(f.fileno()))
        data = f.read(limit + 1)
    if len(data) > limit:
        raise Hold("unexpected_file")
    return data


def digest(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise Hold("invalid_runtime")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def command(*argv, stdin=b"", timeout=15):
    try:
        return subprocess.run(
            argv, input=stdin, capture_output=True, check=True, env=ENV, timeout=timeout
        ).stdout.decode("ascii")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise Hold("database_tool_failed") from None


@dataclass
class Identity:
    installation: str
    generation: str
    executable: str
    directory: str
    config: str = ""
    system: str = ""
    phase: str = "initializing"
    port: int = 0
    pid: int = 0
    started: int = 0
    birth_us: int = 0
    schema: int = 1

    def save(self, path):
        atomic(path, json.dumps(asdict(self), sort_keys=True).encode())

    @classmethod
    def load(cls, path):
        raw = read(path)
        try:
            record = cls(**json.loads(raw))
        except (TypeError, ValueError):
            raise Hold("invalid_postgres_journal") from None
        if (
            type(record.schema) is not int
            or record.schema != 1
            or record.phase not in ("provisioning", "ready", "stopped")
            or not isinstance(record.system, str)
            or not record.system.isdigit()
            or not record.config
            or type(record.port) != int
            or not 0 <= record.port <= 65535
            or any(
                type(x) != int or x < 0
                for x in (record.pid, record.started, record.birth_us)
            )
            or json.dumps(asdict(record), sort_keys=True).encode() != raw
        ):
            raise Hold("incomplete_or_unknown_cluster")
        return record


def directory_id(path):
    st = private_dir(path).lstat()
    return f"{st.st_dev}-{st.st_ino}"


def system_id(bin_dir, data):
    if read(data / "PG_VERSION").strip() != b"16":
        raise Hold("incompatible_postgres_major")
    raw = command(bin_dir / "pg_controldata", data)
    lines = dict(line.split(":", 1) for line in raw.splitlines() if ":" in line)
    system = lines.get("Database system identifier", "").strip()
    if (
        not system.isdigit()
        or lines.get("Data page checksum version", "").strip() != "1"
    ):
        raise Hold("cluster_identity_unavailable")
    return system


def process(data, exe, identity):
    """Bind the pidfile to the native executable and owner before attempting SQL."""
    lines = read(data / "postmaster.pid").decode().splitlines()
    if len(lines) < 8 or lines[7].strip() != "ready":
        raise Hold("not_ready")
    pid, start = identity.pid, identity.started
    if (
        pid <= 1
        or lines[:4] != [str(pid), str(data), str(start), str(identity.port)]
        or lines[5].strip() != "127.0.0.1"
    ):
        raise Hold("process_mismatch")
    if (
        birth_us(pid, exe) != identity.birth_us
        or abs(identity.birth_us // 1_000_000 - start) > 5
    ):
        raise Hold("process_birth_mismatch")


class _BSDInfo(ctypes.Structure):
    # macOS sys/proc_info.h, PROC_PIDTBSDINFO. Fail closed on ABI mismatch.
    _fields_ = [
        ("flags_status_exit", ctypes.c_uint32 * 3),
        ("pid", ctypes.c_uint32),
        ("parent", ctypes.c_uint32),
        ("uid", ctypes.c_uint32),
        ("other_ids", ctypes.c_uint32 * 6),
        ("names", ctypes.c_char * 48),
        ("group_fields", ctypes.c_uint32 * 6),
        ("seconds", ctypes.c_uint64),
        ("micros", ctypes.c_uint64),
    ]


def birth_us(pid, exe):
    if sys.platform == "linux":
        proc = Path("/proc") / str(pid)
        try:

            def ticks():
                return int((proc / "stat").read_bytes().rsplit(b") ", 1)[1].split()[19])

            start = ticks()
            if (
                pid <= 1
                or proc.stat().st_uid != os.geteuid()
                or os.readlink(proc / "exe") != str(exe)
                or ticks() != start
            ):
                raise Hold("foreign_process")
            boot = int(
                next(
                    line.split()[1]
                    for line in Path("/proc/stat").read_bytes().splitlines()
                    if line.startswith(b"btime ")
                )
            )
            return boot * 1000000 + start * 1000000 // os.sysconf("SC_CLK_TCK")
        except (OSError, ValueError, IndexError, StopIteration):
            raise Hold("foreign_process") from None
    lib = ctypes.CDLL("/usr/lib/libproc.dylib")
    info = _BSDInfo()
    size = ctypes.sizeof(info)
    buf = ctypes.create_string_buffer(4096)
    if (
        pid <= 1
        or pid >= 2**31
        or lib.proc_pidinfo(pid, 3, ctypes.c_uint64(0), ctypes.byref(info), size)
        != size
        or info.uid != os.geteuid()
        or info.pid != pid
        or lib.proc_pidpath(pid, buf, len(buf)) <= 0
        or Path(os.fsdecode(buf.value)) != exe
    ):
        raise Hold("foreign_process")
    return info.seconds * 1_000_000 + info.micros
