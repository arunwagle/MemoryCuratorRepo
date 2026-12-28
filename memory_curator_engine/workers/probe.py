"""Probe worker and direct workflow attachment. Visibility is advisory."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import UUID, uuid5

from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.worker import Worker

from ..activities.probe import ProbeActivity
from ..operations.postgres_identity import Hold
from ..orchestration.temporal.probe import QuickProbe, RecoveryProbe

QUEUE = "memorycurator-probe-v1"


@asynccontextmanager
async def worker(client: Client, runtime):
    with ThreadPoolExecutor(max_workers=2) as executor:
        async with Worker(
            client,
            task_queue=QUEUE,
            workflows=[QuickProbe, RecoveryProbe],
            activities=[ProbeActivity(runtime).record],
            activity_executor=executor,
            max_concurrent_activities=2,
            max_concurrent_workflow_tasks=2,
            graceful_shutdown_timeout=timedelta(seconds=15),
        ) as running:
            yield running


async def start(client, operation: UUID, *, waiting=False):
    kind = RecoveryProbe if waiting else QuickProbe
    name = f"mc/{kind.__name__}/{operation}"
    try:
        return await client.start_workflow(
            kind.run,
            str(operation),
            id=name,
            task_queue=QUEUE,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
            execution_timeout=timedelta(days=2) if waiting else timedelta(seconds=60),
        )
    except WorkflowAlreadyStartedError:
        return client.get_workflow_handle(name)


async def quick(client, operation):
    handle = await start(client, operation)
    if await handle.result() != str(uuid5(operation, "render")):
        raise Hold("worker_result_mismatch")
    return handle
