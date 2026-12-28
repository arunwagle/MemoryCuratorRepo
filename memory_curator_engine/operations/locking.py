"""Consume an inherited lock. The coordinator must never pass it to a service."""

import fcntl
import os
from contextlib import contextmanager
from contextvars import ContextVar
from threading import get_ident

from .state import check_private, read_journal

_ownership = ContextVar("installation_ownership", default=None)


def require_coordinator(root):
    held = _ownership.get()
    if not held:
        raise ValueError("installation_lock_required")
    pid, thread, lock, state, journal = held
    if (
        pid != os.getpid()
        or thread != get_ident()
        or not os.path.samestat(os.fstat(state), (root / "state").lstat())
        or not os.path.samestat(
            os.fstat(lock), (root / "state/installation.lock").lstat()
        )
        or read_journal(state) != journal
    ):
        raise ValueError("installation_owner_changed")
    return journal


@contextmanager
def coordinator(lock_fd, state_fd, installation_id, revision):
    """Own both descriptors. Close without LOCK_UN, which would affect duplicates."""
    try:
        for fd in (lock_fd, state_fd):
            os.set_inheritable(fd, False)
        check_private(os.fstat(state_fd), directory=True)
        info = os.fstat(lock_fd)
        check_private(info)
        current = os.stat("installation.lock", dir_fd=state_fd, follow_symlinks=False)
        if not os.path.samestat(info, current):
            raise ValueError("wrong_installation_lock")
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        journal = read_journal(state_fd)
        if (
            journal.installation_id != installation_id
            or journal.revision != revision
            or journal.phase != "staged"
        ):
            raise ValueError("stale_installation_handoff")
        token = _ownership.set((os.getpid(), get_ident(), lock_fd, state_fd, journal))
        try:
            yield journal
        finally:
            _ownership.reset(token)
    finally:
        os.close(lock_fd)
        os.close(state_fd)
