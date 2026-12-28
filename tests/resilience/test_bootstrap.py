"""Exercise a newly built native launcher with no Python or shell in PATH."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


class Contracts(unittest.TestCase):
    def test_l10(self):
        binary = Path(os.environ["MC_LAB_KIT"]) / "bin/memory-curator-local"
        with tempfile.TemporaryDirectory() as d:
            home = Path(d).resolve()
            result = subprocess.run(
                [binary, "probe", "--json"],
                cwd=home,
                env={"HOME": str(home), "PATH": ""},
                timeout=20,
                check=True,
                capture_output=True,
            )
            facts = json.loads(result.stdout)
            self.assertEqual(facts["target"], "macos-arm64")
            self.assertEqual(facts["installation"], "absent")
            self.assertFalse(list(home.iterdir()))
