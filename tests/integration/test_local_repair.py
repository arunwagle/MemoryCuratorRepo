import tempfile
import unittest
from pathlib import Path

from memory_curator_engine.operations.repair import Hold, begin, recovered


class Contracts(unittest.TestCase):
    def test_l12(self):
        with tempfile.TemporaryDirectory() as d:
            begin(Path(d), 1)
            with self.assertRaises(Hold):
                begin(Path(d), 120)
            begin(Path(d), 121)
            recovered(Path(d))
            begin(Path(d), 122)
