"""Only enumerated operational facts may leave the local coordinator."""

from time import time
from uuid import uuid4

REASONS = {
    "ready": ("none", "none", False),
    "absent": ("missing", "setup", False),
    "stopped": ("none", "start", False),
    "stale": ("unknown", "start", True),
    "starting": ("busy", "wait", True),
    "draining": ("busy", "wait", True),
    "capacity_busy": ("busy", "wait", True),
    "repair_cooldown": ("busy", "wait", True),
    "release_unavailable": ("blocked", "install_verified_release", False),
    "installation_incomplete": ("blocked", "inspect_installation", False),
    "incompatible": ("blocked", "inspect_release", False),
    "database_unavailable": ("blocked", "inspect_storage", False),
    "temporal_unavailable": ("blocked", "inspect_service", False),
    "worker_unavailable": ("blocked", "inspect_worker", False),
    "blocked": ("blocked", "doctor", False),
}


def report(reason, *, observed=None, elapsed_ms=0, components=(), capabilities=()):
    if reason not in REASONS:
        reason = "blocked"
    kind, action, retry = REASONS[reason]
    now = int(time()) if observed is None else int(observed)
    ready = reason == "ready"
    state = (
        reason
        if reason in ("absent", "ready", "starting", "draining", "stopped")
        else ("unknown" if reason == "stale" else "blocked")
    )
    return {
        "schema_version": 1,
        "operation_id": uuid4().hex,
        "state": state,
        "ready": ready,
        "observed_at": now,
        "fresh_until": now + 30,
        "admission": "open" if ready else "closed",
        "effective_profile": "balanced",
        "failure_class": kind,
        "components": [
            name for name in ("postgres", "temporal", "worker") if name in components
        ],
        "capabilities": [
            name for name in ("cpu", "gpu", "models", "codecs") if name in capabilities
        ],
        "reason_code": reason,
        "retryable": retry,
        "next_action": action,
        "elapsed_ms": max(0, int(elapsed_ms)),
    }


def emit(event, sink=None):
    """Optional local diagnostic sink. No export and no arbitrary attributes."""
    if sink is None:
        return False
    try:
        code = event["reason_code"]
        if code not in REASONS:
            return False
        sink(
            {
                "name": "memorycurator.local",
                "attributes": {"reason": code, "retryable": REASONS[code][2]},
            }
        )
        return True
    except (KeyError, OSError, TimeoutError, ValueError, TypeError, RuntimeError):
        return False
