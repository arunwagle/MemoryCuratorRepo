"""A service-free CLI surface. Only a packaged native launcher can install."""

import json
import subprocess
import sys
from pathlib import Path

from .telemetry import report


def dispatch(args):
    root = Path.home() / "Library/Application Support/MemoryCurator"
    action = args.local_action
    read_only = action in {"status", "doctor"}
    if sys.platform != "darwin":
        event = report("release_unavailable")
    elif read_only:
        from .health import observe

        event = observe(root)
    elif action == "stop":
        from .lifecycle import request_stop

        try:
            event = request_stop(root)
        except (OSError, RuntimeError, ValueError):
            event = report("blocked")
    else:
        launcher = Path(__file__).resolve().parent / "bin/memory-curator-local"
        event = report("release_unavailable")
        if launcher.is_file() and not launcher.is_symlink():
            try:
                run = subprocess.run(
                    [launcher, "local", action, "--json"],
                    capture_output=True,
                    timeout=960,
                    check=False,
                )
                event = json.loads(run.stdout)
            except (OSError, ValueError, subprocess.SubprocessError):
                event = report("blocked")
    if args.json:
        print(json.dumps(event, sort_keys=True))
    else:
        print(event["state"], event["reason_code"], event["next_action"])
        if action == "doctor":
            print("Verified components", ", ".join(event["components"]) or "none")
    if read_only or event["ready"] or event["state"] == "stopped":
        return 0
    return 4 if event["retryable"] else 3
