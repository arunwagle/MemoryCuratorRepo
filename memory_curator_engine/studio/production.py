"""Private production activities. Local paths stay inside the worker."""

import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from uuid import UUID, uuid5

from temporalio import activity
from temporalio.exceptions import ApplicationError

from .. import editorial
from ..common.media import inputs
from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold, atomic, private_dir
from ..operations.resources import Budget, Ledger, capacity
from .audio import direct, verified_mix
from .editor import Evidence, ExecutiveProducer
from .quality import Evaluation, require_quality, technical
from .storage import digest

PRODUCTS = ("albums", "reels", "documentary", "timeline", "capsule")


def snapshot(source):
    return digest(
        [(str(p.relative_to(source)), fingerprint(p)) for p in inputs(source)]
    )


def render(source, work, stage, product, timeout):
    """Dedicated process group. No shell, inherited API credentials or network."""
    if sys.platform != "darwin":
        raise Hold("unverified_platform")
    runner = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.cli import main;sys.exit(main())"
    cmd = [
        "/usr/bin/sandbox-exec",
        "-p",
        "(version 1)(allow default)(deny network*)",
        sys.executable,
        "-I",
        "-B",
        "-c",
        runner,
        str(Path(__file__).resolve().parents[2]),
        "create",
        str(source),
        "--only",
        product,
        "--stage",
        stage,
    ]
    env = {
        "HOME": str(work),
        "TMPDIR": str(work),
        "HF_HUB_OFFLINE": "1",
        "PATH": "/usr/bin:/bin",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "LC_ALL": "C",
    }
    _spawn(cmd, work, env, timeout)


