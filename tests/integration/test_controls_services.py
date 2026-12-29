"""Real isolated services, no media encoding, provider calls or login credentials."""

import asyncio
import threading
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from test_local_storage import SOURCE, ClusterCase

from memory_curator_engine.operations.temporal import Temporal
from memory_curator_engine.studio.policy import preferences
from memory_curator_engine.studio.production import Studio, cancellation_point
from memory_curator_engine.studio.storage import Hold, Store, install
from memory_curator_engine.workers.production import production_worker


class Services(ClusterCase):
    def test_retention_and_concurrent_reservations(self):
        from concurrent.futures import ThreadPoolExecutor

        from sqlalchemy import text

        from memory_curator_engine.studio.governance import reserve, retention

        runtime = self.application()
        install(self.pg)
        store = Store(runtime, uuid4())
        first, second, parent = uuid4(), uuid4(), uuid4()

        # The normal DB user cannot update expiration times. Simulate the
        # past with an already expired fixture row.
        def seed_expires(db):
            db.execute(
                text("""INSERT INTO mc_studio.memory
                (tenant,experience,asset,kind,provenance,snapshot,content,embedding,expires)
                VALUES (:tenant,:exp,:asset,:kind,'test','test','snow',
                    CAST('[1,0,0]' AS public.vector),now()-interval '1 second')"""),
                [
                    {
                        "tenant": store.tenant,
                        "exp": first,
                        "asset": uuid4(),
                        "kind": kind,
                    }
                    for kind in ("personal", "working", "experiential")
                ],
            )

        store._run(seed_expires)
        self.assertFalse(store.search(first, "working", "test", "snow", [1, 0, 0]))
        retention(store, second)
        self.assertEqual(
            store._run(
                lambda db: (
                    db.execute(
                        text(
                            "SELECT kind FROM mc_studio.memory WHERE experience=:exp AND provenance='test'"
                        ),
                        {"exp": first},
                    )
                    .scalars()
                    .all()
                )
            ),
            ["personal"],
        )
        preferences(
            store, first, {"scope": "collection", "replace": {"audience": "family"}}
        )
        self.assertTrue(
            store.remember(
                second, uuid4(), "experiential", "test", "one", "snow", [1, 0, 0]
            )
        )
        retention(store, first, {"memory": "forget"})
        self.assertFalse(
            store.remember(
                first, uuid4(), "experiential", "test", "one", "snow", [1, 0, 0]
            )
        )
        self.assertEqual(preferences(store, first)["effective"]["audience"], "family")
        self.assertEqual(
            len(store.search(second, "experiential", "test", "snow", [1, 0, 0])), 1
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            counts = list(
                pool.map(
                    lambda _: reserve(store, parent, {"timeline": ("b" * 64, 400)}),
                    range(4),
                )
            )
        self.assertEqual(counts, [1, 1, 1, 1])
        with self.assertRaisesRegex(Hold, "budget_exceeded"):
            reserve(
                store,
                parent,
                {"albums": ("c" * 64, 1024), "timeline": ("a" * 64, 256 * 1024)},
            )
        self.assertEqual(reserve(store, parent, {"timeline": ("b" * 64, 400)}), 1)

    def test_preferences_and_selective_retry(self):
        runtime = self.application()
        install(self.pg)
        store = Store(runtime, uuid4())
        # A dissenting collection beyond the historical 1,000-row cutoff
        # must veto automatic learning. Removing it restores consensus.
        from uuid import UUID

        examples = Store(runtime, uuid4())
        for i in range(1, 1001):
            examples.preference(UUID(int=i), "editor-example-v1", {"landscape": 1})
        veto = UUID(int=1001)
        self.assertFalse(
            preferences(examples, veto, {"feedback": {"landscape": -1}})["learned"]
        )
        self.assertEqual(
            preferences(examples, veto, {"feedback": None})["learned"],
            {"landscape": 1},
        )
        first, second = uuid4(), uuid4()
        from memory_curator_engine.studio.governance import reserve, retention, scenes
        from memory_curator_engine.studio.semantic import REVISION

        install(self.pg)
        a, b = "a" * 16 + "-0", "b" * 16 + "-0"
        features = {
            a: ("1" * 64, [1.0] + [0.0] * 511),
            b: ("2" * 64, [0.0, 1.0] + [0.0] * 510),
        }
        self.assertEqual(scenes(store, first, "timeline", REVISION, features, a), [b])
        self.assertEqual(retention(store, first)["vectors"], 2)
        self.assertEqual(retention(Store(runtime, uuid4()), first)["vectors"], 0)
        self.assertEqual(
            scenes(store, first, "timeline", REVISION, {a: features[a]}, a), []
        )
        preferences(store, first, {"feedback": {"people": 1}})
        self.assertFalse(retention(store, first, {"memory": "forget"})["enabled"])
        self.assertEqual(store.examples(), [])
        self.assertEqual(retention(store, first)["vectors"], 0)
        with self.assertRaisesRegex(Hold, "memory_disabled"):
            scenes(store, first, "timeline", REVISION, features, a)
        self.assertTrue(retention(store, first, {"memory": "resume"})["enabled"])
        parent = uuid4()

        def claim(index):
            return reserve(store, parent, {"timeline": (str(index) * 64, 1200)})

        self.assertEqual([claim(i) for i in [1, 1, 2, 3]], [1, 1, 2, 3])
        with self.assertRaisesRegex(Hold, "budget_exceeded"):
            claim(4)
        with self.assertRaisesRegex(Hold, "budget_exceeded"):
            reserve(store, parent, {"albums": ("a" * 64, 256 * 1024)})
        self.assertEqual(claim(1), 3)
        for i in range(1, 8):
            self.assertEqual(
                reserve(store, parent, {"reels": (str(i) * 64, 1200)}), 3 + i
            )
        self.assertEqual(reserve(store, parent, {"reels": ("7" * 64, 1200)}), 10)
        with self.assertRaisesRegex(Hold, "budget_exceeded"):
            reserve(store, parent, {"reels": ("8" * 64, 1200)})
        asset = uuid4()
        rows = {asset: ("one", "snow", [1, 0, 0])}
        self.assertEqual(store.sync_projection(first, "albums", rows), (0, 1))
        self.assertEqual(store.sync_projection(first, "albums", rows), (0, 0))
        self.assertEqual(
            Store(runtime, uuid4()).sync_projection(first, "albums", {}), (0, 0)
        )
        found = store.search(
            first, "experiential", "scene-presence-v1/albums", "snow", [1, 0, 0]
        )
        self.assertEqual(found[0].asset, asset)
        self.assertEqual(
            store.search(
                first,
                "experiential",
                "scene-presence-v1/albums",
                "water OR snow",
                [1, 0, 0],
            )[0].asset,
            asset,
        )
        rows[asset] = ("two", "people", [0, 1, 0])
        self.assertEqual(store.sync_projection(first, "albums", rows), (1, 1))
        self.assertEqual(store.sync_projection(first, "albums", {}), (1, 0))
        preferences(
            store,
            first,
            {"scope": "studio", "replace": {"landscape": 2, "audience": "family"}},
        )
        value = preferences(
            Store(runtime, store.tenant),
            second,
            {"scope": "collection", "replace": {"people": 1, "audience": "private"}},
        )
        self.assertEqual(value["effective"]["landscape"], 2)
        self.assertEqual(value["effective"]["audience"], "family")
        self.assertEqual(preferences(store, first)["effective"]["people"], 0)
        self.assertEqual(
            preferences(Store(runtime, uuid4()), second)["effective"]["landscape"], 0
        )
        preferences(store, first, {"scope": "studio", "replace": None})
        profile = preferences(store, second, {"scope": "collection", "replace": None})
        self.assertEqual(profile["effective"]["landscape"], 0)
        preferences(store, first, {"feedback": {"people": 2}})
        learned = preferences(store, second, {"feedback": {"people": 1}})
        self.assertEqual(learned["effective"]["people"], 1)
        self.assertFalse(preferences(Store(runtime, uuid4()), first)["learned"])
        self.assertFalse(preferences(store, first, {"feedback": None})["learned"])
        preferences(store, second, {"feedback": None})
        source = self.root / "empty"
        source.mkdir()
        studio = Studio(store, source, self.root, profile=profile)
        service = Temporal(self.pg, Path(SOURCE).parent)
        self.addCleanup(service.stop)
        calls = []
        started = threading.Event()
        stopped = threading.Event()

        def simulate(key, product):
            calls.append(product)
            if product == "capsule" and not stopped.is_set():
                started.set()
                for _ in range(300):
                    try:
                        cancellation_point()
                    except Hold:
                        stopped.set()
                        raise
                    time.sleep(0.1)
                raise AssertionError("worker missed cancellation")
            if product == "timeline" and calls.count(product) == 1:
                raise Hold("encoder_failed")
            if product == "albums":
                raise Hold("stale_review")
            return "ok"

        async def run():
            client = await service.start()
            key = uuid4()
            async with production_worker(client, studio, second) as submit:
                for _ in range(2):
                    results = await submit(
                        key, "prepare", ("reels", "timeline", "albums")
                    )
                    self.assertEqual(
                        results, {"reels": "ok", "timeline": "ok", "albums": "held"}
                    )
                self.assertEqual(
                    store.latest(key, "grant-prepare-reels")["stage"], "authorized"
                )

                interrupted = uuid4()
                task = asyncio.create_task(submit(interrupted, "prepare", ("capsule",)))
                self.assertTrue(await asyncio.to_thread(started.wait, 10))
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertTrue(await asyncio.to_thread(stopped.wait, 25))
                for _ in range(2):
                    self.assertEqual(
                        await submit(interrupted, "prepare", ("capsule",)),
                        {"capsule": "ok"},
                    )
                self.assertEqual(calls.count("capsule"), 2)

        with patch.object(studio, "prepare", side_effect=simulate):
            asyncio.run(run())
        self.assertEqual(calls.count("reels"), 1)
        self.assertEqual(calls.count("timeline"), 2)
        self.assertEqual(calls.count("albums"), 1)
