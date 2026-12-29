"""Private production activities. Local paths stay inside the worker."""

import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from uuid import UUID, uuid5

from temporalio import activity
from temporalio.exceptions import ApplicationError

from .. import editorial
from ..common.media import inputs
from ..discovery.index import fingerprint
from ..operations.isolation import isolated
from ..operations.postgres_identity import Hold, atomic, private_dir
from ..operations.resources import Budget, Ledger, capacity
from ..operations.scratch import temporary
from . import analysis_cache, contracts, guard
from .audio import direct, preflight_reviews, verified_mix
from .editor import Evidence, ExecutiveProducer
from .memory import index_catalog, projections, recommendations
from .policy import DEFAULT, VERSION, Limits, authorize, check_audience
from .quality import Evaluation, require_quality, technical
from .storage import digest

PHOTO_PRODUCTS = ("albums", "slideshows")
PRODUCTS = ("albums", "reels", "documentary", "timeline", "capsule", "slideshows")


def snapshot(source):
    return digest(
        [(str(p.relative_to(source)), fingerprint(p)) for p in inputs(source)]
    )


class SourceVerifier:
    """One content snapshot per CLI run. Invalidate on any collection change."""

    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()
        self.stamps = None
        self.revision = None

    def inventory(self):
        rows = []
        for path in inputs(self.root):
            st = path.stat(follow_symlinks=False)
            if path.resolve() != path or not path.is_file():
                raise Hold("unsafe_reference")
            rows.append(
                (path, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
            )
        return rows

    def check(self):
        with self.lock:
            before = self.inventory()
            if self.stamps != before:
                revision = snapshot(self.root)
                if self.inventory() != before:
                    raise Hold("source_changed")
                self.revision = revision
                self.stamps = before
            return self.revision


RENDER_CODES = {
    40: "video_format_mismatch",
    41: "dark_or_missing_frame",
    42: "audio_duration_or_level",
    43: "incomplete_audio_source",
    44: "encoder_failed",
    45: "visual_review_required",
    46: "source_changed",
    47: "invalid_media_plan",
}


def render(source, work, stage, product, timeout, *, scenario=False):
    """Dedicated process group. No shell, inherited API credentials or network."""
    if sys.platform not in ("darwin", "linux"):
        raise Hold("unverified_platform")
    if (
        product not in PRODUCTS
        or stage not in ("plan", "review")
        or source.resolve() != source
        or work.resolve() != work
        or source.is_relative_to(work)
        or work.is_relative_to(source)
    ):
        raise Hold("scope_denied")
    # Only these two renderer actions are exposed. The worker cannot request delivery.
    runner = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv.pop(1))
from memory_curator_engine.automatic import create
source,product,stage,scenario=sys.argv[1:]
import subprocess
try:
    sys.exit(create(Path(source),Path.cwd(),False,only=product,stage=stage,reuse_analysis=True,scenario=scenario=="1"))
except subprocess.CalledProcessError:
    sys.exit(44)
except ValueError as error:
    reasons = {"Unexpected output format":40,"Unexpected picture format":40,
        "Check dark":41,"Check audio":42,"Audio too short":43,"Inspect high-priority":45,
        "Changed footage":46}
    sys.exit(next((value for prefix,value in reasons.items() if str(error).startswith(prefix)),47))
