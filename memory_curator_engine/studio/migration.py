"""Shadow import. Original workspaces and production pointers never change."""

import json
import os
import tempfile
from pathlib import Path
from uuid import uuid5

from ..operations.postgres_identity import Hold, atomic, private_dir
from .editor import inspect_legacy
from .storage import digest


def stage(store, experience, legacy, root, expected):
    """Reconcile a read-only inventory to one content-addressed private copy."""
    if not expected or inspect_legacy(legacy) != expected:
        raise Hold("legacy_changed")
    if root.resolve() != root or root.is_relative_to(legacy):
        raise Hold("unsafe_workspace")
    tenant = private_dir(private_dir(root) / store.tenant.hex, create=True)
    archive = private_dir(tenant / "imports", create=True)
    key = uuid5(experience, digest(expected))
    destination = archive / key.hex
    if not os.path.lexists(destination):
        with tempfile.TemporaryDirectory(dir=archive) as work:
            staging = private_dir(Path(work) / "shadow", create=True)
            for name in expected:
                target = staging / name
                if target.parent != staging:
                    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                with (legacy / name).open("rb") as stream:
                    data = stream.read(16777217)
                if len(data) > 16777216:
                    raise Hold("legacy_oversize")
                json.loads(data)
                atomic(target, data)
            if (
                inspect_legacy(staging) != expected
                or inspect_legacy(legacy) != expected
            ):
                raise Hold("legacy_changed")
            staging.rename(destination)
    if inspect_legacy(private_dir(destination)) != expected:
        raise Hold("legacy_conflict")
    store.append(
        key,
        "legacy",
        1,
        "quarantined",
        {
            "experience": experience.hex,
            "digest": digest(expected),
            "count": len(expected),
        },
    )
    return key
