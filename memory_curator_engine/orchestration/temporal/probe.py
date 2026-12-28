"""Only opaque operation IDs cross the workflow boundary."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy


async def record(operation: str) -> str:
    return await workflow.execute_activity(
        "mc_probe_v1",
        operation,
        start_to_close_timeout=timedelta(seconds=15),
        schedule_to_close_timeout=timedelta(seconds=50),
        retry_policy=RetryPolicy(
            maximum_attempts=3, initial_interval=timedelta(seconds=1)
        ),
    )


@workflow.defn
class QuickProbe:
    @workflow.run
    async def run(self, operation: str) -> str:
        return await record(operation)


@workflow.defn
class RecoveryProbe:
    def __init__(self):
        self.released = False
        self.stored = False

    @workflow.signal
    def release(self):
        self.released = True

    @workflow.query
    def committed(self) -> bool:
        return self.stored

    @workflow.run
    async def run(self, operation: str) -> str:
        result = await record(operation)
        self.stored = True
        await workflow.wait_condition(lambda: self.released)
        return result
