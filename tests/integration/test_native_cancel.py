"""Bounded cancellation probe with local synthetic media and a private process group."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import imageio_ffmpeg

from memory_curator_engine.studio import production


class NativeRecovery(unittest.TestCase):
    def test_active_encoder_interrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            dest = root / "partial.ts"
            cmd = [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-nostdin",
                "-loglevel",
                "error",
                "-re",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=30",
                "-t",
                "20",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "ultrafast",
                "-flush_packets",
                "1",
                str(dest),
            ]
            with (
                patch.object(production.activity, "in_activity", return_value=True),
                patch.object(production.activity, "heartbeat"),
                patch.object(
                    production.activity,
                    "is_cancelled",
                    side_effect=lambda: dest.exists() and dest.stat().st_size > 0,
                ),
                self.assertRaisesRegex(production.Hold, "render_cancelled"),
            ):
                production._spawn(cmd, root, {"PATH": os.defpath}, 10)
            size = dest.stat().st_size
            time.sleep(0.35)
            self.assertGreater(size, 0)
            self.assertEqual(dest.stat().st_size, size)
            self.assertFalse((root / "approved").exists())
