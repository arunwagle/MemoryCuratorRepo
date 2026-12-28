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
        return await workflow.execute_activity(
            "mc_product_v1",
            request,
            start_to_close_timeout=timedelta(minutes=10),
            schedule_to_close_timeout=timedelta(minutes=21),
            retry_policy=RetryPolicy(maximum_attempts=2),
            cancellation_type=workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
        )


@workflow.defn
class Production:
    @workflow.run
    async def run(self, request: list[str]) -> dict[str, str]:
        key, stage, *products = request
        if not products or len(products) > 5 or len(set(products)) != len(products):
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
