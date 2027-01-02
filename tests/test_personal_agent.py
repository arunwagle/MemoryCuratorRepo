"""Synthetic checks for the Personal Agent Runtime package."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from personal_agent import adapter


class PhoneApp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        package = Path(adapter.__file__).parent
        self.app = adapter.App(
            self.root, json.loads((package / "app.json").read_text())
        )
        self.app.engine = package.parent
        (self.app.media / "Sample trip").mkdir(parents=True)
        self.app.start()

    def prepare(self, text):
        return self.app.prepare({"request": text, "collection": "Sample trip"})

    def test_products(self):
        for request, product in [
            ("Create a photo album", "albums"),
            ("Make a complete book album", "albums"),
            ("Create an album bundle", "albums"),
            ("Make a floating photo slideshow", "slideshows"),
            ("Make Instagram reels", "reels"),
            ("Create a chronological video", "timeline"),
            ("Make a documentary", "documentary"),
            ("Create a searchable archive", "capsule"),
            ("Create all products", "all"),
            ("What did my last run cost?", "usage"),
        ]:
            with self.subTest(request=request):
                self.assertEqual(self.prepare(request)["product"], product)
        reel = self.prepare("Create a portrait reel of waterfalls")
        self.assertEqual(
            (reel["topic"], reel["orientation"]), ("waterfalls", "portrait")
        )
        self.assertEqual(self.prepare("Complete album")["edition"], "complete")
        self.assertIn(
            "--rerender", self.app.args(self.prepare("Re-render a photo album"))
        )

    def test_reject(self):
        for request in (
            "email my album",
            "album; echo",
            "no album",
            "album and reel",
            "delete my album",
            "Make a photo album under $2",
            "approve",
            None,
        ):
            with self.subTest(request=request), self.assertRaises(ValueError):
                self.prepare(request)
        with self.assertRaises(ValueError):
            self.app.prepare({"collection": "../Sample trip", "request": "album"})
        (self.app.media / "Sample trip/link").symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.app.args(self.prepare("album"))

    def test_usage_and_estimate_do_not_create(self):
        with patch.object(self.app, "invoke", return_value={}) as invoke:
            self.app.run(self.prepare("Estimate a documentary"), None, None)
            invoke.assert_not_called()
            self.app.run(self.prepare("What did my last run cost?"), None, None)
            self.assertEqual(invoke.call_args.args[0][0], "usage")

    def test_quote(self):
        report = {
            "quote_id": "a" * 64,
            "decision": "approve_increase_or_abort",
            "paid_execution_enabled": False,
            "budget_cents": 1000,
            "approval_cents": 1200,
            "planning_upper": {"minimum_total_cents": 1200},
            "expected": {"minimum_total_cents": 800},
            "models": [],
            "model_basis": "reference",
            "stage_estimates_usd": {},
            "calibration": {},
        }
        with patch.object(self.app, "invoke", return_value=report) as invoke:
            quote = self.app.quote(self.prepare("album"), None)
            self.assertEqual(invoke.call_args.args[0][-1], "--quote-only")
            self.assertTrue(quote["requires_approval"])
            self.assertFalse(
                self.app.quote(self.prepare("Estimate an album"), None)[
                    "requires_approval"
                ]
            )
            report["decision"] = "cost_unknown"
            with self.assertRaises(ValueError):
                self.app.quote(self.prepare("album"), None)

    def test_receipts(self):
        source = (
            self.app.media
            / "Sample trip/MemoryCurator Output/Edition 02/Highlights.pdf"
        )
        source.parent.mkdir(parents=True)
        source.write_bytes(b"%PDF-1.7\nexample\n%%EOF")
        report = {"albums": {"state": "delivered", "files": {source.name: str(source)}}}
        with patch.object(self.app, "invoke", return_value=report) as invoke:
            result = self.app.run(self.prepare("album"), "a" * 64, None)
            self.assertEqual(
                invoke.call_args.args[0][-2:], ["--approve-quote", "a" * 64]
            )
            self.assertEqual(result["files"], [source])
            with self.assertRaises(ValueError):
                self.app.run(self.prepare("complete album"), None, None)
            report["albums"]["files"][source.name] = str(self.root / source.name)
            with self.assertRaises(ValueError):
                self.app.run(self.prepare("album"), None, None)
        self.assertEqual(self.app.validate(source.name, source), "application/pdf")
        for content in (
            b"wrong header\n%%EOF",
            b"%PDF-1.7\ntruncated",
            b"%PDF-1.7\n%%EOF\nunfinished update",
        ):
            source.write_bytes(content)
            with self.assertRaises(ValueError):
                self.app.validate(source.name, source)

    def test_portable_and_cpu(self):
        info = "processor : 0\nflags : avx avx2\n\nprocessor : 1\nflags : avx fma"
        adapter.check_cpu(info, {0})
        with self.assertRaises(RuntimeError):
            adapter.check_cpu(info, {0, 1})
        home = self.root / "portable-home"
        home.symlink_to(self.app.media)
        with self.assertRaises(RuntimeError):
            adapter.studio_home(self.root)
        home.unlink()
        home.mkdir(mode=0o700)
        module = (
            home
            / ".local/share/memory-curator/installation/runtimes/test/postgres/lib/postgresql/vector.so"
        )
        module.parent.mkdir(parents=True)
        module.write_bytes(b"fixture")
        with self.assertRaises(RuntimeError):
            adapter.studio_home(self.root)
        with patch.object(
            adapter, "PORTABLE_VECTOR", adapter.hashlib.sha256(b"fixture").hexdigest()
        ):
            self.assertEqual(adapter.studio_home(self.root), home)

    def test_pin_and_doctor(self):
        with (
            patch("os.sched_getaffinity", create=True, return_value=set(range(4))),
            patch.object(adapter, "check_cpu"),
            patch.object(adapter.subprocess, "check_output") as git,
            patch.object(self.app, "invoke") as invoke,
        ):
            git.side_effect = [b"unexpected"]
            with self.assertRaises(RuntimeError):
                self.app.install()
            git.side_effect = [self.app.meta["revision"].encode(), b""]
            invoke.side_effect = [{"state": "verified"}, {"state": "absent"}]
            with self.assertRaises(RuntimeError):
                self.app.install()
            self.assertEqual(invoke.call_args.args[0], ["doctor"])
