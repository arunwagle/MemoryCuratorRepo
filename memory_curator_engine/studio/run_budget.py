"""Reserve each approved audio scope once. A reservation is not a provider invoice."""

import json
import os
import re

from ..operations.postgres_identity import atomic, private_dir, read

CENT = 10_000_000
DEFAULT_RUN_CENTS = 1_000


def budget(root, preview, run_id, proposed, *, reserve=False, approve_increase=False):
    """Called under the private launcher lock. Uncertain charges stay reserved."""
    if not re.fullmatch("[a-f0-9]{32}", run_id):
        raise ValueError("invalid_run_id")
    folder = root / "run-budgets"
    if os.path.lexists(folder):
        private_dir(folder)
    path = folder / (run_id + ".json")
    current = {"run_id": run_id, "cap_cents": DEFAULT_RUN_CENTS, "scopes": {}}
    if os.path.lexists(path):
        current = json.loads(read(path, limit=1024 * 1024))
    scopes = current["scopes"]
    approved = current["cap_cents"]
    if (
        current["run_id"] != run_id
        or type(approved) is not int
        or approved < 0
        or not isinstance(scopes, dict)
        or any(
            not re.fullmatch("[a-f0-9]{64}", key)
            or type(amount) is not int
            or amount <= 0
            for key, amount in scopes.items()
        )
        or sum(scopes.values()) > approved * CENT
    ):
        raise ValueError("invalid_run_budget")
    cap = approved if proposed is None else proposed
    if type(cap) is not int or not 0 <= cap < 2**63 // CENT:
        raise ValueError("invalid_budget_cents")
    previous = scopes.get(preview.scope_sha256, 0)
    if previous and previous != preview.maximum:
        raise ValueError("reconcile_before_retry")
    reserved = sum(scopes.values())
    additional = preview.maximum - previous
    needed = (reserved + additional + CENT - 1) // CENT
    report = {
        "run_id": run_id,
        "approved_cents": approved,
        "proposed_cents": cap,
        "reserved_nano_usd": reserved,
        "remaining_nano_usd": approved * CENT - reserved,
        "additional_nano_usd": additional,
        "minimum_total_cents": needed,
        "approval_required_cents": max(0, needed - approved),
        "decision": (
            "reduce_scope_or_increase"
            if cap < needed
            else "approve_increase_or_abort"
            if cap > approved
            else "within_budget"
        ),
        "shortfall_cents": max(0, needed - cap),
    }
    if reserve:
        if cap < needed or (cap > approved and not approve_increase):
            raise ValueError("run_budget_approval_required")
        if not previous or cap != approved:
            private_dir(folder, create=True)
            scopes[preview.scope_sha256] = preview.maximum
            current["cap_cents"] = cap
            data = json.dumps(current, sort_keys=True).encode()
            if len(data) > 1024 * 1024:
                raise ValueError("run_budget_full")
            atomic(path, data)
    return report
