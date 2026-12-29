"""Private scratch leases for source installations. No scans of system temp or media."""

import fcntl
import os
import re
import shutil
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path

_NAME = re.compile(r"\.render-mc-[0-9a-f]{32}")
_ID = re.compile(r"[0-9a-f]{32}")
_MARKER = ".memorycurator-scratch-v1"


def _private(path):
    entry = path.lstat()
    return (
        stat.S_ISDIR(entry.st_mode)
        and entry.st_uid == os.getuid()
        and not entry.st_mode & 0o077
    )


def _identity(path, fd):
    entry = os.fstat(fd)
    if not os.path.samestat(entry, path.lstat()):
        raise ValueError("scratch_replaced")
    return f"{path.name}:{entry.st_dev}:{entry.st_ino}".encode()


@contextmanager
def _lease(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def temporary(parent):
    """Keep an exclusive lease until cleanup. Pass the fd to long-running children."""
    path = Path(parent) / (".render-mc-" + uuid.uuid4().hex)
    path.mkdir(mode=0o700)
    with _lease(path) as fd:
        identity = _identity(path, fd)
        with (path / _MARKER).open("xb") as marker:
            marker.write(identity)
        try:
            yield path, fd
        finally:
            if _identity(path, fd) == identity:
                shutil.rmtree(path)


def _children(parent, pattern):
    if parent.exists() and _private(parent):
        for child in parent.iterdir():
            try:
                if pattern.fullmatch(child.name) and _private(child):
                    yield child
            except FileNotFoundError:
                continue


def _locations(root):
    # Only known private layouts. Never descend into collection or edition folders.
    yield root
    cache = root / "dependencies"
    if cache.exists() and _private(cache):
        yield cache
    yield from _children(root / "auditions", re.compile(r"[0-9a-f]{64}"))
    base = root / "installation"
    if not base.exists() or not _private(base):
        return
    for tenant in _children(base / "studio", _ID):
        yield tenant
        for job in _children(tenant, _ID):
            yield job
            yield from _children(
                job, re.compile("albums|slideshows|reels|timeline|documentary|capsule")
            )


def _size(path, device):
    total = 0
    for child in path.iterdir():
        entry = child.lstat()
        if entry.st_dev != device or entry.st_uid != os.getuid():
            raise ValueError("foreign_scratch_entry")
        if stat.S_ISDIR(entry.st_mode):
            total += _size(child, device)
        elif stat.S_ISREG(entry.st_mode) and entry.st_nlink == 1:
            total += entry.st_size
    return total


def sweep(root, *, apply=False):
    """Caller owns the studio lock. Report logical bytes, never follow links."""
    report = {
        "eligible": 0,
        "eligible_bytes": 0,
        "removed": 0,
        "removed_bytes": 0,
        "skipped": 0,
    }
    if not root.exists():
        return report
    if not _private(root) or root.resolve() != root:
        raise ValueError("unsafe_scratch_root")
    for parent in _locations(root):
        for path in _children(parent, _NAME):
            try:
                with _lease(path) as fd:
                    identity = _identity(path, fd)
                    marker = (path / _MARKER).lstat()
                    if not stat.S_ISREG(marker.st_mode) or marker.st_nlink != 1:
                        raise ValueError("invalid_scratch_marker")
                    with os.fdopen(
                        os.open(_MARKER, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb"
                    ) as stream:
                        if stream.read(len(identity) + 1) != identity:
                            raise ValueError("invalid_scratch_marker")
                    size = _size(path, parent.stat().st_dev)
                    report["eligible"] += 1
                    report["eligible_bytes"] += size
                    if apply and _identity(path, fd) == identity:
                        shutil.rmtree(path)
                        report["removed"] += 1
                        report["removed_bytes"] += size
            except (OSError, ValueError, RecursionError):
                report["skipped"] += 1
    return report
