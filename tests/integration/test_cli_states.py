import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Contracts(unittest.TestCase):
    def test_l09(self):
        with tempfile.TemporaryDirectory() as temp:
            for action in ("--help", "status", "doctor", "setup", "start", "stop"):
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "memory_curator_engine",
                        "local",
                        action,
                        "--json",
                    ],
                    env={**os.environ, "HOME": temp},
                    capture_output=True,
                    check=False,
                    timeout=20,
                )
                if action == "--help":
                    self.assertEqual(result.returncode, 0)
                    continue
                data = json.loads(result.stdout)
                self.assertEqual(data["schema_version"], 1)
                self.assertFalse(data["ready"])
                self.assertNotIn(temp, result.stdout.decode())
                if action in ("start", "setup"):
                    self.assertEqual(result.returncode, 3)
                self.assertFalse(
                    (Path(temp) / "Library/Application Support/MemoryCurator").exists()
                )
