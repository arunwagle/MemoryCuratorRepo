from unittest.mock import patch
from uuid import uuid4

from test_local_storage import ClusterCase


class Studio(ClusterCase):
    def test_persistence(self):
        from memory_curator_engine.studio.storage import Hold, Store, install

        runtime = self.application()
        install(self.pg)
        install(self.pg)
        store = Store(runtime, uuid4())
        foreign = Store(runtime, uuid4())

        from memory_curator_engine.studio.exclusions import decisions

        sha = "a" * 64
        reject = {"sha256": sha, "start_ms": 100, "end_ms": 500, "reason": "lens"}
        with patch(
            "memory_curator_engine.studio.exclusions.duration_ms", return_value=1000
        ):
            result = decisions(store, {sha: None}, {"reject": [reject]})
        self.assertTrue(result)
        self.assertFalse(decisions(foreign, {sha: None}))
        self.assertEqual(result, decisions(Store(runtime, store.tenant), {sha: None}))
        self.assertEqual({}, decisions(store, {sha: None}, {"restore": list(result)}))
        key = uuid4()
        sibling = uuid4()
        store.append(sibling, "timeline", 1, "requested", {"parent": "a", "plan": "b"})
        store.append(sibling, "timeline", 2, "draft", {"revision": "v1"})
        self.assertIsNone(store.previous_draft(key, "timeline", "a", "b"))
        store.append(sibling, "checks-timeline", 1, "assessed", {"revision": "v1"})
        self.assertEqual(
            store.previous_draft(key, "timeline", "a", "b")["production"], sibling
        )
        self.assertIsNone(store.previous_draft(key, "timeline", "a", "changed"))
        self.assertIsNone(foreign.previous_draft(key, "timeline", "a", "b"))
        asset = uuid4()
        store.append(key, "albums", 1, "draft", {"a": 1})
        self.assertIsNone(foreign.latest(key, "albums"))
        with self.assertRaises(Hold):
            store.append(key, "albums", 1, "draft", {"a": 2})
        with self.assertRaises(Hold):
            store.append(key, "albums", 3, "draft", {})
        self.assertEqual(store.latest(key, "albums")["stage"], "draft")
        store.remember(key, asset, "experiential", "local-1", "v1", "snow", [1, 2, 3])
        self.assertFalse(
            foreign.search(key, "experiential", "local-1", "snow", [1, 2, 3])
        )
        self.assertEqual(
            store.search(key, "experiential", "local-1", "snow", [1, 2, 3])[0].asset,
            asset,
        )
        self.assertEqual(foreign.forget(key, asset), 0)
        self.assertEqual(store.forget(key, asset), 1)
        from memory_curator_engine.studio.migration import inspect_legacy, stage

        legacy = self.root / "legacy"
        legacy.mkdir()
        feedback = legacy / "feedback.json"
        feedback.write_text('{"edit":"retain"}')
        expected = inspect_legacy(legacy)
        # The shadow root must be distinct from the original workspace.
        shadow = self.root / "shadow"
        shadow.mkdir(mode=0o700)
        imported = stage(store, key, legacy, shadow, expected)
        self.assertEqual(imported, stage(store, key, legacy, shadow, expected))
        self.assertEqual(store.latest(imported, "legacy")["stage"], "quarantined")
        feedback.write_text("{}")
        with self.assertRaises(Hold):
            stage(store, key, legacy, shadow, expected)

    def test_production(self):
        import asyncio
        import subprocess
        from pathlib import Path

        import imageio_ffmpeg
        import numpy as np
        from PIL import Image
        from test_local_storage import SOURCE

        from memory_curator_engine.operations.temporal import Temporal
        from memory_curator_engine.studio.production import PRODUCTS, Studio
        from memory_curator_engine.studio.quality import DIMENSIONS, Evaluation
        from memory_curator_engine.studio.storage import Hold, Store, install
        from memory_curator_engine.workers.production import production_worker

        source = self.root / "Weekend"
        source.mkdir()
        rng = np.random.default_rng(137)
        for day in (1, 2):
            image = source / f"2026010{day}_090000.jpg"
            Image.fromarray(
                rng.integers(40, 220, size=(90, 160), dtype=np.uint8)
            ).resize((640, 360)).convert("RGB").save(image, quality=95)
            subprocess.run(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-v",
                    "error",
                    "-loop",
                    "1",
                    "-i",
                    image,
                    "-t",
                    "3",
                    "-r",
                    "30",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:v",
                    "libx264",
                    source / f"2026010{day}_100000.mp4",
                ],
                check=True,
            )
        runtime = self.application()
        install(self.pg)
        studio = Studio(Store(runtime, uuid4()), source, self.root)
        service = Temporal(self.pg, Path(SOURCE).parent)
        self.addCleanup(service.stop)
        job = uuid4()

        async def production():
            client = await service.start()
            async with production_worker(client, studio, uuid4()) as submit:
                from memory_curator_engine.studio.contracts import (
                    NARRATIVE,
                    load,
                    write,
                )

                planned = await submit(job, "plan", PRODUCTS)

                def assert_ready(results, stage):
                    failures = {}
                    for product, result in results.items():
                        if result == "held":
                            record = studio.store.latest(job, f"hold-{stage}-{product}")
                            failures[product] = (
                                record["payload"]["reason"]
                                if record
                                else "unclassified"
                            )
                    self.assertFalse(failures, failures)

                assert_ready(planned, "plan")
                for product in NARRATIVE:
                    with studio.workspace(job, product) as work:
                        (folder,) = (work / ".hikes").glob("auto-*")
                        path = folder / "story-proposal.json"
                        proposal = load(path)
                        chosen = proposal["alternatives"][proposal["selected"]]
                        proposal.update(
                            mode="reviewed",
                            editor="synthetic-test",
                            observations={
                                k: "Generated monochrome texture"
                                for k in chosen["beats"]
                            },
                        )
                        write(path, proposal)
                # The disposable lab starts without any user soundtrack catalog.
                # Only these known synthetic tones get fixture listening evidence.
                import math

                from test_social_album import synthetic_library

                from memory_curator_engine.studio.slideshows import plan as score_plan

                with studio.workspace(job, "slideshows") as work:
                    (folder,) = (work / ".hikes").glob("auto-*")
                    request = load(folder / "slideshow-request.json")
                    self.assertEqual(request["status"], "slideshow_music_required")
                    isolated = work / "fixture-scores"
                    isolated.mkdir()
                    synthetic_library(isolated)
                    score_plan(folder, isolated)
                    mixes = load(folder / "slideshow-auditions/listening.json")
                    write(
                        folder / "audio-review.json",
                        {
                            name: {
                                "schema": 1,
                                "method": "full-listen",
                                "mix": mix["mix"],
                                "spans": [
                                    {
                                        "end_ms": math.ceil(mix["seconds"] * 1000),
                                        "kind": "ambience",
                                        "language": "zxx",
                                    }
                                ],
                            }
                            for name, mix in mixes.items()
                        },
                    )
                results = await submit(job, "prepare", PRODUCTS)
                assert_ready(results, "prepare")
                for product, revision in results.items():
                    with self.assertRaises(Hold):
                        studio.deliver(job, product)
                    with self.assertRaises(Hold):
                        studio.approve(job, product, revision, uuid4(), [])
                    # Cleared synthetic test fixture only. No real-world quality claim.
                    evaluations = [
                        Evaluation(name, "fixture-" + name, revision, 100)
                        for name in DIMENSIONS
                    ]
                    studio.approve(job, product, revision, uuid4(), evaluations)
                # Simulate process loss after atomic rename, before the SQL receipt.
                original = studio.store.append

                def interrupt(*args):
                    if args[3] == "delivered":
                        raise OSError("interrupted receipt")
                    return original(*args)

                with (
                    patch.object(studio.store, "append", interrupt),
                    self.assertRaises(OSError),
                ):
                    studio.deliver(job, "albums")
                self.assertEqual(await submit(job, "deliver", PRODUCTS), results)
                self.assertEqual(await submit(job, "deliver", PRODUCTS), results)
                self.assertEqual(
                    len(list((studio.root / "editions").iterdir())), len(PRODUCTS)
                )

        import sys

        if sys.platform == "linux":
            asyncio.run(asyncio.wait_for(production(), 420))
            return

        # This lab runs entirely inside a loopback-only seatbelt profile.
        # macOS rejects nested sandbox-exec, so inherit the controller sandbox.

        from memory_curator_engine.studio.production import _spawn

        def inherited(cmd, work, env, timeout, *, pass_fds):
            self.assertEqual(
                cmd[:4], ["/usr/bin/sandbox-exec", "-D", "WORK=" + str(work), "-p"]
            )
            self.assertIn("(deny network*)", cmd[4])
            self.assertIn("(deny file-write*)", cmd[4])
            import os

            (lease,) = pass_fds
            self.assertTrue(os.path.samestat(os.fstat(lease), os.stat(env["TMPDIR"])))
            return _spawn(cmd[5:], work, env, timeout, pass_fds=pass_fds)

        with patch("memory_curator_engine.studio.production._spawn", inherited):
            asyncio.run(asyncio.wait_for(production(), 420))
