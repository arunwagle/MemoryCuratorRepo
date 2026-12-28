"""C01–C02. Keep the reference CLI vocabulary independent of the current parser."""

import os
import subprocess
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from unittest import TestCase

from memory_curator_engine.cli import build_parser

# Options are the minimum supported set at acebf7f. Allow additive changes.
COMMANDS = {
    "discover-stories": "trip input pattern model prepare writer reserve limit",
    "create": "plan-only stage only",
    "prompt-guide": "phase",
    "inventory": "input output set include-disabled",
    "reset": "execute",
    "run-all": "execute skip set include-disabled",
    "duplicate-detection": "include-disabled execute manifest-only",
    "quality-scoring": "include-disabled execute",
    "media-intelligence": "include-disabled",
    "story-builder": "include-disabled execute ai no-ai",
    "album-builder": "include-disabled trip photos execute",
    "video-processing": "include-disabled execute stage",
    "selected-timeline": "include-disabled execute set",
    "reel-builder": "include-disabled trip recipe execute set reel-id style variant",
    "documentary-builder": "include-disabled trip story check-film writer execute",
    "time-capsule": "include-disabled",
}


class CommandContracts(TestCase):
    def test_command_options(self):
        parser = build_parser()
        # Capture each subcommand's own help without matching argparse layout.

        for command, options in COMMANDS.items():
            with self.subTest(command=command):
                help_text = StringIO()
                with (
                    redirect_stdout(help_text),
                    self.assertRaises(SystemExit) as exit_code,
                ):
                    parser.parse_args([command, "--help"])
                self.assertEqual(exit_code.exception.code, 0)
                tokens = help_text.getvalue().replace(",", " ").split()
                for option in options.split():
                    self.assertIn("--" + option, tokens)

    def test_stage_and_scope(self):
        parser = build_parser()
        for stage in ("plan", "review", "deliver"):
            for scope in ("albums", "reels", "timeline", "documentary", "capsule"):
                args = parser.parse_args(
                    ["create", "Média files", "--stage", stage, "--only", scope]
                )
                self.assertEqual((args.stage, args.only), (stage, scope))
                self.assertEqual(args.folder, Path("Média files"))
                self.assertFalse(args.plan_only)
        self.assertTrue(parser.parse_args(["create", "--plan-only"]).plan_only)
        self.assertFalse(parser.parse_args(["run-all"]).execute)
        self.assertTrue(parser.parse_args(["run-all", "--execute"]).execute)

    def test_installed_entry_points(self):
        with TemporaryDirectory() as temp:
            console = Path(sys.executable).with_name("memory-curator")
            executable = str(console) if console.is_file() else which("memory-curator")
            self.assertIsNotNone(
                executable, "Install the package before testing the CLI"
            )
            for prefix in (
                [executable],
                [sys.executable, "-m", "memory_curator_engine"],
            ):
                for args, code, message in (
                    ([], 0, "--config"),
                    (["--help"], 0, "create"),
                    (["create", "--stage", "wrong"], 2, "--stage"),
                    (["create", "--stage", "plan", "--plan-only"], 2, "--plan-only"),
                    (["create", "missing"], 2, "missing"),
                    (["run-all", "--skip", "1"], 2, "Phase filters"),
                ):
                    with self.subTest(prefix=prefix, args=args):
                        result = subprocess.run(
                            [*prefix, *args],
                            check=False,
                            cwd=temp,
                            text=True,
                            capture_output=True,
                            env={**os.environ, "PYTHONPATH": "", "NO_COLOR": "1"},
                            timeout=30,
                        )
                        self.assertEqual(result.returncode, code, result.stderr)
                        self.assertIn(message, result.stderr if code else result.stdout)
                self.assertEqual(list(Path(temp).iterdir()), [])