"""
    cmd = isolated(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            runner,
            str(Path(__file__).resolve().parents[2]),
            str(source),
            product,
            stage,
            "1" if scenario else "0",
        ],
        [Path(__file__).resolve().parents[1], source],
        work,
    )
    env = {
        "HOME": str(work),
        "TMPDIR": str(work),
        "HF_HUB_OFFLINE": "1",
        "PATH": "/usr/bin:/bin",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "LC_ALL": "C",
    }
    with temporary(work) as (scratch, lease):
        env["TMPDIR"] = str(scratch)
        _spawn(cmd, work, env, timeout, pass_fds=(lease,))
    guard.checkpoint(storage=True)


def cancellation_point():
    guard.checkpoint()
    if activity.in_activity() and activity.is_cancelled():
        raise Hold("render_cancelled")


@contextmanager
def activity_liveness():
    """Keep cancellation responsive during long non-rendering workflow steps."""
    from contextvars import copy_context

    if not activity.in_activity():
        yield
        return
    stop = threading.Event()
    context = copy_context()

    def pulse():
        while not stop.wait(5):
            activity.heartbeat()

    activity.heartbeat()
    cancellation_point()
    monitor = threading.Thread(target=context.run, args=(pulse,), daemon=True)
    monitor.start()
    try:
        yield
    finally:
        stop.set()
        monitor.join()


def _spawn(cmd, work, env, timeout, *, pass_fds=()):
    with subprocess.Popen(
        cmd,
        cwd=work,
        env=env,
        start_new_session=True,
        pass_fds=pass_fds,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as child:
        try:
            import time

            deadline = time.monotonic() + timeout
            next_scan = 0
            while child.poll() is None:
                now = time.monotonic()
                guard.checkpoint(storage=now >= next_scan, temporary=env.get("TMPDIR"))
                if now >= next_scan:
                    next_scan = now + 5
                if activity.in_activity():
                    activity.heartbeat()
                    if activity.is_cancelled():
                        raise Hold("render_cancelled")
                if time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(cmd, timeout)
                time.sleep(0.25)
            guard.checkpoint(storage=True, temporary=env.get("TMPDIR"))
            if child.returncode:
                raise Hold(RENDER_CODES.get(child.returncode, "render_failed"))
        except subprocess.TimeoutExpired:
            raise Hold("render_timeout") from None
        finally:
            # The runner may exit while a native encoder still owns files.
            # Reap the full private session before releasing the reservation.
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()


def scope_reel(folder, number):
    """Narrow a newly planned job without editing another production."""
    recipes = sorted(folder.glob("reels/*/edit.json"))
    selected = folder / "reels" / f"{number:02}" / "edit.json"
    if selected not in recipes or any(p.resolve() != p for p in recipes):
        raise Hold("invalid_reel_scope")
    title = contracts.load(selected)["title"]
    (story,) = [
        s
        for s in contracts.load(folder / "stories.json")["ranked"]
        if s["title"] == title
    ]
    scope = {"number": number, "day": story["day"]}
    for path in recipes:
        if path != selected:
            path.rename(path.with_name("unselected.json"))
    contracts.write(folder / "reel-scope.json", scope)
    return scope


class Studio:
    """One tenant and approved source directory per private worker binding."""

    def __init__(
        self,
        store,
        source,
        root,
        *,
        audio_model=None,
        specialist=None,
        speech=None,
        exclusions=None,
        reel=None,
        intent=None,
        profile=None,
    ):
        self.intent = intent
        self.reel = reel
        self.profile = profile or {"version": VERSION, "effective": dict(DEFAULT)}
        self.exclusions = exclusions or {}
        self.speech = speech
        self.audio_model = audio_model
        self._decoded = set()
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
        self.verifier = SourceVerifier(source)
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

    def _check_exclusions(self, folder, product):
        from .exclusions import Exclusions

        request = folder / "request.json"
        if (contracts.load(request) if request.exists() else None) != self.intent:
            raise Hold("request_changed")
        if self.intent and product != self.intent["product"]:
            raise Hold("scope_denied")
        if self.intent and product == "albums":
            book = contracts.load(folder / "albums/book.json")
            if book.get("social") or "motion" in book:
                raise Hold("album_only_requested")
        if product == "reels":
            scope_file = folder / "reel-scope.json"
            if self.reel:
                if contracts.load(scope_file)["number"] != self.reel or list(
                    folder.glob("reels/*/edit.json")
                ) != [folder / "reels" / f"{self.reel:02}" / "edit.json"]:
                    raise Hold("invalid_reel_scope")
            elif scope_file.exists():
                raise Hold("invalid_reel_scope")

        if product in PHOTO_PRODUCTS:
            return
        file = folder / "footage-exclusions.json"
        if (contracts.load(file) if file.exists() else {}) != self.exclusions:
            raise Hold("stale_exclusions")
        if self.exclusions:
            Exclusions(self.exclusions).check(folder, product)

    def _verify(self, work, payload):
        if payload.get("controls") != digest(self.profile):
            raise Hold("scope_denied")
        if self.verifier.check() != payload["source"]:
            raise Hold("source_changed")
        folder = work / ".hikes" / payload["workspace"]
        if folder.parent != work / ".hikes" or folder.resolve() != folder:
            raise Hold("invalid_workspace")
        if (
            payload.get("story")
            and fingerprint(work / "story.json") != payload["story"]
        ):
            raise Hold("story_changed")
        if payload.get("contracts") != contracts.bindings(folder) or payload.get(
            "governance"
        ) != digest(contracts.POLICY):
            raise Hold("contract_changed")
        self._check_exclusions(folder, payload["product"])
        outputs = editorial.reviewed_files(folder)
        for name, decision in payload["audio"].items():
            outputs[name] = verified_mix(outputs[name], work, decision)
        if {name: fingerprint(path) for name, path in outputs.items()} != payload[
            "files"
        ]:
            raise Hold("derivative_changed")
        if digest(editorial.signature(folder)) != payload["plans"]:
            raise Hold("plan_changed")
        # Rehash every artifact at each gate. Reuse only complete successful
        # decodes of identical bytes within this worker lifetime.
        orientations = {}
        if payload["product"] == "reels":
            framing = contracts.load(folder / "render-plan.json").get("reel_framing")
            if framing is None:
                # Older approved snapshots predate per-output framing reports.
                from .framing import output_name

                for recipe in folder.glob("reels/*/edit.json"):
                    edit = contracts.load(recipe)
                    orientations[output_name(recipe, edit["title"])] = edit.get(
                        "landscape", False
                    )
            else:
                for name, result in framing.items():
                    if result.get("orientation") not in ("portrait", "landscape"):
                        raise Hold("frame_coverage")
                    orientations[name] = result["orientation"] == "landscape"
            if set(orientations) != set(outputs) or any(
                type(x) is not bool for x in orientations.values()
            ):
                raise Hold("frame_coverage")
        for name, path in outputs.items():
            reel_landscape = orientations.get(name)
            slideshow = payload["product"] in PHOTO_PRODUCTS and path.suffix == ".mp4"
            scored = slideshow and name != "Floating photos.mp4"
            if path.suffix == ".jpg" and payload["product"] != "albums":
                raise Hold("unsupported_derivative")
            target = (
                path.suffix,
                slideshow,
                scored,
                reel_landscape,
                payload["files"][name],
            )
            if target not in self._decoded:
                if slideshow:
                    technical(path, slideshow=True, scored=scored)
                elif reel_landscape is not None:
                    technical(path, reel_landscape=reel_landscape)
                else:
                    technical(path)
                self._decoded.add(target)
        if (
            payload["product"] in ("timeline", "reels")
            and "source-speech.json" in payload["contracts"]
        ):
            from .dialogue import audit

            token = (
                "dialogue-v1",
                digest([payload["plans"], payload["files"], payload["contracts"]]),
            )
            if token not in self._decoded:
                report = audit(
                    folder, payload["product"], self.source, outputs, payload["audio"]
                )
                if report["verified_intervals"] and report["minimum_similarity"] < 0.20:
                    raise Hold("dialogue_mismatch")
                self._decoded.add(token)
        return outputs

    def plan(self, key, product):
        return self.prepare(key, product, plan_only=True)

    def prepare(self, key, product, *, plan_only=False):
        with self.workspace(key, product) as work:
            row = self.store.latest(key, product)
            current = self.verifier.check()
            if row and row["stage"] != "requested":
                self._verify(work, row["payload"])
                return row["payload"]["revision"]
            if row and row["payload"]["source"] != current:
                raise Hold("source_changed")
            ledger = Ledger(self.root.parent, capacity(self.root))
            reservation = uuid5(self.store.tenant, key.hex + product)
            reservation_size = Budget(1, 1024, 512, 1, 0, 1)
            if not plan_only and product in PHOTO_PRODUCTS:
                reservation_size = Budget(1, 2048, 2048, 1, 0, 1)
            if not plan_only and product in contracts.NARRATIVE:
                from .direction import PROFILES

                # Encoded segments, assembled movie, decoded audio and delivery copy.
                profile = PROFILES[product]
                seconds = profile.maximum
                if product == "reels":
                    seconds *= max(
                        1, len(list(work.glob(".hikes/auto-*/reels/*/edit.json")))
                    )
                reservation_size = Budget(1, 2048, 512 + seconds * 12, 1, 0, 1)
            self.store.append(
                key,
                ("budget-plan-" if plan_only else "budget-prepare-") + product,
                1,
                "reserved_limits",
                {
                    "resources": asdict(reservation_size),
                    "controls": digest(self.profile),
                },
            )
            ledger.reserve(reservation, reservation_size)
            try:
                with guard.scratch(work, reservation_size.disk_mib):
                    if not row:
                        folder = self._plan(work, product, current)
                        cancellation_point()
                        guard.checkpoint(storage=True)
                        data = contracts.plan(
                            folder,
                            product,
                            current,
                            preferences=self.profile["effective"],
                        )
                        scope = self.store.latest(
                            key, "scope-plan" if plan_only else "scope-prepare"
                        )
                        if scope and self.profile.get("memory_enabled", True):
                            if (folder / "intelligence.json").exists():
                                cues = projections(
                                    self.store.tenant,
                                    data,
                                    contracts.load(folder / "intelligence.json")[
                                        "sources"
                                    ],
                                    (self.speech or {}).get("assets", {})
                                    if product not in PHOTO_PRODUCTS
                                    else {},
                                )
                                experience = UUID(scope["payload"]["experience"])
                                self.store.sync_projection(experience, product, cues)
                                suggestions = recommendations(
                                    self.store,
                                    experience,
                                    product,
                                    data,
                                    cues,
                                    self.profile["effective"],
                                )
                                if suggestions:
                                    contracts.write(
                                        folder / "preference-candidates.json",
                                        suggestions,
                                    )
                            index_catalog(
                                self.store,
                                UUID(scope["payload"]["experience"]),
                                key,
                                product,
                                data,
                            )
                        self.store.append(
                            key,
                            product,
                            1,
                            "requested",
                            {
                                "source": current,
                                "policy": "private-v1",
                                "workspace": folder.name,
                                "catalog": data["revision"],
                                "directed": (folder / "direction.json").exists(),
                                "direction_hash": fingerprint(folder / "direction.json")
                                if (folder / "direction.json").exists()
                                else None,
                                "reel_scope": contracts.load(folder / "reel-scope.json")
                                if self.reel
                                else None,
                            },
                        )
                        row = self.store.latest(key, product)
                    info = row["payload"]
                    if plan_only:
                        return info["catalog"]
                    folder = work / ".hikes" / info["workspace"]
                    if folder.resolve() != folder or folder.parent != work / ".hikes":
                        raise Hold("unsafe_workspace")
                    if self.reel and contracts.load(
                        folder / "reel-scope.json"
                    ) != info.get("reel_scope"):
                        raise Hold("invalid_reel_scope")
                    if info.get("directed"):
                        if not (folder / "direction.json").is_file():
                            raise Hold("missing_direction")
                        if fingerprint(folder / "direction.json") != info.get(
                            "direction_hash"
                        ):
                            raise Hold("stale_direction")
                        from .direction import library

                        tracks = contracts.load(folder / "direction.json")["tracks"]
                        if tracks != [
                            fingerprint(track) for track in library(self.root)
                        ]:
                            raise Hold("music_changed")
                    if info.get("parent") and info.get("plan"):
                        previous = self.store.previous_draft(
                            key, product, info["parent"], info["plan"]
                        )
                        if previous:
                            return self._recover_draft(
                                key, product, work, current, previous
                            )
                    return self._build(
                        key, product, work, current, folder, info["catalog"]
                    )
            finally:
                ledger.release(reservation, confirmed=True)

    def _recover_draft(self, key, product, work, current, previous):
        """Reuse a checked sibling render. Approval and delivery must run again."""
        from .coordinator import inventory

        old = previous["production"]
        original = previous["payload"]
        if (
            original["product"] != product
            or original["source"] != current
            or original["first_cut"]
        ):
            raise Hold("stale_recovery")
        with self.workspace(old, product) as previous_work:
            before = inventory(previous_work)
            self._verify(previous_work, original)
            with temporary(work) as (scratch, _):
                copy = Path(scratch) / "copy"
                shutil.copytree(
                    previous_work,
                    copy,
                    symlinks=True,
                    ignore=shutil.ignore_patterns(
                        "approved", "memorycurator-swift-cache", ".DS_Store"
                    ),
                )
                if inventory(previous_work) != before:
                    raise Hold("stale_recovery")
                inventory(copy)
                for child in copy.iterdir():
                    if child.name.startswith(".") and child.name != ".hikes":
                        raise Hold("unsafe_draft")
                    dest = work / child.name
                    if dest.exists():
                        dest.rename(Path(scratch) / child.name)
                    child.rename(dest)
        payload = {k: v for k, v in original.items() if k != "revision"}
        payload["recovered_from"] = original["revision"]
        cancellation_point()
        self._verify(work, payload)
        payload["revision"] = digest([self.store.tenant.hex, key.hex, payload])
        guard.checkpoint(storage=True)
        self.store.append(key, product, 2, "draft", payload)
        return payload["revision"]

    def _timeout(self, base):
        # Bound large collection renders inside the activity deadline.
        return min(1800, base + 5 * sum(1 for _ in inputs(self.source)))

    def _plan(self, work, product, current):
        if product not in PHOTO_PRODUCTS:
            analysis_cache.restore(self.root, self.source, current, work)
        if self.speech and product not in PHOTO_PRODUCTS:
            contracts.write(work / "source-speech.json", self.speech)
        if self.exclusions and product not in PHOTO_PRODUCTS:
            contracts.write(work / "footage-exclusions.json", self.exclusions)
        render(
            self.source,
            work,
            "plan",
            product,
            self._timeout(180),
            scenario=bool(self.intent and product == "reels"),
        )
        (folder,) = (work / ".hikes").glob("auto-*")
        if product not in PHOTO_PRODUCTS and not self.speech and not self.exclusions:
            analysis_cache.seal(folder, self.root, self.source, current)
        if self.intent:
            contracts.write(folder / "request.json", self.intent)
            if product == "reels":
                from .scenario import initialize

                initialize(folder)
            return folder
        analysis = folder / "knowledge.json"
        if analysis.exists() and product in ("reels", "timeline", "documentary"):
            data = json.loads(analysis.read_bytes())
            items = [
                Evidence(k, m["day"], m["start"], m["end"], m["key"])
                for k, m in data.get("moments", {}).items()
            ]
            if items:
                producer = ExecutiveProducer()
                plan = producer.propose(items, self.specialist)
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
                # Keep sparse collections on their original, explicitly labelled
                # first cut. A detailed cut needs enough footage for every day.
                from .direction import library

                producer.direct(
                    folder,
                    product,
                    data,
                    library(self.root),
                    preferences=self.profile["effective"],
                )
        if product == "slideshows":
            from .slideshows import plan

            plan(folder, self.root)
        if self.reel:
            scope_reel(folder, self.reel)
        return folder

    def _build(self, key, product, work, current, folder, expected):
        speech = folder / "source-speech.json"
        if (
            product not in PHOTO_PRODUCTS
            and (self.speech is not None or speech.exists())
            and (self.speech is None or contracts.load(speech) != self.speech)
        ):
            raise Hold("stale_speech_review")
        check_audience(self.profile["effective"], product)
        self._check_exclusions(folder, product)
        first_cut = contracts.compile_plan(
            folder, product, current, expected, preferences=self.profile["effective"]
        )
        inputs_by_name = contracts.load(folder / "render-plan.json")["inputs"]
        reviews = (
            contracts.load(folder / "audio-review.json")
            if "audio-review.json" in inputs_by_name
            else {}
        )
        preflight_reviews(folder, product, reviews)
        if product in ("timeline", "reels") and reviews:
            from .listening import dialogue_checks

            dialogue_checks(folder, product, reviews)
        story = (
            fingerprint(work / "story.json") if (work / "story.json").exists() else None
        )
        timeout = self._timeout(300)
        if (folder / "direction.json").is_file():
            timeout = min(
                Limits().seconds,
                max(timeout, 600 + 10 * len(contracts.order(folder, product))),
            )
        cancellation_point()
        from .visual_review import RECORD, restore

        if (folder / RECORD).exists():
            restore(self, key, product, folder)
        else:
            render(
                self.source,
                work,
                "review",
                product,
                timeout,
                scenario=bool(self.intent and product == "reels"),
            )
        cancellation_point()
        for name, expected_hash in inputs_by_name.items():
            if fingerprint(folder / name) != expected_hash:
                raise Hold("render_input_changed")
        self._check_exclusions(folder, product)
        try:
            outputs = editorial.reviewed_files(folder)
        except ValueError as exc:
            if str(exc).startswith("Inspect high-priority"):
                raise Hold("visual_review_required") from None
            raise
        if set(reviews) - set(outputs):
            raise Hold("invalid_audio_review")
        audio = {
            name: direct(
                path,
                work,
                self.audio_model,
                review=reviews.get(name),
                audience=self.profile["effective"]["audience"],
            )
            for name, path in outputs.items()
            if path.suffix == ".mp4"
        }
        for name, decision in audio.items():
            outputs[name] = verified_mix(outputs[name], work, decision)
        payload = {
            "contracts": contracts.bindings(folder),
            "governance": digest(contracts.POLICY),
            "controls": digest(self.profile),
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
        cancellation_point()
        guard.checkpoint(storage=True)
        self.store.append(key, product, 2, "draft", payload)
        return payload["revision"]

    def _measurements(self, key, product, revision):
        checks = self.store.latest(key, "checks-" + product)
        if not checks:
            return None
        record = checks["payload"]
        if (
            checks["stage"] != "assessed"
            or record["revision"] != revision
            or record["policy"] != digest(contracts.POLICY)
        ):
            raise Hold("stale_assessment")
        return record["metrics"]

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
            if row["payload"]["first_cut"]:
                raise Hold("first_cut_requires_editor")
            measurements = self._measurements(key, product, revision)
            require_quality(revision, evaluations, measurements=measurements)
            self._verify(work, row["payload"])
            approval = {
                **row["payload"],
                "reviewer": reviewer.hex,
                "measurements": measurements,
                "evaluations": [asdict(e) for e in evaluations],
            }
            revisions = private_dir(work / "approved", create=True)
            folder = work / ".hikes" / row["payload"]["workspace"]
            copies = {
                name: json.loads((folder / name).read_bytes())
                for name in [*editorial.signature(folder), *row["payload"]["contracts"]]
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
            check_audience(self.profile["effective"], product)
            if payload["first_cut"]:
                raise Hold("first_cut_requires_editor")
            if payload["policy"] != "private-v1" or payload["product"] != product:
                raise Hold("scope_denied")
            if (
                fingerprint(work / "approved" / payload["revision"])
                != payload["archive"]
            ):
                raise Hold("revision_conflict")
            metrics = payload.get("measurements")
            if metrics is not None and metrics != self._measurements(
                key, product, payload["revision"]
            ):
                raise Hold("assessment_changed")
            require_quality(
                payload["revision"],
                [Evaluation(**item) for item in payload["evaluations"]],
                measurements=metrics,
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
                        cancellation_point()
                        shutil.copyfile(path, stage / name)
                        with open(stage / name, "rb") as f:
                            os.fsync(f.fileno())
                    verify(stage)
                    cancellation_point()
                    stage.rename(edition)
            verify(edition)
            fd = os.open(editions, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            self.store.append(key, product, 4, "delivered", payload)
            return payload["revision"]

    def _trace(self, operation, stage, product, outcome, start):
        import time

        if not activity.in_activity():
            return
        info = activity.info()
        # Correlate retries without logging filenames, user content or exception messages.
        trace = digest([self.store.tenant.hex, operation, stage])[:32]
        span = digest([trace, product, info.workflow_run_id, info.attempt])[:16]
        activity.logger.info(
            "studio.activity",
            extra={
                "trace_id": trace,
                "span_id": span,
                "mc_stage": stage,
                "mc_product": product,
                "mc_status": outcome,
                "mc_attempt": info.attempt,
                "duration_ms": round((time.monotonic() - start) * 1000),
            },
        )

    @activity.defn(name="mc_product_v1", no_thread_cancel_exception=True)
    def execute(self, request: list[str]) -> str:
        try:
            operation, product, stage = request
            handler = {
                "plan": self.plan,
                "prepare": self.prepare,
                "deliver": self.deliver,
            }[stage]
            scope = self.store.latest(UUID(operation), "scope-" + stage)
            grant = authorize(
                self.store, UUID(operation), stage, product, scope, self.profile
            )
            try:
                check_audience(self.profile["effective"], product)
                import time

                start = time.monotonic()
                try:
                    with (
                        activity_liveness(),
                        guard.deadline(grant["limits"]["seconds"]),
                    ):
                        result = handler(UUID(operation), product)
                except Exception:
                    self._trace(operation, stage, product, "error", start)
                    raise
                self._trace(operation, stage, product, "ok", start)
                return result
            except Hold as exc:
                # Only stable reason codes are permitted in scoped event records.
                if str(exc) in {
                    "request_changed",
                    "album_only_requested",
                    "scenario_review_required",
                    "invalid_scenario_match",
                    "no_confirmed_matches",
                    "scenario_evidence_required",
                    "invalid_scenario_recipe",
                    "scenario_selection_mismatch",
                    "unreviewed_scenario_layer",
                    "invalid_scenario_cut",
                    "frame_coverage",
                    "scenario_too_long",
                    "slideshow_music_required",
                    "slideshow_day_limit",
                    "stage_deadline",
                    "budget_exceeded",
                    "storage_budget",
                    "unsafe_plan_link",
                    "unreadable_workspace",
                    "audio_model_required",
                    "audio_review",
                    "unbound_audio_review",
                    "incomplete_audio_review",
                    "stale_speech_review",
                    "invalid_audio_review",
                    "invalid_reel_scope",
                    "ungrounded_caption",
                    "sensitive_caption",
                    "audio_discontinuity",
                    "visual_review_required",
                    "visual_repair_required",
                    "stale_visual_review",
                    "sensitive_dialogue",
                    "dialogue_not_reviewed",
                    "dialogue_decode",
                    "dialogue_mismatch",
                    "invalid_dialogue_sample",
                    "overlapping_dialogue",
                    "speaker_mismatch",
                    "unclassified_profanity",
                    "audience_requires_review",
                    "render_input_changed",
                    "stale_analysis",
                    "render_failed",
                    "render_timeout",
                    "render_cancelled",
                    "rejected_footage",
                    "stale_exclusions",
                    *RENDER_CODES.values(),
                    "repeated_scene",
                    "unchanged_revision",
                    "revision_budget_exhausted",
                    "missing_direction",
                    "insufficient_scenes",
                    "insufficient_distinct_scenes",
                    "interrupted_dialogue",
                    "open_chapter_audio",
                    "incomplete_story",
                    "runtime_outside_profile",
                    "invalid_music_library",
                    "music_changed",
                    "stale_direction",
                    "duplicate_footage",
                    "score_missing",
                    "insufficient_scene_variety",
                    "unsafe_music",
                    "missing_chapter_transition",
                    "unsafe_music_library",
                    "repeated_music",
                    "source_changed",
                    "invalid_chapters",
                    "stale_catalog",
                    "invalid_alternatives",
                    "selection_mismatch",
                    "missing_observations",
                    "missing_day_evidence",
                    "missing_alternative",
                    "ungrounded_story",
                    "capacity_busy",
                    "delivery_conflict",
                    "first_cut_requires_editor",
                }:
                    stream = "hold-" + stage + "-" + product
                    previous = self.store.latest(UUID(operation), stream)
                    self.store.append(
                        UUID(operation),
                        stream,
                        previous["revision"] + 1 if previous else 1,
                        "held",
                        {"reason": str(exc)},
                    )
                raise
        except Exception as error:  # noqa: BLE001 - prevent filesystem details entering history
            raise ApplicationError(
                "production_hold", non_retryable=not isinstance(error, BlockingIOError)
            ) from None
