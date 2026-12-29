"""Synthetic source-installation lab. Use only with an empty disposable home."""

import asyncio
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from memory_curator_engine.operations.postgres_identity import Hold
from memory_curator_engine.studio.private import run
from memory_curator_engine.studio.production import _spawn
from memory_curator_engine.studio.quality import DIMENSIONS, Evaluation


class Vault:
    def __init__(self):
        self.keys = {}

    def add(self, name, value):
        if name in self.keys:
            raise ValueError("duplicate_key")
        self.keys[name] = value

    def get(self, name):
        return self.keys[name]


def inherited(cmd, work, env, timeout, *, pass_fds):
    if cmd[0] != "/usr/bin/sandbox-exec":
        raise ValueError("missing_sandbox")
    return _spawn(cmd[5:], work, env, timeout, pass_fds=pass_fds)


async def exercise(base, source):
    products = ("albums", "capsule")
    draft = await run(base, source, "draft", products)
    print(json.dumps(draft), flush=True)
    if any(row["state"] != "draft" for row in draft.values()):
        raise RuntimeError("missing_draft")
    reviews = {
        product: {
            "reviewer": uuid4().hex,
            "revision": row["revision"],
            "evaluations": [
                asdict(Evaluation(name, "fixture-" + name, row["revision"], 100))
                for name in DIMENSIONS
            ],
        }
        for product, row in draft.items()
    }
    try:
        await run(base, source, "deliver", products, {})
    except Hold:
        pass
    else:
        raise RuntimeError("missing_review_accepted")
    result = await run(base, source, "deliver", products, reviews)
    if any(
        row["state"] != "delivered"
        or not all(Path(f).is_file() for f in row["files"].values())
        for row in result.values()
    ):
        raise RuntimeError("missing_delivery")
    if await run(base, source, "deliver", products, reviews) != result:
        raise RuntimeError("replay")
    print("Draft, review hold, private delivery, restart and replay passed.")


if __name__ == "__main__":
    os.umask(0o077)
    base = Path(sys.argv[1])
    if (
        not base.resolve().is_relative_to(Path("/private/tmp"))
        or (base / "data").exists()
    ):
        raise ValueError("fresh_disposable_installation_required")
    source = base.parent / "Synthetic"
    source.mkdir()
    rng = np.random.default_rng(137)
    for day in (1, 2):
        Image.fromarray(rng.integers(40, 220, size=(90, 160), dtype=np.uint8)).resize(
            (640, 360)
        ).convert("RGB").save(source / f"2026010{day}_090000.jpg", quality=95)
    with (
        patch(
            "memory_curator_engine.operations.postgres.Keychain", return_value=Vault()
        ),
        patch("memory_curator_engine.studio.production._spawn", inherited),
    ):
        asyncio.run(exercise(base, source))
