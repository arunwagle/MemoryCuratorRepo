"""The private worker binds a tenant and one experience to a dedicated queue."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import timedelta

from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.worker import Worker

from ..operations.postgres_identity import Hold
from ..orchestration.temporal.production import Product, Production
from ..studio.production import PRODUCTS


@asynccontextmanager
async def production_worker(client, studio, experience):
    queue = "studio-" + studio.store.tenant.hex + "-" + experience.hex
    with ThreadPoolExecutor(max_workers=2) as executor:
        async with Worker(
            client,
            task_queue=queue,
            workflows=[Production, Product],
            activities=[studio.execute],
            activity_executor=executor,
            max_concurrent_activities=2,
            max_concurrent_workflow_tasks=3,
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
                    {"experience": experience.hex, "products": list(products)},
                )
                try:
                    handle = await client.start_workflow(
                        Production.run,
                        [str(operation), stage, *products],
                        id=name,
                        task_queue=queue,
                        execution_timeout=timedelta(hours=2),
                        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                    )
                except WorkflowAlreadyStartedError:
                    handle = client.get_workflow_handle(name)
                return await handle.result()

            yield submit
