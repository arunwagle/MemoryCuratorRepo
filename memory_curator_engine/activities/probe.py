"""Synchronous database activity. No provider, agent or media access."""

import hashlib
from uuid import UUID, uuid5

from temporalio import activity
from temporalio.exceptions import ApplicationError

from ..operations.postgres_identity import Hold
from ..persistence.probe import Probe, Reference, reconcile


class ProbeActivity:
    def __init__(self, runtime):
        self.runtime = runtime

    @activity.defn(name="mc_probe_v1")
    def record(self, operation: str) -> str:
        key = UUID(operation)

        def ref(name):
            return Reference(
                uuid5(key, name), len(name), hashlib.sha256(name.encode()).hexdigest()
            )

        probe = Probe(key, ref("original"), ref("render"), "synthetic", (1, 2, 3))
        try:
            return str(reconcile(self.runtime, probe).id)
        except Hold as error:
            raise ApplicationError(
                "probe_storage_hold", non_retryable=str(error) != "database_busy"
            ) from None
