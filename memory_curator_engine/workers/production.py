"""The private worker binds a tenant and one experience to a dedicated queue."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import timedelta

from temporalio.client import WorkflowFailureError
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import CancelledError as WorkflowCancelled
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.worker import Worker

from ..operations.postgres_identity import Hold
from ..orchestration.temporal.production import Product, Production
from ..studio.policy import Limits
from ..studio.production import PRODUCTS
from ..studio.storage import digest


@asynccontextmanager
async def production_worker(client, studio, experience, *, available=None):
    queue = (
        "studio-"
        + studio.store.tenant.hex
        + "-"
        + experience.hex
        + "-"
        + digest([studio.profile, studio.reel, studio.exclusions, studio.speech])[:24]
    )
    workers = Limits().workers
    if available is not None:
        workers = min(
            workers, available.cpu, available.workers, available.ram_mib // 2048
        )
        if workers < 1:
            raise Hold("capacity_busy")
    with ThreadPoolExecutor(max_workers=workers) as executor:
        async with Worker(
            client,
            task_queue=queue,
            workflows=[Production, Product],
            activities=[studio.execute],
            activity_executor=executor,
            max_concurrent_activities=workers,
            max_concurrent_workflow_tasks=3,
            max_heartbeat_throttle_interval=timedelta(seconds=3),
        ):

            async def submit(operation, stage, products):
                if stage not in {"plan", "prepare", "deliver"} or not set(
                    products
                ) <= set(PRODUCTS):
                    raise Hold("invalid_scope")
                name = f"{queue}/{operation.hex}/{stage}"
                studio.store.append(
                    operation,
                    "scope-" + stage,
                    1,
                    "bound",
                    {
                        "experience": experience.hex,
                        "products": list(products),
                        "controls": digest(studio.profile),
                    },
                )

                async def attempt(identifier, subset):
                    try:
                        handle = await client.start_workflow(
                            Production.run,
                            [str(operation), stage, *subset],
                            id=identifier,
                            task_queue=queue,
                            execution_timeout=timedelta(
                                hours=6 if stage == "prepare" else 2
                            ),
                            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                        )
                    except WorkflowAlreadyStartedError:
                        handle = client.get_workflow_handle(identifier)
                    try:
                        return await handle.result()
                    except asyncio.CancelledError:
                        await asyncio.shield(handle.cancel())
                        raise

                try:
                    results = await attempt(name, products)
                except WorkflowFailureError as error:
                    # A fresh client submission may resume a previously cancelled
                    # local stage. Never restart cancellation from the same caller.
                    if (
                        not isinstance(error.cause, WorkflowCancelled)
                        or stage == "deliver"
                    ):
                        raise Hold("workflow_reconciliation_required") from None
                    studio.store.append(
                        operation,
                        "resume-" + stage,
                        1,
                        "resumed",
                        {
                            "products": list(products),
                            "controls": digest(studio.profile),
                        },
                    )
                    try:
                        return await attempt(name + "/resume", products)
                    except WorkflowFailureError:
                        raise Hold("resume_exhausted") from None
                for product in retryable(
                    studio.store, operation, stage, results, studio=studio
                ):
                    # One deterministic recovery ID per product. Replays cannot
                    # multiply retries or disturb siblings that already succeeded.
                    studio.store.append(
                        operation,
                        "recovery-" + stage + "-" + product,
                        1,
                        "requested",
                        {"attempt": 2},
                    )
                    recovered = await attempt(name + "/recovery/" + product, [product])
                    results[product] = recovered[product]
                return results

            yield submit


def preview_overrun(studio, operation, product):
    """Detect uncommitted pre-fix plans where estimated container time exceeded video."""
    from ..studio.contracts import load
    from ..studio.guard import usage

    if product not in ("reels", "timeline", "documentary"):
        return False
    with studio.workspace(operation, product) as work:
        usage(work)
        folders = list(work.glob(".hikes/auto-*"))
        if len(folders) != 1:
            return False
        folder = folders[0]
        if (folder / "evidence-catalog.json").exists() or not all(
            (folder / name).is_file()
            for name in ("brief.json", "knowledge.json", "selection.json")
        ):
            return False
        sources = load(folder / "selection.json")["sources"]
        return any(
            m["end"] > sources[m["file"]]["duration_seconds"] + 0.05
            for m in load(folder / "knowledge.json")["moments"].values()
        )


def retryable(store, operation, stage, results, *, studio=None):
    """Resume bounded failures once, without retrying editorial or authorization holds."""
    for product, state in results.items():
        if state != "held" or stage not in ("prepare", "plan"):
            continue
        if store.latest(operation, "recovery-" + stage + "-" + product):
            yield product
            continue
        event = store.latest(operation, "hold-" + stage + "-" + product)
        if stage == "plan":
            if (
                studio
                and not event
                and not store.latest(operation, product)
                and preview_overrun(studio, operation, product)
            ):
                yield product
            continue
        if event and event["payload"]["reason"] in {
            "capacity_busy",
            "encoder_failed",
            "render_timeout",
        }:
            yield product
