import json
import unittest

from memory_curator_engine.operations.telemetry import emit, report


class Contracts(unittest.TestCase):
    def test_l08(self):
        data = report("private-canary", components=["private-canary", "postgres"])
        self.assertNotIn("private-canary", json.dumps(data))
        output = []
        self.assertTrue(emit(data, output.append))
        self.assertNotIn("private-canary", json.dumps(output))

    def test_l22(self):
        def offline(_):
            raise OSError

        self.assertFalse(emit(report("capacity_busy"), offline))
        self.assertTrue(report("capacity_busy")["retryable"])
        self.assertFalse(report("blocked")["retryable"])
