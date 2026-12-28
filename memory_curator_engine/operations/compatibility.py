"""Reject incompatible generation changes before service mutation."""

import json
import os

from .postgres_identity import Hold, atomic, read


def contract(journal):
    return {
        "version": 1,
        "installation": journal.installation_id,
        "generation": journal.candidate_generation,
        "release": journal.release,
        "manifest": journal.manifest_sha256,
        "postgres": 16,
        "application": "0001_probe",
        "temporal": "1.19",
        "visibility": "1.15",
        "worker": "mc_probe_v1",
        "workflow": 1,
        "payload_reader": 1,
    }


def preflight(root, journal, *, activating=False):
    state = root / "state"
    marker = state / "active.json"
    if os.path.lexists(marker) and json.loads(read(marker)) != contract(journal):
        raise Hold("incompatible")
    if activating or os.path.lexists(marker):
        for file in (
            state / "postgres.json",
            state / "application-schema.json",
            state / "temporal-schemas.json",
            state / "temporal/namespace",
            state / "temporal/rpc.crt",
            state / "temporal/rpc.key",
            root / "data/postgres/cluster/PG_VERSION",
        ):
            if not os.path.lexists(file) or not read(file):
                raise Hold("installation_incomplete")
    elif (
        journal.active_generation
        or not os.path.lexists(state / "postgres.json")
        and any(
            os.path.lexists(p)
            for p in (
                root / "data",
                state / "application-schema.json",
                state / "temporal-schemas.json",
                state / "temporal",
            )
        )
    ):
        raise Hold("installation_incomplete")


def activate(root, journal):
    preflight(root, journal, activating=True)
    atomic(
        root / "state/active.json",
        json.dumps(contract(journal), sort_keys=True).encode(),
    )


async def replay(histories):
    from temporalio.worker import Replayer

    from ..orchestration.temporal.probe import QuickProbe, RecoveryProbe

    if not histories:
        raise Hold("missing_history")
    replayer = Replayer(workflows=[QuickProbe, RecoveryProbe])
    for history in histories:
        await replayer.replay_workflow(history)
