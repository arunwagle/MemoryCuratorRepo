"""Exercise fresh setup, healthy reuse, verified shutdown and restart."""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from test_mac_install import exercise


class Contracts(unittest.TestCase):
    def test_l01(self):
        exercise(Path(os.environ["MC_LAB_KIT"]))
