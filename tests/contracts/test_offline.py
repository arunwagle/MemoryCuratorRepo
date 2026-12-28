"""C09. Deny Python network access during local analysis and inject model faults."""

import socket
from unittest.mock import patch

from .compare import read
from .fixtures import make_video
from .harness import LocalCase


class OfflineContracts(LocalCase):
    def test_fallback_and_stub_evidence(self):
        sound = make_video(self.trip, audio=True)
        silent = make_video(self.trip)
        with (
            patch.object(
                socket.socket, "connect", side_effect=AssertionError("outbound socket")
            ) as connect,
            patch.object(
                socket, "getaddrinfo", side_effect=AssertionError("DNS")
            ) as dns,
            patch(
                "memory_curator_engine.discovery.vision.vision",
                side_effect=ImportError("offline"),
            ),
            patch(
                "memory_curator_engine.discovery.index.speech",
                side_effect=ImportError("offline"),
            ) as speech,
        ):
            first = self.plan("timeline")
            data = read(first / "knowledge.json")
            self.assertTrue(data["moments"])
            for path, is_silent in [(sound, False), (silent, True)]:
                row = data["sources"][path.name]
                self.assertEqual(row["silent"], is_silent)
                self.assertEqual(row["segments"], [])
            warnings = " ".join(read(first / "analysis.json")["warnings"])
            for key in ("speech-tiny unavailable", "vision-v1 unavailable"):
                self.assertIn(key, warnings)
            speech.side_effect = None
            speech.return_value = lambda *_: {
                "segments": [[0.2, 1.2, "Day two — hola"]]
            }
            second = self.plan("reels")
            updated = read(second / "knowledge.json")
            self.assertEqual(updated["sources"][sound.name]["day"], "Day 2")
            self.assertEqual(updated["sources"][silent.name]["segments"], [])
            self.assertEqual(read(first / "knowledge.json"), data)
            connect.assert_not_called()
            dns.assert_not_called()
