"""On-demand, single-owner studio for a locally trusted source checkout."""

import asyncio
import json
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from uuid import UUID, uuid5

from ..common.media import PHOTO_EXTENSIONS, VIDEO_EXTENSIONS, inputs
from ..discovery.index import fingerprint
from ..operations.isolation import isolated
from ..operations.locking import coordinator
from ..operations.postgres import Postgres
from ..operations.postgres_identity import Hold, private_dir, read
from ..operations.resources import CORE, Ledger, capacity
from ..operations.temporal import Temporal
from ..persistence.schema import prepare_application
from ..workers.production import production_worker
from .coordinator import produce
from .exclusions import decisions
from .policy import preferences
from .production import PRODUCTS, Studio
from .quality import Evaluation, require_quality
from .speech_review import published
from .storage import Store, digest, install


def approval(row, review):
    """A local operator attests the assessments. Never read approval from the media."""
    if not row or row["stage"] not in ("draft", "approved", "delivered"):
        raise Hold("draft_required")
    revision = row["payload"]["revision"]
    if (
        set(review) != {"revision", "reviewer", "evaluations"}
        or review["revision"] != revision
    ):
        raise Hold("stale_review")
    reviewer = UUID(review["reviewer"])
    evaluations = [Evaluation(**record) for record in review["evaluations"]]
    require_quality(revision, evaluations)
    if (
        not reviewer.int
        or len({e.assessor.strip().casefold() for e in evaluations}) != 5
    ):
        raise Hold("assessment_independence")
    if row["stage"] != "draft" and (
        row["payload"]["reviewer"] != reviewer.hex
        or row["payload"]["evaluations"] != review["evaluations"]
    ):
        raise Hold("review_conflict")
    return revision, reviewer, evaluations


def semantic_review(base, home, workspace):
    """No media writes, network access, secrets or approval authority."""
    local = Path(__file__).resolve().parents[2] / ".venv/bin/python"
    if (
        not local.is_file()
        or not workspace.is_relative_to(base / "studio")
        or workspace.resolve() != workspace
    ):
        return {"advisory": True, "state": "unavailable"}
    try:
        result = subprocess.run(
            isolated(
                [
                    local,
                    "-I",
                    "-B",
                    "-c",
                    "import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('memory_curator_engine.studio.semantic',run_name='__main__')",
                    Path(__file__).resolve().parents[2],
                    workspace,
                    "--private-index",
                ],
                [
                    Path(__file__).resolve().parents[1],
                    workspace,
                    home / ".cache/huggingface",
                ],
            ),
            cwd=base,
            env={
                "PATH": "/usr/bin:/bin",
                "HF_HUB_OFFLINE": "1",
                "LC_ALL": "C",
                "HOME": str(home),
                "TOKENIZERS_PARALLELISM": "false",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=90,
            check=True,
        )
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"advisory": True, "state": "unavailable"}


