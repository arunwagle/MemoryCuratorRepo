"""Independent lab controller. Never execute host faults on this workstation."""

import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

from check_r1 import REGISTRY, ROOT, TARGETS, validate

# Only reviewed controller digests may dispatch destructive guest cases.
# Empty until separate disposable lab provisioning and operator review.
CONTROLLERS = {}
EXTRA = {
    "L04": ["reboot", "worker_loss"],
    "L09": ["absent", "healthy", "unavailable"],
    "L15": ["pressure"],
    "L19": ["sleep"],
    "L20": ["background", "balanced", "performance", "sustained"],
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected():
    cases = validate(json.loads(REGISTRY.read_bytes()))
    return {
        (target, c["id"], sub): c["test_id"]
        for target in TARGETS
        for c in cases
        for sub in ["default", *EXTRA.get(c["id"], [])]
    }


def collect(controller, target, sha, minutes=60):
    if target not in TARGETS or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("candidate")
    if (
        not controller.is_absolute()
        or controller.resolve() != controller
        or digest(controller) != CONTROLLERS.get(target)
    ):
        raise ValueError("unverified_lab_controller")
    if not 1 <= minutes <= 60:
        raise ValueError("invalid_budget")
    deadline = time.monotonic() + minutes * 60
    for (host, case, sub), test in sorted(expected().items()):
        if target != host:
            continue
        remaining = deadline - time.monotonic()
        if remaining < 1:
            raise ValueError("budget_exhausted")
        # The pinned external driver provisions a new isolated guest, verifies
        # clean prerequisites and collects signed observations outside the guest.
        subprocess.run(
            [controller, "guest", target, sha, case, sub, test, digest(REGISTRY)],
            check=True,
            timeout=remaining,
            env={"PATH": "/usr/bin:/bin"},
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("controller", type=Path)
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("sha")
    options = parser.parse_args()
    collect(options.controller, options.target, options.sha)
