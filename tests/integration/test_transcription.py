import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from memory_curator_engine.selected_timeline.trip import capture_order
from memory_curator_engine.studio import transcription as tx


class SpeechTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ("GX010123.MP4", "IMG_1234.mp4", "From your HERO12 Black.mp4"):
            (self.root / name).touch()
        (self.root / "GX010124.mp4").symlink_to(self.root / "IMG_1234.mp4")
        self.assertEqual(len(tx.clips(self.root)), 1)
        self.decode = self.enterContext(
            patch.object(tx, "chunks", return_value=[bytes(tx.BPS)])
        )
        self.enterContext(
            patch.object(tx.time, "time", return_value=tx.CARD.valid_from + 10)
        )
        self.key = self.enterContext(patch.object(tx, "keychain", return_value="test"))
        self.transport = tx.send
        self.send = self.enterContext(
            patch.object(tx, "send", return_value='{"text":"speech"}')
        )
        self.rows = tx.manifest(tx.clips(self.root))
        self.scope = tx.quote(self.rows).scope_sha256

    def execute(self):
        tx.execute(self.root, self.root, self.rows, self.scope, 100)

    def test_budget_and_binding(self):
        for scope, cents in [("wrong", 100), (self.scope, 0), (self.scope, 101)]:
            with self.assertRaises(ValueError):
                tx.execute(self.root, self.root, self.rows, scope, cents)
        self.decode.return_value = [bytes(50)]
        with self.assertRaisesRegex(ValueError, "changed_audio"):
            self.execute()
        self.key.assert_not_called()
        self.send.assert_not_called()

    def test_grant_ceiling(self):
        import json

        self.execute()
        data = json.loads(
            next((self.root / self.scope).glob("*.reserved")).read_bytes()
        )
        self.assertEqual(data["grant"]["provider"], "openai")
        self.assertEqual(data["grant"]["ceiling_nano_usd"], 1_000_000_000)
        self.assertEqual(
            data["grant"]["operation_maximum"], data["reserved_through_nano_usd"]
        )

    def test_expiration_during_keychain(self):
        def expire():
            tx.time.time.return_value = tx.CARD.expires
            return "test"

        self.key.side_effect = expire
        with self.assertRaisesRegex(ValueError, "expired_or_overbudget"):
            self.execute()
        self.send.assert_not_called()

    def test_receipt(self):
        self.execute()
        self.execute()
        self.send.assert_called_once()
        self.key.assert_called_once()

    def test_mismatched_grant_holds_without_resending(self):
        import json

        self.execute()
        path = next((self.root / self.scope).glob("*.reserved"))
        receipt = json.loads(path.read_bytes())
        receipt["grant"]["provider"] = "other"
        path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.execute()
        self.send.assert_called_once()

    def test_crash_holds(self):
        self.send.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.execute()
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.execute()
        self.send.assert_called_once()

    def test_only_wav(self):
        with patch.object(tx.http.client, "HTTPSConnection") as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"text":"ok"}'
            self.transport(bytes(500), "test")
            body = connect.return_value.request.call_args.args[2]
            self.assertIn(b"RIFF", body)
            self.assertNotIn(b"GX010123", body)

    def test_reversed_exports(self):
        data = {
            "sources": {
                "GX010222.mp4": {"day": "Day 2"},
                "GX010221.mp4": {"day": "Day 1"},
                "GX010220.mp4": {"day": "Day 1"},
            }
        }
        self.assertEqual(list(capture_order(data)), sorted(data["sources"]))

    def test_full_mix_required(self):
        from memory_curator_engine.operations.postgres_identity import Hold
        from memory_curator_engine.studio.audio import reviewed_segments
        from memory_curator_engine.studio.quality import redactions

        review = {
            "schema": 1,
            "method": "full-listen",
            "mix": "abc",
            "spans": [{"end_ms": 900, "kind": "mask-overlap", "language": "mul"}],
        }
        with self.assertRaises(Hold):
            reviewed_segments(review, "def", 0.9)
        with self.assertRaises(Hold):
            reviewed_segments(review, "abc", 1.0)
        segments = reviewed_segments(review, "abc", 0.9)
        self.assertEqual(redactions(segments, 0.9, "private"), ((0, 0.9),))
