"""On-demand, single-owner studio for a locally trusted source checkout."""

import asyncio
import json
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from uuid import UUID, uuid5

from ..common.media import inputs
from ..operations.locking import coordinator
from ..operations.postgres import Postgres
from ..operations.postgres_identity import Hold, private_dir, read
from ..operations.resources import CORE, Ledger, capacity
from ..operations.temporal import Temporal
from ..persistence.schema import prepare_application
from ..workers.production import production_worker
from .production import PRODUCTS, Studio, snapshot
from .quality import Evaluation, require_quality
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


async def run(root, source, action, products, reviews=None):
    if (
        action not in ("draft", "deliver")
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
    operation = uuid5(
        experience, digest([snapshot(source), products, "private-source-v1"])
    )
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
        ledger.reserve(tenant, CORE)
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
        studio = Studio(store, source, workspace)
        if action == "deliver":
            checked = {}
            for product in products:
                row = store.latest(operation, product)
                checked[product] = (row, approval(row, reviews[product]))
            for product, (row, args) in checked.items():
                if row["stage"] == "draft":
                    studio.approve(operation, product, *args)
        service = Temporal(pg, pg.runtime.parent / "temporal")
        cleanup.callback(service.stop)
        client = await service.start()
        async with production_worker(client, studio, experience) as submit:
            results = await submit(
                operation, "prepare" if action == "draft" else "deliver", products
            )
        report = {}
        for product in products:
            row = store.latest(operation, product)
            revision = results.get(product)
            if not row or not revision or revision == "held":
                report[product] = {"state": "held"}
                continue
            if row["payload"]["revision"] != revision:
                raise Hold("revision_conflict")
            with studio.workspace(operation, product) as work:
                outputs = studio._verify(work, row["payload"])
            if action == "deliver":
                if row["stage"] != "delivered":
                    raise Hold("missing_receipt")
                studio.deliver(operation, product)
                edition = studio.root / "editions" / (operation.hex + "-" + product)
                outputs = {name: edition / name for name in outputs}
            report[product] = {
                "state": row["stage"],
                "revision": revision,
                "first_cut": row["payload"]["first_cut"],
                "files": {name: str(path) for name, path in outputs.items()},
            }
        return report


def main():
    base, action, folder, only = sys.argv[1:]
    products = PRODUCTS if only == "all" else (only,)
    os.umask(0o077)
    try:
        reviews = None
        if action == "deliver":
            if sys.stdin.isatty():
                raise Hold("review_required")
            data = sys.stdin.buffer.read(65537)
            if len(data) > 65536:
                raise Hold("invalid_review")
            reviews = json.loads(data)
        report = asyncio.run(run(Path(base), Path(folder), action, products, reviews))
        print(json.dumps(report, indent=2))
        return 3 if any(item["state"] == "held" for item in report.values()) else 0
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
