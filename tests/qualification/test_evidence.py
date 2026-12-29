import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import evidence
import qualify_local


class Evidence(unittest.TestCase):
    def test_verify(self):
        sha = "1" * 40
        data = {
            "schema": 1,
            "registry": evidence.digest(evidence.REGISTRY),
            "r0": "PASS",
            "sha": sha,
            "targets": {},
            "counts": {},
            "observations": [],
        }
        for (target, case, sub), test in qualify_local.expected().items():
            data["targets"][target] = {
                "lock": evidence.digest(
                    evidence.ROOT / "deploy/local/locks" / (target + ".json")
                ),
                "bundle": "2" * 64,
                "started": 10,
                "finished": 30,
                "outbound_denied": True,
                "cleanup": "PASS",
                "isolation": "disposable",
            }
            data["counts"][target] = data["counts"].get(target, 0) + 1
            data["observations"].append(
                {
                    "target": target,
                    "case": case,
                    "subcase": sub,
                    "test": test,
                    "status": "PASS",
                    "attempt": 1,
                    "sha": sha,
                    "bundle": "2" * 64,
                    "digest": format(len(data["observations"]), "064x"),
                    "elapsed_ms": 10,
                    "egress": 0,
                    "duplicate_effects": 0,
                    "original_changes": 0,
                    "leaks": 0,
                    "boot_changed": True,
                }
            )
        self.assertEqual(
            evidence.validate_report(data, sha, 40)["qualification"], "PASS"
        )
        mac = deepcopy(data)
        mac["scope"] = "private-mac"
        mac["targets"].pop("linux-x86_64")
        mac["counts"].pop("linux-x86_64")
        mac["observations"] = [
            r for r in mac["observations"] if r["target"] == "macos-arm64"
        ]
        result = evidence.validate_report(mac, sha, 40, private_mac=True)
        self.assertFalse(result["distribution"])
        self.assertEqual(result["linux"], "UNVERIFIED")
        with self.assertRaises(ValueError):
            evidence.validate_report(mac, sha, 40)
        mac["observations"].pop()
        with self.assertRaises(ValueError):
            evidence.validate_report(mac, sha, 40, private_mac=True)
        for change in (
            lambda d: d["observations"].pop(),
            lambda d: d["observations"].append(d["observations"][0]),
            lambda d: d.update(counts={}),
            lambda d: d["observations"][1].update(
                digest=d["observations"][0]["digest"]
            ),
            lambda d: d["observations"][1].update(leaks=False),
            lambda d: d.update(sha="b" * 40),
            lambda d: d["observations"][0].update(status="SKIP"),
            lambda d: d["observations"][0].update(attempt=2),
            lambda d: d["observations"][0].update(egress=1),
            lambda d: d["targets"]["macos-arm64"].update(finished=-1),
        ):
            bad = deepcopy(data)
            change(bad)
            with self.assertRaises(ValueError):
                evidence.validate_report(bad, sha, 40)
        with self.assertRaises(ValueError):
            qualify_local.collect(Path(__file__).resolve(), "macos-arm64", sha)
