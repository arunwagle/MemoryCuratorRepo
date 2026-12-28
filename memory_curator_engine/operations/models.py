"""Deterministic local capability resolution. No provider or credential access."""

import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import BinaryIO

from .state import check_private


@dataclass(frozen=True)
class Model:
    capability: str
    name: str
    revision: str
    target: str
    license_id: str
    sha256: str
    size: int
    memory: int
    quality: int
    expires: int

    def signed_bytes(self) -> bytes:
        return json.dumps(
            {"model": asdict(self), "schema": 1}, sort_keys=True, separators=(",", ":")
        ).encode()

    @property
    def identity(self):
        return hashlib.sha256(self.signed_bytes()).hexdigest()


@dataclass(frozen=True)
class Request:
    capability: str
    minimum_quality: int
    required: bool = True
    allow_first_cut: bool = False


@dataclass(frozen=True)
class Policy:
    """Trusted inputs from the launcher. Use and download are independent."""

    target: str
    licenses: frozenset[str]
    approved: frozenset[str]  # Digests of exact signed descriptors
    memory_bytes: int
    cache_bytes: int
    reserve_bytes: int
    offline: bool = True
    downloads: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Resolution:
    status: str
    reason: str
    model: Model | None = None


class _Hold(Exception):
    pass


def _valid(m: Model):
    labels = (m.capability, m.name, m.revision, m.target, m.license_id)
    return (
        all(
            isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,128}", v)
            for v in labels
        )
        and isinstance(m.sha256, str)
        and re.fullmatch("[0-9a-f]{64}", m.sha256)
        and all(type(v) is int and 0 < v < 2**63 for v in (m.size, m.memory, m.expires))
        and type(m.quality) is int
        and 0 <= m.quality <= 100
    )


@contextmanager
def _exclusive(cache_fd):
    # Independent open file descriptions serialize concurrent callers even
    # when the lifecycle coordinator supplied the same directory descriptor.
    check_private(os.fstat(cache_fd), directory=True)
    fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY, dir_fd=cache_fd)
    try:
        end = time.monotonic() + 5
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise _Hold("cache_busy")
                time.sleep(0.02)
        yield fd
    finally:
        os.close(fd)


def _file(directory, model, *, private):
    try:
        fd = os.open(
            model.sha256, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size != model.size:
            raise _Hold("invalid_model_file")
        if private:
            check_private(info)
            if stat.S_IMODE(info.st_mode) != 0o400:
                raise _Hold("invalid_model_mode")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def _verify(source, model, out=None):
    h = hashlib.sha256()
    remaining = model.size
    while remaining:
        chunk = source.read(min(remaining, 1024 * 1024))
        if not chunk or len(chunk) > remaining:
            raise _Hold("model_size")
        h.update(chunk)
        if out is not None:
            out.write(chunk)
        remaining -= len(chunk)
    if source.read(1) or h.hexdigest() != model.sha256:
        raise _Hold("model_integrity")


def _available_bytes(fd, p):
    # This directory is dedicated to model payloads. Count partials too.
    used = 0
    for name in os.listdir(fd):
        item = os.stat(name, dir_fd=fd, follow_symlinks=False)
        check_private(item)
        used += item.st_size
    space = os.fstatvfs(fd)
    return min(p.cache_bytes - used, space.f_bavail * space.f_frsize - p.reserve_bytes)


def _publish(fd, model, stream):
    temp = ".partial-" + secrets.token_hex(16)
    raw = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
    try:
        with os.fdopen(raw, "wb") as out:
            _verify(stream, model, out)
            out.flush()
            os.fchmod(out.fileno(), 0o400)
            os.fsync(out.fileno())
        if model.expires <= time.time():
            raise _Hold("expired_model")
        # Same-directory exclusive publication. Never overwrite existing bytes.
        os.link(temp, model.sha256, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
    finally:
        os.unlink(temp, dir_fd=fd)
    os.fsync(fd)


def ensure_capability(
    request: Request,
    *,
    catalog: tuple[tuple[Model, bytes], ...],
    policy: Policy,
    cache_fd: int,
    verify: Callable[[bytes, bytes], bool],
    preload_fd: int | None = None,
    fetch: Callable[[str], BinaryIO] | None = None,
) -> Resolution:
    """Resolve one local model. The trusted caller owns roots and signed catalog.

    Only a separately granted digest can reach the bounded distribution adapter.
    It receives no media, user-supplied URL, provider key or invocation rights.
    """

    def unavailable(reason):
        if request.required is False and request.allow_first_cut is True:
            return Resolution("first_cut", reason)
        return Resolution("hold", reason)

    if (
        sys.platform != "darwin"
        or os.uname().machine != "arm64"
        or policy.target != "macos-arm64"
        or not all(
            isinstance(grant, frozenset)
            for grant in (policy.licenses, policy.approved, policy.downloads)
        )
        or type(request.minimum_quality) is not int
        or not 0 <= request.minimum_quality <= 100
        or any(
            type(x) is not int or x < 0
            for x in (policy.memory_bytes, policy.cache_bytes, policy.reserve_bytes)
        )
    ):
        return Resolution("hold", "invalid_policy")
    eligible = []
    reason = "unavailable"
    try:
        for m, signature in catalog:
            if m.capability != request.capability:
                continue
            if not _valid(m) or verify(m.signed_bytes(), signature) is not True:
                raise _Hold("invalid_descriptor")
            if m.identity not in policy.approved or m.license_id not in policy.licenses:
                reason = "model_denied"
            elif m.expires <= time.time():
                reason = "expired_model"
            elif m.target != policy.target or m.quality < request.minimum_quality:
                reason = "incompatible_model"
            elif m.memory > policy.memory_bytes or m.size > policy.cache_bytes:
                reason = "capacity_limit"
            else:
                eligible.append(m)
        if not eligible:
            return unavailable(reason)
        eligible.sort(key=lambda m: (-m.quality, m.memory, m.size, m.identity))
        with _exclusive(cache_fd) as fd:
            eligible = [m for m in eligible if m.expires > time.time()]
            if not eligible:
                return unavailable("expired_model")
            for m in eligible:
                stream = _file(fd, m, private=True)
                if stream is not None:
                    with stream:
                        _verify(stream, m)
                    if m.expires <= time.time():
                        raise _Hold("expired_model")
                    return Resolution("ready", "cache", m)
            if preload_fd is None:
                if policy.offline is not False:
                    return unavailable("offline_missing")
                eligible = [m for m in eligible if m.identity in policy.downloads]
                if not eligible or fetch is None:
                    return unavailable("download_denied")
            available = _available_bytes(fd, policy)
            eligible = [m for m in eligible if m.size <= available]
            if not eligible:
                return unavailable("storage_limit")
            if preload_fd is not None:
                for m in eligible:
                    stream = _file(preload_fd, m, private=False)
                    if stream is not None:
                        with stream:
                            _publish(fd, m, stream)
                        return Resolution("ready", "preload", m)
                return unavailable("preload_missing")
            m = eligible[0]
            if m.expires <= time.time():
                return unavailable("expired_model")
            with fetch(m.sha256) as stream:
                _publish(fd, m, stream)
            return Resolution("ready", "acquired", m)
    except _Hold as exc:
        return Resolution("hold", str(exc))
    except (OSError, ValueError):
        return Resolution("hold", "model_io_failed")
