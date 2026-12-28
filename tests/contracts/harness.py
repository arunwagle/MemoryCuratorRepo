"""Isolate in-process CLI invocations from working files and hosted providers."""

import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from memory_curator_engine import cli

from .fixtures import BASELINE, make_collection


class LocalCase(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()
        self.trip = self.project / "Collection été"
        make_collection(self.trip, BASELINE["scenarios"]["U01"])
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.project)
        env = patch.dict(
            os.environ,
            {
                "HF_HUB_OFFLINE": "1",
                "HF_HOME": str(self.project / "models"),
                "HF_HUB_CACHE": str(self.project / "hub"),
            },
        )
        env.start()
        self.addCleanup(env.stop)
        for name in ("OPENAI_API_KEY", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
            os.environ.pop(name, None)
        native = patch(
            "memory_curator_engine.vision.observations.apple", return_value={}
        )
        native.start()
        self.addCleanup(native.stop)

    def invoke(self, *args, status=0):
        output = StringIO()
        errors = StringIO()
        with (
            patch.object(sys, "argv", ["memory-curator", *map(str, args)]),
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            try:
                code = cli.main()
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, status, errors.getvalue())
        return errors.getvalue() if status else output.getvalue()

    def plan(self, scope):
        output = self.invoke("create", self.trip, "--only", scope, "--stage", "plan")
        (workspace,) = [
            Path(line.removeprefix("Workspace "))
            for line in output.splitlines()
            if line.startswith("Workspace ")
        ]
        self.assertEqual(workspace.parent, self.project / ".hikes")
        return workspace
