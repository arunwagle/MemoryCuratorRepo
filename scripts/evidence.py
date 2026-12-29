"""Strict evidence validation, independent of local method discovery."""

import hashlib
import json
import re
import subprocess
import time
from collections import Counter

from check_r1 import REGISTRY, ROOT, TARGETS
from qualify_local import digest, expected


def require(condition):
    if not condition:
        raise ValueError("incomplete_or_mismatched_evidence")


def validate_report(data, sha, now, *, private_mac=False):
    targets = ("macos-arm64",) if private_mac else TARGETS
    require(
        data.get("scope", "distribution")
        == ("private-mac" if private_mac else "distribution")
    )
    required = {key: test for key, test in expected().items() if key[0] in targets}
    require(
        data["schema"] == 1 and data["sha"] == sha and re.fullmatch("[a-f0-9]{40}", sha)
    )
    require(data["registry"] == digest(REGISTRY) and data["r0"] == "PASS")
    require(set(data["targets"]) == set(targets))
    for target, run in data["targets"].items():
        require(run["lock"] == digest(ROOT / "deploy/local/locks" / (target + ".json")))
        require(run["isolation"] == "disposable" and run["outbound_denied"] is True)
        require(
            re.fullmatch("[a-f0-9]{64}", run["bundle"]) and run["cleanup"] == "PASS"
        )
        require(
            0 <= now - run["finished"] <= 86400
            and 0 < run["finished"] - run["started"] <= 3600
        )
    counts = Counter()
    seen = set()
    receipts = set()
    for row in data["observations"]:
        key = row["target"], row["case"], row["subcase"]
        require(key in required and key not in seen and row["test"] == required[key])
        seen.add(key)
        require(
            row["status"] == "PASS"
            and type(row["attempt"]) is int
            and row["attempt"] == 1
        )
        require(row["bundle"] == data["targets"][key[0]]["bundle"])
        require(row["sha"] == sha and re.fullmatch("[a-f0-9]{64}", row["digest"]))
        require(row["digest"] not in receipts)
        receipts.add(row["digest"])
        require(type(row["elapsed_ms"]) is int and row["elapsed_ms"] > 0)
        for name in ("egress", "duplicate_effects", "original_changes", "leaks"):
            require(type(row[name]) is int and row[name] == 0)
        if key[2] == "reboot":
            require(row["boot_changed"] is True)
        counts[key[0]] += 1
    require(seen == set(required) and dict(counts) == data["counts"])
    require(all(type(v) is int for v in data["counts"].values()))
    if private_mac:
        return {
            "qualification": "PRIVATE_MAC_HOST_PASS",
            "distribution": False,
            "linux": "UNVERIFIED",
            "sha": sha,
            "counts": dict(counts),
        }
    return {"qualification": "PASS", "sha": sha, "counts": dict(counts)}


def unique(pairs):
    require(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def verify(folder, *, private_mac=False):
    require(folder.resolve() == folder.absolute())
    for name in ("report.json", "report.sig"):
        file = folder / name
        require(
            file.is_file()
            and not file.is_symlink()
            and 0 < file.stat().st_size <= 2**20
        )
    require(
        not subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=all"],
            cwd=ROOT,
            timeout=10,
        )
    )
    # Only a protected, reviewed lab public key in the candidate can authorize reports.
    key = ROOT / "deploy/local/qualification-public.pem"
    require(key.is_file() and not key.is_symlink())
    raw = (folder / "report.json").read_bytes()
    require(len(raw) <= 2**20)
    subprocess.run(
        [
            "openssl",
            "dgst",
            "-sha256",
            "-verify",
            key,
            "-signature",
            folder / "report.sig",
        ],
        input=raw,
        check=True,
        stdout=subprocess.DEVNULL,
        timeout=10,
    )
    sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    data = json.loads(raw, object_pairs_hook=unique)
    summary = validate_report(data, sha, time.time(), private_mac=private_mac)
    for row in data["observations"]:
        file = folder / row["digest"]
        require(
            file.is_file() and not file.is_symlink() and digest(file) == row["digest"]
        )
    summary["digest"] = hashlib.sha256(raw).hexdigest()
    return summary
