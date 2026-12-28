import tempfile
import unittest
from pathlib import Path

from memory_curator_engine.operations.health import observe, publish


class Contracts(unittest.TestCase):
    def test_l18(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            state = root / "state"
            state.mkdir(mode=0o700)
            record = publish(state, "ready")
            self.assertEqual(
                observe(root, now=record["fresh_until"])["state"], "unknown"
            )
            self.assertFalse(observe(root)["ready"])

    def test_l05(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "absent"
            self.assertEqual(observe(root)["state"], "absent")
            self.assertFalse(root.exists())
