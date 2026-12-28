"""Consume an inherited lock. The coordinator must never pass it to a service."""

import fcntl
import os
from contextlib import contextmanager

from .state import check_private, read_journal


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
        yield journal
    finally:
        os.close(lock_fd)
        os.close(state_fd)
