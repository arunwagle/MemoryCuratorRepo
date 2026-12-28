import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from memory_curator_engine.operations.resources import Budget, Hold, Ledger, capacity


class Contracts(unittest.TestCase):
    def test_l15(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = Ledger(Path(d), Budget(2, 100, 100, 2, 1, 2))

            def claim(_):
                key = uuid4()
                try:
                    ledger.reserve(key, Budget(1, 1, 1, 1, 0, 1))
                except Hold:
                    return None
                return key

            with ThreadPoolExecutor(8) as pool:
                keys = list(filter(None, pool.map(claim, range(16))))
            self.assertEqual(len(keys), 2)
            for key in keys:
                with self.assertRaises(Hold):
                    ledger.release(key, confirmed=False)
                self.assertTrue(ledger.release(key, confirmed=True))
                self.assertFalse(ledger.release(key, confirmed=True))
            for name in ("cpu", "ram_mib", "disk_mib", "connections", "gpu", "workers"):
                with self.assertRaises(Hold):
                    ledger.reserve(uuid4(), Budget(**{name: 101}))

    def test_l20(self):
        with (
            patch(
                "memory_curator_engine.operations.resources.command",
                return_value=str(8 * 2**30),
            ),
            patch("os.cpu_count", return_value=8),
        ):
            self.assertEqual(
                [
                    capacity(Path.cwd(), p).cpu
                    for p in ("background", "balanced", "performance")
                ],
                [1, 4, 7],
            )
            self.assertEqual(capacity(Path.cwd()).ram_mib, 6144)