async def run(root, source, action, products, reviews=None, reel=None, intent=None):
    if intent is not None and (
        reel
        or products != (intent["product"],)
        or products not in (("albums",), ("reels",))
    ):
        raise Hold("invalid_request")
    if reel is not None and (
        products != ("reels",) or type(reel) is not int or reel < 1
    ):
        raise Hold("invalid_reel_scope")
    if (
        action
        not in (
            "draft",
            "deliver",
            "plan",
            "review",
            "finish",
            "create",
            "footage-review",
            "preferences",
        )
        or not products
        or not set(products) <= set(PRODUCTS)
    ):
        raise Hold("invalid_scope")
    if (
        source.resolve() != source
        or root.resolve() != root
        or source.is_relative_to(root)
        or root.is_relative_to(source)
        or source in (Path.home(), Path("/"))
        or not next(inputs(source), None)
    ):
        raise Hold("invalid_collection")
    if action == "deliver" and (
        not isinstance(reviews, dict) or set(reviews) != set(products)
    ):
        raise Hold("review_required")
    state = private_dir(root / "state")
    record = json.loads(read(state / "installation.json"))
    manifest = read(state / "manifest.json", 2**21)
    if json.loads(manifest).get("profile") != "private-source-v1":
        raise Hold("wrong_profile")
    tenant = UUID(record["installation_id"])
    experience = uuid5(tenant, str(source))
    files = (
        [] if action == "preferences" else [(p, fingerprint(p)) for p in inputs(source)]
    )
    assets = {sha: p for p, sha in files if p.suffix.lower() in VIDEO_EXTENSIONS}
    snapshot = digest([(str(p.relative_to(source)), sha) for p, sha in files])
    operation = uuid5(experience, digest([snapshot, products, "private-source-v1"]))
    if intent:
        operation = uuid5(operation, digest(["intent-v1", intent]))
    if reel:
        operation = uuid5(operation, f"single-reel-v1/{reel}")
    speech = None if action == "preferences" else published(root.parent, source)
    if speech:
        operation = uuid5(operation, digest(speech))
    with (
        coordinator(
            os.open(
                state / "installation.lock",
                os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
                0o600,
            ),
            os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW),
            tenant.hex,
            record["revision"],
        ),
        ExitStack() as cleanup,
    ):
        workspace = private_dir(root / "studio", create=True)
        ledger = Ledger(workspace, capacity(workspace))
        available = ledger.reserve(tenant, CORE)
        cleanup.callback(ledger.release, tenant, confirmed=True)
        pg = Postgres(root)

        def stop():
            if (pg.data / "postmaster.pid").exists():
                pg.stop_postgres()

        cleanup.callback(stop)
        app = prepare_application(pg, manifest)
        cleanup.callback(app.close)
        install(pg)
        store = Store(app, tenant)
        from .governance import retention

        memory_request = (
            action == "preferences"
            and isinstance(reviews, dict)
            and "memory" in reviews
        )
        memory = retention(store, experience, reviews if memory_request else None)
        if memory_request:
            reviews = None
        if (
            not memory["enabled"]
            and action == "preferences"
            and reviews
            and reviews.get("feedback") is not None
        ):
            raise Hold("memory_disabled")
        profile = preferences(
            store, experience, reviews if action == "preferences" else None
        )
        if action == "preferences":
            return {"preferences": {"state": "recorded", "memory": memory, **profile}}
        if not memory["enabled"]:
            profile["memory_enabled"] = False
        operation = uuid5(operation, digest(profile))
        active = decisions(
            store, assets, reviews if action == "footage-review" else None
        )
        if action == "footage-review":
            return {"footage": {"state": "recorded", "active": active}}
        if active:
            operation = uuid5(operation, digest(active))
        studio = Studio(
            store,
            source,
            workspace,
            speech=speech,
            exclusions=active,
            reel=reel,
            intent=intent,
            profile=profile,
        )
        service = Temporal(pg, pg.runtime.parent / "temporal")
        cleanup.callback(service.stop)
        client = await service.start()
        async with production_worker(
            client,
            studio,
            experience,
            available=available if sys.platform == "linux" else None,
        ) as submit:
            report = await produce(
                studio,
                submit,
                uuid5(operation, "studio-v2"),
                action,
                products,
                reviews=reviews,
                validate_review=approval,
            )

        if action == "plan":
            from .governance import scenes

            for product, item in report.items():
                if (
                    product in ("reels", "timeline", "documentary")
                    and item.get("state") == "planned"
                ):
                    critique = semantic_review(
                        root, Path.home(), Path(item["workspace"])
                    )
                    vectors = critique.pop("vectors", None)
                    if vectors and memory["enabled"]:
                        critique["similar_to_opening"] = scenes(
                            store,
                            experience,
                            product,
                            critique["model"],
                            vectors,
                            critique["anchor"],
                        )
                    item["semantic_review"] = critique
                    if intent and "topic" in intent:
                        item["scenario"] = {
                            "topic": intent["topic"],
                            "status": "review_required",
                            "coverage": "inspect_all_sources",
                        }
        return report


def applicable(extensions):
    return tuple(
        p
        for p in PRODUCTS
        if p == "capsule"
        or extensions
        & (PHOTO_EXTENSIONS if p in ("albums", "slideshows") else VIDEO_EXTENSIONS)
    )


def main():
    base, action, folder, only, *extra = sys.argv[1:]
    products = PRODUCTS if only == "all" else (only,)
    os.umask(0o077)
    try:
        reviews = None
        if action in ("deliver", "footage-review", "preferences"):
            if sys.stdin.isatty():
                raise Hold("review_required")
            data = sys.stdin.buffer.read(65537)
            if len(data) > 65536:
                raise Hold("invalid_review")
            reviews = json.loads(data)
            if action in ("footage-review", "preferences") and not isinstance(
                reviews, dict
            ):
                raise Hold("invalid_exclusion_request")
        if only == "all":
            extensions = {p.suffix.lower() for p in inputs(Path(folder))}
            products = applicable(extensions)
        print(
            json.dumps(
                {
                    "provider": "local",
                    "maximum_api_cost_usd": 0,
                    "publication": False,
                    "products": products,
                }
            ),
            file=sys.stderr,
            flush=True,
        )
        if len(extra) > 1:
            raise Hold("invalid_reel_scope")
        intent = (
            json.loads(extra.pop()[7:])
            if extra and extra[0].startswith("intent=")
            else None
        )
        report = asyncio.run(
            run(
                Path(base),
                Path(folder),
                action,
                products,
                reviews,
                int(extra[0]) if extra else None,
                intent,
            )
        )
        print(json.dumps(report, indent=2))
        return (
            3
            if any(
                item["state"] == "held"
                or (
                    action in ("create", "finish", "deliver")
                    and item["state"] != "delivered"
                )
                for item in report.values()
            )
            else 0
        )
    except Exception as exc:  # noqa: BLE001 - avoid leaking media or driver errors
        print(
            json.dumps(
                {
                    "state": "held",
                    "reason": str(exc)
                    if isinstance(exc, Hold)
                    else "private_run_failed",
                }
            )
        )
        return 3
