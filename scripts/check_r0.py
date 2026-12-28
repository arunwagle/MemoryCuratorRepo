"""Run installed-package contracts and write sanitized evidence for this job."""

import argparse
import json
import os
import platform
import subprocess
import sys
import time
import unittest
from importlib.metadata import version
from pathlib import Path

from smoke_trip import run as smoke

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "test_command_options",
    "test_stage_and_scope",
    "test_installed_entry_points",
    "test_repository_skill",
    "test_staged_album_edit",
    "test_plan_only_and_run_all",
    "test_named_workspace_commands",
    "test_all_phases_and_reset",
    "test_repeatable_capture_order_and_album_delivery",
    "test_scoped_video_and_capsule",
    "test_fallback_and_stub_evidence",
}


def case_names(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from case_names(test)
        else:
            yield test.id()


def discover_base(directory):
    """Keep optional host suites out of the installed-package test process."""
    directory = directory.resolve()
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    sys.path.insert(0, str(directory))
    try:
        for path in sorted(directory.iterdir()):
            if path.is_file() and path.match("test*.py"):
                suite.addTests(loader.loadTestsFromName(path.stem))
            elif (path / "__init__.py").is_file() and path.name not in {
                "integration",
                "performance",
                "qualification",
                "resilience",
            }:
                suite.addTests(loader.discover(str(path), top_level_dir=str(directory)))
    finally:
        sys.path.remove(str(directory))
    return suite


class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scenarios = {}

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if test.id().endswith(".test_repeatable_capture_order_and_album_delivery"):
            self.scenarios[subtest.params["case_id"]] = (
                "pass" if err is None else "fail"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--smoke", action="store_true", help="Run the decoded two-day check twice"
    )
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("R0 requires enabled assertions")
    revision = (
        os.environ.get("GITHUB_SHA")
        or subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    )
    fixture = json.loads((ROOT / "tests/contracts/expected/v1.json").read_text())
    report = {
        "fixture_version": fixture["fixture_version"],
        "reference": fixture["revision"],
        "revision": revision,
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "packages": {
            p: version(p)
            for p in (
                "memory-curator",
                "Pillow",
                "av",
                "imageio-ffmpeg",
                "opencv-python-headless",
                "numpy",
            )
        },
        "outcome": "fail",
    }
    start = time.monotonic()
    try:
        tests = discover_base(ROOT / "tests")
        ids = list(case_names(tests))
        present = {name.split(".")[-1] for name in ids if name.startswith("contracts.")}
        if missing := REQUIRED - present:
            raise SystemExit(f"Missing contract tests: {sorted(missing)}")
        report["contracts"] = sorted(present)
        if sum(not name.startswith("contracts.") for name in ids) < 60:
            raise SystemExit("Incomplete reference suite")
        runner = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult)
        result = runner.run(tests)
        report.update(
            scenarios=result.scenarios,
            tests=result.testsRun,
            skipped=len(result.skipped),
            errors=len(result.errors),
            failures=len(result.failures),
        )
        if not result.wasSuccessful() or result.skipped or result.expectedFailures:
            raise SystemExit(
                "Failed, skipped or expected-failure cases cannot qualify R0."
            )
        if set(result.scenarios) != set(fixture["scenarios"]):
            raise SystemExit("Missing scenario evidence")
        if args.smoke:
            repeat = unittest.defaultTestLoader.discover(
                str(ROOT / "tests/contracts"), top_level_dir=str(ROOT / "tests")
            )
            if set(case_names(repeat)) != {
                i for i in ids if i.startswith("contracts.")
            }:
                raise SystemExit("Repeated contract selection differs")
            second = runner.run(repeat)
            report["repeated_contracts"] = second.testsRun
            if (
                not second.wasSuccessful()
                or second.skipped
                or second.expectedFailures
                or second.scenarios != result.scenarios
            ):
                raise SystemExit("Repeated contracts failed or differed")
            runs = [smoke(), smoke()]
            report["smoke"] = runs

            def facts(row):
                return {
                    k: v
                    for k, v in row.items()
                    if k
                    not in {
                        "stage_seconds",
                        "max_stage_boundary_workspace_bytes",
                        "max_audio_drift_ms",
                    }
                }

            if facts(runs[0]) != facts(runs[1]):
                raise SystemExit("Repeated smoke run produced different semantic facts")
        report["outcome"] = "pass"
    finally:
        report["seconds"] = round(time.monotonic() - start, 3)
        evidence = json.dumps(report, sort_keys=True, indent=2)
        print(evidence)
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with Path(summary).open("a", encoding="utf8") as stream:
                stream.write(f"## R0 regression evidence\n\n```json\n{evidence}\n```\n")


if __name__ == "__main__":
    main()
