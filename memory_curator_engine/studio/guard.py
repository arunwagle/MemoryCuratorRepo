"""Cooperative stage deadlines and per-reservation scratch space accounting."""

import os
import stat
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from ..operations.postgres_identity import Hold

_deadline = ContextVar("studio_deadline", default=None)
_scratch = ContextVar("studio_scratch", default=None)


def usage(folder, *, temporary=None):
    # Native tools can create transient lock links. Only the running worker's
    # own throwaway directory can contain them. Never traverse link targets.
    transient = Path(temporary) if temporary else None
    if transient and (
        transient.parent != folder or not transient.name.startswith(".render-")
    ):
        raise Hold("unsafe_plan_link")
    total = 0
    for base, dirs, files in os.walk(folder, followlinks=False, onerror=_walk_error):
        for name in dirs + files:
            try:
                entry = os.lstat(os.path.join(base, name))
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(entry.st_mode):
                if transient and Path(base).is_relative_to(transient):
                    continue
                raise Hold("unsafe_plan_link")
            if stat.S_ISREG(entry.st_mode):
                total += entry.st_size
    return total


def _walk_error(error):
    if not isinstance(error, FileNotFoundError):
        raise Hold("unreadable_workspace") from error


@contextmanager
def deadline(seconds):
    if type(seconds) is not int or seconds <= 0:
        raise Hold("budget_exceeded")
    until = time.monotonic() + seconds
    token = _deadline.set(min(_deadline.get() or until, until))
    try:
        yield
    finally:
        _deadline.reset(token)


@contextmanager
def scratch(folder, mib):
    if type(mib) is not int or mib <= 0 or _scratch.get() is not None:
        raise Hold("budget_exceeded")
    token = _scratch.set((folder, usage(folder) + mib * 1024**2))
    try:
        yield
        checkpoint(storage=True)
    finally:
        _scratch.reset(token)


def checkpoint(*, storage=False, temporary=None):
    limit = _deadline.get()
    if limit is not None and time.monotonic() >= limit:
        raise Hold("stage_deadline")
    current = _scratch.get()
    if (
        storage
        and current is not None
        and usage(current[0], temporary=temporary) > current[1]
    ):
        raise Hold("storage_budget")
