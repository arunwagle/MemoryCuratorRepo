"""Observation never installs dependencies or writes a health record."""

import json
import os
import time

from .postgres_identity import Hold, atomic, birth_us, private_dir, read
from .telemetry import REASONS, report


def publish(state, reason, *, elapsed_ms=0, components=(), capabilities=()):
    event = report(
        reason, elapsed_ms=elapsed_ms, components=components, capabilities=capabilities
    )
    atomic(state / "services.json", json.dumps(event).encode())
    return event


def observe(root, *, now=None):
    now = time.time() if now is None else now
    state = root / "state"
    if not os.path.lexists(root):
        return report("absent")
    try:
        private_dir(root)
        private_dir(state)
        if not os.path.lexists(state / "services.json"):
            return report("installation_incomplete")
        raw = json.loads(read(state / "services.json"))
        stamp = raw["observed_at"]
        code = raw["reason_code"]
        if raw["schema_version"] != 1 or type(stamp) is not int or code not in REASONS:
            raise ValueError
        if code in ("ready", "starting", "draining"):
            if not 0 <= now - stamp < 30:
                return report("stale")
            if code == "ready":
                owner = json.loads(read(state / "live.json"))
                for pid, exe, birth in owner:
                    from pathlib import Path

                    if birth_us(pid, Path(exe)) != birth:
                        return report("stale")
                if len(owner) != 3:
                    return report("stale")
                if set(raw["components"]) != {"postgres", "temporal", "worker"}:
                    return report("stale")
                if os.path.lexists(state / "stop"):
                    return report("draining")
        return report(
            code,
            observed=stamp,
            components=raw["components"],
            capabilities=raw["capabilities"],
            elapsed_ms=raw["elapsed_ms"],
        )
    except (Hold, KeyError, ValueError, TypeError, OSError, OverflowError):
        return report("installation_incomplete")
