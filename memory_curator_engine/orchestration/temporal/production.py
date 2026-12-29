"""No paths, transcripts, secrets, media or approval authority in history."""

import asyncio
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError, ChildWorkflowError


@workflow.defn
class Product:
    @workflow.run
    async def run(self, request: list[str]) -> str:
        extended = workflow.patched("collection-render-window-v1")
        cinema = workflow.patched("cinema-render-window-v1") and request[2] == "prepare"
        return await workflow.execute_activity(
            "mc_product_v1",
            request,
            start_to_close_timeout=timedelta(
                minutes=120 if cinema else 45 if extended else 10
            ),
            schedule_to_close_timeout=timedelta(
                minutes=255 if cinema else 110 if extended else 21
            ),
            heartbeat_timeout=timedelta(seconds=90)
            if workflow.patched("private-liveness-v1")
            else None,
            retry_policy=RetryPolicy(maximum_attempts=2),
            cancellation_type=workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
        )


@workflow.defn
class Production:
    @workflow.run
    async def run(self, request: list[str]) -> dict[str, str]:
        key, stage, *products = request
        if not products or len(products) > 6 or len(set(products)) != len(products):
            raise ApplicationError("invalid_scope", non_retryable=True)

        async def child(product):
            try:
                return await workflow.execute_child_workflow(
                    Product.run,
                    [key, product, stage],
                    id=f"{workflow.info().workflow_id}/{product}",
                )
            except ChildWorkflowError:
                return "held"

        return dict(
            zip(
                products,
                await asyncio.gather(*(child(p) for p in products)),
                strict=True,
            )
        )
