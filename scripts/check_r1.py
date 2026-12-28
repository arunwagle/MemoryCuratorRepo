"""C01 inventory only. Never execute host tests or issue a phase pass."""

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
    args = parser.parse_args()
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
