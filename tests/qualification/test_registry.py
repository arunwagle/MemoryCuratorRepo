import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_r0
import check_r1


class Registry(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(check_r1.REGISTRY.read_text())

    def test_base_ids(self):
        ids = sorted(check_r0.case_names(check_r0.discover_base(ROOT / "tests")))
        self.assertEqual(
            ids, Path(__file__).with_name("r0_ids.txt").read_text().splitlines()
        )

    def test_discovery_boundary(self):
        with TemporaryDirectory() as tmp:
            for name in ("integration", "performance", "resilience", "qualification"):
                root = Path(tmp) / name
                root.mkdir()
                (root / "__init__.py").write_text(
                    "raise RuntimeError('host suite imported')"
                )
            self.assertEqual(check_r0.discover_base(Path(tmp)).countTestCases(), 0)

    def test_duplicate_missing_and_malformed(self):
        rows = self.data["cases"]
        for changed in (
            rows[:-1],
            rows + [rows[0]],
            *[
                rows[:-1] + [rows[-1] | patch]
                for patch in (
                    {"id": "L23"},
                    {"owner": ""},
                    {"targets": []},
                    {"test_id": rows[0]["test_id"]},
                )
            ],
        ):
            with self.assertRaises(ValueError):
                check_r1.validate({"version": 1, "cases": changed})

    def test_inventory_never_executes(self):
        cases = check_r1.validate(self.data)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "test_local_bundle.py").write_text(
                "raise RuntimeError()\nclass Contracts:\n def test_l01(self): pass"
            )
            rows = check_r1.inventory(cases, root)
            self.assertEqual(len(rows), 22)
            self.assertEqual({x["status"] for x in rows}, {"UNVERIFIED"})
            self.assertEqual(rows[0]["reason"], "not_run")
            self.assertEqual(rows[1]["reason"], "missing_test")

    def test_metadata_is_not_qualification(self):
        for options, code in [([], 1), (["--registry-only"], 0)]:
            result = subprocess.run(
                [sys.executable, str(check_r1.ROOT / "scripts/check_r1.py"), *options],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, code)
            self.assertEqual(json.loads(result.stdout)["qualification"], "UNVERIFIED")
