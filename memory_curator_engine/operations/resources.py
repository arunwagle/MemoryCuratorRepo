"""Local admission ledger. Capacity and all reservations are integer quantities."""

import fcntl
import json
import os
import shutil
import sys
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import UUID

from .postgres_identity import Hold, atomic, command, private_dir, read


@dataclass(frozen=True)
class Budget:
    cpu: int = 0
    ram_mib: int = 0
    disk_mib: int = 0
    connections: int = 0
    gpu: int = 0
    workers: int = 0

    def __post_init__(self):
        if any(type(n) is not int or n < 0 for n in asdict(self).values()):
            raise Hold("invalid_capacity")

    def remaining(self, *claims):
        values = asdict(self)
        for claim in claims:
            for k, n in asdict(claim).items():
                values[k] -= n
        if min(values.values()) < 0:
            raise Hold("capacity_busy")
        return Budget(**values)


def cgroup_capacity(cores, memory, root, membership):
    """Clamp to each visible cgroup v2 ancestor, including the container root."""
    groups = [root]
    if membership.is_file():
        for line in membership.read_text().splitlines():
            if line.startswith("0::/"):
                for component in Path(line[4:]).parts:
                    if component in ("..", "/"):
                        break
                    groups.append(groups[-1] / component)
                break
    for group in groups:
        if (group / "memory.max").exists():
            limit = (group / "memory.max").read_text().strip()
            if limit != "max":
                memory = min(memory, int(limit) // 2**20)
        if (group / "cpu.max").exists():
            quota, period = (group / "cpu.max").read_text().split()
            if quota != "max":
                cores = min(cores, int(quota) // int(period))
    return cores, memory


def host_capacity():
    cores = os.cpu_count() or 1
    if sys.platform == "linux":
        cores = len(os.sched_getaffinity(0))
        memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2**20
        return cgroup_capacity(
            cores, memory, Path("/sys/fs/cgroup"), Path("/proc/self/cgroup")
        )
    else:
        memory = int(command("/usr/sbin/sysctl", "-n", "hw.memsize")) // 2**20
    return cores, memory


def capacity(root, profile="balanced"):
    # Development ceilings, not benchmark claims. GPU stays unavailable until verified.
    cores, memory = host_capacity()
    disk = shutil.disk_usage(root).free // 2**20
    limits = {
        "background": 1,
        "balanced": max(1, cores // 2),
        "performance": max(1, cores - 1),
    }
    if profile not in limits:
        raise Hold("invalid_profile")
    return Budget(
        min(limits[profile], max(0, cores - 1)),
        max(0, memory - max(2048, memory // 4)),
        max(0, disk - 2048),
        32,
        0,
        min(4, limits[profile]),
    )


CORE = Budget(1, 1536, 512, 24, 0, 1)


class Ledger:
    def __init__(self, state, limit):
        self.state = private_dir(state)
        self.limit = limit

    @contextmanager
    def _locked(self):
        fd = os.open(self.state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            file = self.state / "reservations.json"
            rows = json.loads(read(file)) if os.path.lexists(file) else {}
            yield rows
            data = json.dumps(rows, sort_keys=True).encode()
            if len(data) > 16384:
                raise Hold("capacity_busy")
            atomic(file, data)
        finally:
            os.close(fd)

    def reserve(self, key: UUID, amount: Budget):
        with self._locked() as rows:
            if key.hex in rows and rows[key.hex] != asdict(amount):
                raise Hold("reservation_conflict")
            rows[key.hex] = asdict(amount)
            return self.limit.remaining(*(Budget(**r) for r in rows.values()))

    def release(self, key: UUID, *, confirmed: bool):
        if confirmed is not True:
            raise Hold("release_unconfirmed")
        with self._locked() as rows:
            return rows.pop(key.hex, None) is not None
