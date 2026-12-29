"""Inventory or verify independently signed R1 host evidence."""

import argparse
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "tests/qualification/cases.json"
TARGETS = ("macos-arm64", "linux-x86_64")
REQUIRED = {f"L{i:02d}" for i in range(1, 23)}


def validate(data):
    if (
        not isinstance(data, dict)
        or data.get("version") != 1
        or not isinstance(data.get("cases"), list)
    ):
        raise ValueError("Unsupported R1 registry")
    seen = set()
    for case in data["cases"]:
        if not isinstance(case, dict) or not all(
            isinstance(case.get(k), str) and case[k].strip()
            for k in ("id", "owner", "fixture", "expected", "test_id")
        ):
            raise ValueError("Incomplete case")
        key = case["id"]
        if key in seen or key not in REQUIRED:
            raise ValueError(f"Duplicate or unknown case: {key}")
        if case.get("targets") != list(TARGETS):
            raise ValueError(f"Invalid coverage: {key}")
        if not re.fullmatch(
            r"test_[a-z0-9_]+\.Contracts\.test_" + key.lower(), case["test_id"]
        ):
            raise ValueError(f"Invalid test ID: {key}")
        seen.add(key)
    if seen != REQUIRED:
        raise ValueError(f"Missing cases: {sorted(REQUIRED - seen)}")
    return data["cases"]


def inventory(cases, directory):
    rows = []
    for case in cases:
        module, cls, method = case["test_id"].split(".")
        path = directory / (module + ".py")
        if directory == ROOT / "tests/integration" and not path.is_file():
            path = ROOT / "tests/resilience" / (module + ".py")
        found = path.is_file() and any(
            isinstance(node, ast.ClassDef)
            and node.name == cls
            and any(
                isinstance(fn, ast.FunctionDef) and fn.name == method
                for fn in node.body
            )
            for node in ast.parse(path.read_text(encoding="utf8")).body
        )
        rows.append(
            {
                "id": case["id"],
                "test_id": case["test_id"],
                "targets": case["targets"],
                "status": "UNVERIFIED",
                "reason": "not_run" if found else "missing_test",
            }
        )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry-only",
        action="store_true",
        help="Check metadata only, without claiming execution",
    )
    parser.add_argument(
        "--verify", type=Path, help="Verify a signed candidate report and all evidence"
    )
    parser.add_argument(
        "--verify-private-mac",
        type=Path,
        help="Verify independent Mac-only host evidence. Never qualifies distribution.",
    )
    args = parser.parse_args()
    private_mac = args.verify_private_mac is not None
    if private_mac:
        if args.verify:
            parser.error("Select a single qualification scope")
        args.verify = args.verify_private_mac
    if args.verify:
        if args.registry_only:
            parser.error("Cannot combine registry and verification")
        import subprocess

        from evidence import verify

        try:
            summary = verify(args.verify, private_mac=private_mac)
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
            print(
                json.dumps(
                    {
                        "qualification": "BLOCKED",
                        "reason": "invalid_or_missing_evidence",
                    }
                )
            )
            return 1
        print(json.dumps(summary, indent=2))
        return 0
    try:
        cases = validate(json.loads(REGISTRY.read_text(encoding="utf8")))
        rows = inventory(cases, ROOT / "tests/integration")
    except (ValueError, OSError, SyntaxError) as error:
        parser.error(str(error))
    print(
        json.dumps(
            {
                "version": 1,
                "registry": "valid",
                "qualification": "UNVERIFIED",
                "cases": rows,
            },
            indent=2,
        )
    )
    return 0 if args.registry_only else 1


if __name__ == "__main__":
    raise SystemExit(main())