def _spawn(cmd, work, env, timeout):
    with subprocess.Popen(
        cmd,
        cwd=work,
        env=env,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as child:
        try:
            import time

            deadline = time.monotonic() + timeout
            while child.poll() is None:
                if activity.in_activity():
                    activity.heartbeat()
                    if activity.is_cancelled():
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                        raise Hold("render_cancelled")
                if time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(cmd, timeout)
                time.sleep(0.25)
            if child.returncode:
                raise Hold("render_failed")
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            raise Hold("render_timeout") from None


class Studio:
    """One tenant and approved source directory per private worker binding."""

    def __init__(self, store, source, root, *, audio_model=None, specialist=None):
        self.audio_model = audio_model
        self.specialist = specialist
        if (
            source.resolve() != source
            or source == Path.home()
            or source == Path(source.anchor)
            or not source.is_dir()
        ):
            raise Hold("invalid_source")
        if root.resolve() != root or root.is_relative_to(source):
            raise Hold("overlapping_workspace")
        private_dir(root)
        self.source = source
        self.store = store
        self.root = private_dir(root / store.tenant.hex, create=True)

    @contextmanager
    def workspace(self, key, product):
        if type(key) is not UUID or product not in PRODUCTS:
            raise Hold("scope_denied")
        job = private_dir(self.root / key.hex, create=True)
        work = private_dir(job / product, create=True)
        fd = os.open(work, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield work
        finally:
            os.close(fd)

    def _verify(self, work, payload):
        if snapshot(self.source) != payload["source"]:
            raise Hold("source_changed")
        folder = work / ".hikes" / payload["workspace"]
        if folder.parent != work / ".hikes" or folder.resolve() != folder:
            raise Hold("invalid_workspace")
        if (
            payload.get("story")
            and fingerprint(work / "story.json") != payload["story"]
        ):
            raise Hold("story_changed")
        outputs = editorial.reviewed_files(folder)
        for name, decision in payload["audio"].items():
            outputs[name] = verified_mix(outputs[name], work, decision)
        if {name: fingerprint(path) for name, path in outputs.items()} != payload[
            "files"
        ]:
            raise Hold("derivative_changed")
        if digest(editorial.signature(folder)) != payload["plans"]:
            raise Hold("plan_changed")
        for path in outputs.values():
            technical(path)
        return outputs

    def prepare(self, key, product):
        with self.workspace(key, product) as work:
            row = self.store.latest(key, product)
            current = snapshot(self.source)
            if row and row["stage"] != "requested":
                self._verify(work, row["payload"])
                return row["payload"]["revision"]
            self.store.append(
                key,
                product,
                1,
                "requested",
                {"source": current, "policy": "private-v1"},
            )
            ledger = Ledger(self.root.parent, capacity(self.root))
            reservation = uuid5(self.store.tenant, key.hex + product)
            ledger.reserve(reservation, Budget(1, 1024, 512, 1, 0, 1))
            try:
                return self._build(key, product, work, current)
            finally:
                ledger.release(reservation, confirmed=True)

    def _build(self, key, product, work, current):
        render(self.source, work, "plan", product, 180)
        (folder,) = (work / ".hikes").glob("auto-*")
        analysis = folder / "knowledge.json"
        first_cut = True
        story = None
        if analysis.exists() and product in ("reels", "timeline", "documentary"):
            data = json.loads(analysis.read_bytes())
            items = [
                Evidence(k, m["day"], m["start"], m["end"], m["key"])
                for k, m in data.get("moments", {}).items()
            ]
            if items:
                producer = ExecutiveProducer()
                plan = producer.propose(items, self.specialist)
                first_cut = plan.first_cut or product != "reels"
                atomic(
                    work / "story.json",
                    json.dumps(
                        {
                            "proposal": asdict(plan),
                            "selection": [
                                asdict(x) for x in producer.compile(items, plan)
                            ],
                        }
                    ).encode(),
                )
                story = fingerprint(work / "story.json")
                if product == "reels":
                    order = {
                        moment.key: i
                        for i, moment in enumerate(producer.compile(items, plan))
                    }
                    stories = json.loads((folder / "stories.json").read_bytes())
                    for recipe in sorted(folder.glob("reels/*/edit.json")):
                        edit = json.loads(recipe.read_bytes())
                        selected = next(
                            s for s in stories["ranked"] if s["title"] == edit["title"]
                        )
                        selected["beats"].sort(key=lambda beat: order[beat[0]])
                        edit["shots"] = {
                            k: edit["shots"][k] for k, _ in selected["beats"]
                        }
                        atomic(recipe, json.dumps(edit).encode())
                    atomic(folder / "stories.json", json.dumps(stories).encode())
        render(self.source, work, "review", product, 300)
        outputs = editorial.reviewed_files(folder)
        audio = {
            name: direct(path, work, self.audio_model)
            for name, path in outputs.items()
            if path.suffix == ".mp4"
        }
        for name, decision in audio.items():
            outputs[name] = verified_mix(outputs[name], work, decision)
        payload = {
            "audio": audio,
            "workspace": folder.name,
            "source": current,
            "policy": "private-v1",
            "product": product,
            "files": {name: fingerprint(path) for name, path in outputs.items()},
            "plans": digest(editorial.signature(folder)),
            "story": story,
            "first_cut": first_cut,
        }
        self._verify(work, payload)
        payload["revision"] = digest([self.store.tenant.hex, key.hex, payload])
        self.store.append(key, product, 2, "draft", payload)
        return payload["revision"]

    def approve(self, key, product, revision, reviewer, evaluations):
        """Trusted review boundary, deliberately absent from workflow activities."""
        with self.workspace(key, product) as work:
            row = self.store.latest(key, product)
            if (
                not row
                or row["stage"] != "draft"
                or revision != row["payload"]["revision"]
                or type(reviewer) is not UUID
            ):
                raise Hold("stale_review")
            require_quality(revision, evaluations)
            self._verify(work, row["payload"])
            approval = {
                **row["payload"],
                "reviewer": reviewer.hex,
                "evaluations": [asdict(e) for e in evaluations],
            }
            revisions = private_dir(work / "approved", create=True)
            folder = work / ".hikes" / row["payload"]["workspace"]
            copies = {
                name: json.loads((folder / name).read_bytes())
                for name in editorial.signature(folder)
                if not Path(name).is_absolute() and name.endswith(".json")
            }
            data = json.dumps(copies, sort_keys=True).encode()
            path = revisions / revision
            if path.exists() and path.read_bytes() != data:
                raise Hold("revision_conflict")
            if not path.exists():
                atomic(path, data)
            approval["archive"] = fingerprint(path)
            self.store.append(key, product, 3, "approved", approval)

    def deliver(self, key, product):
        with self.workspace(key, product) as work:
            row = self.store.latest(key, product)
            if not row or row["stage"] not in ("approved", "delivered"):
                raise Hold("approval_required")
            payload = row["payload"]
            if payload["policy"] != "private-v1" or payload["product"] != product:
                raise Hold("scope_denied")
            if (
                fingerprint(work / "approved" / payload["revision"])
                != payload["archive"]
            ):
                raise Hold("revision_conflict")
            require_quality(
                payload["revision"],
                [Evaluation(**item) for item in payload["evaluations"]],
            )
            outputs = self._verify(work, payload)
            editions = private_dir(self.root / "editions", create=True)
            edition = editions / (key.hex + "-" + product)

            def verify(directory):
                private_dir(directory)
                if any(p.is_symlink() or not p.is_file() for p in directory.iterdir()):
                    raise Hold("unsafe_delivery")
                if {f.name: fingerprint(f) for f in directory.iterdir()} != payload[
                    "files"
                ]:
                    raise Hold("delivery_conflict")

            if not os.path.lexists(edition):
                if row["stage"] == "delivered":
                    raise Hold("delivery_missing")
                with tempfile.TemporaryDirectory(dir=editions) as tmp:
                    stage = private_dir(Path(tmp) / "edition", create=True)
                    for name, path in outputs.items():
                        shutil.copyfile(path, stage / name)
                        with open(stage / name, "rb") as f:
                            os.fsync(f.fileno())
                    verify(stage)
                    stage.rename(edition)
            verify(edition)
            fd = os.open(editions, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            self.store.append(key, product, 4, "delivered", payload)
            return payload["revision"]

    @activity.defn(name="mc_product_v1")
    def execute(self, request: list[str]) -> str:
        try:
            operation, product, stage = request
            handler = {"prepare": self.prepare, "deliver": self.deliver}[stage]
            scope = self.store.latest(UUID(operation), "scope-" + stage)
            if not scope or product not in scope["payload"]["products"]:
                raise Hold("scope_denied")
            return handler(UUID(operation), product)
        except Exception as error:  # noqa: BLE001 - prevent filesystem details entering history
            raise ApplicationError(
                "production_hold", non_retryable=not isinstance(error, BlockingIOError)
            ) from None
