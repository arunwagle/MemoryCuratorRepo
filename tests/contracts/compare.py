"""Independent, path-relative evidence checks for disposable R0 workspaces."""

import hashlib
import json
from datetime import datetime


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def hashes(root, *, exclude_output=False):
    result = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if exclude_output and relative.parts[0] == "MemoryCurator Output":
            continue
        if path.is_file():
            result[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def plan_facts(workspace):
    clock = read(workspace / "timeline.json")["media"]
    sources = read(workspace / "selection.json")["sources"]
    return {
        "scope": read(workspace / "brief.json")["scope"],
        "captures": [
            [name, datetime.fromisoformat(record["time"]).isoformat()]
            for name, record in clock.items()
            if sources[name]["status"] == "candidate"
        ],
        "copies": {
            name: row["original"]
            for name, row in sources.items()
            if row["status"] == "exact_copy"
        },
    }


def differences(case, facts, edition, draft):
    """Report contract fields that drifted, without printing any media contents."""
    expected = {
        "captures": case["captures"],
        "scope": "albums",
        "copies": case.get("copies", {}),
    }
    drift = {key for key in expected if facts[key] != expected[key]}
    if hashes(edition) != {name: row["sha256"] for name, row in draft.items()}:
        drift.add("delivery")
    return drift
