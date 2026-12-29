"""Isolate editable decisions from immutable production and delivery revisions."""

import asyncio
import os
import shutil
from pathlib import Path
from uuid import uuid5

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold, private_dir
from ..operations.scratch import temporary
from .assess import evaluate
from .contracts import POLICY, load
from .edition import publish_private
from .storage import digest


def inventory(path):
    files = {}
    for item in sorted(path.rglob("*")):
        if item.is_symlink():
            raise Hold("unsafe_plan_link")
        relative = item.relative_to(path)
        if relative.parts[0] == "memorycurator-swift-cache" or item.name == ".DS_Store":
            continue
        if item.is_dir():
            continue
        if not item.is_file() or item.stat().st_nlink != 1:
            raise Hold("unsafe_plan_entry")
        files[item.relative_to(path).as_posix()] = fingerprint(item)
    return digest(files)


def branch(studio, parent, products):
    from .direction import PROFILES
    from .governance import reserve

    claims = {}
    plans = {}
    for product in products:
        row = studio.store.latest(parent, product)
        if not row or row["stage"] != "requested":
            raise Hold("plan_required")
        with studio.workspace(parent, product) as work:
            plans[product] = inventory(work)
            mib = 2048
            if product in PROFILES:
                count = (
                    max(1, len(list(work.glob(".hikes/auto-*/reels/*/edit.json"))))
                    if product == "reels"
                    else 1
                )
                mib = 512 + 12 * PROFILES[product].maximum * count
            claims[product] = (plans[product], mib)
    reserve(studio.store, parent, claims)
    key = uuid5(parent, digest([POLICY, plans]))
    for product in products:
        if studio.store.latest(key, product):
            continue
        info = studio.store.latest(parent, product)["payload"]
        with studio.workspace(parent, product) as work:
            dest = private_dir(studio.root / key.hex, create=True) / product
            if not os.path.lexists(dest):
                with temporary(dest.parent) as (tmp, _):
                    copied = Path(tmp) / "work"
                    shutil.copytree(
                        work,
                        copied,
                        symlinks=True,
                        ignore=shutil.ignore_patterns(
                            "memorycurator-swift-cache", ".DS_Store"
                        ),
                    )
                    if inventory(copied) != plans[product]:
                        raise Hold("plan_changed")
                    copied.rename(dest)
            if dest.resolve() != dest or inventory(dest) != plans[product]:
                raise Hold("plan_changed")
            studio.store.append(
                key,
                product,
                1,
                "requested",
                {**info, "parent": parent.hex, "plan": plans[product]},
            )
    return key


async def produce(
    studio, submit, parent, action, products, *, reviews=None, validate_review=None
):
    store = studio.store
    report = {}
    if action in ("plan", "create", "draft"):
        results = await submit(parent, "plan", products)
        for product in products:
            row = store.latest(parent, product)
            if results.get(product) == "held" or not row:
                report[product] = {"state": "held", "reason": "planning_failed"}
                continue
            info = row["payload"]
            with studio.workspace(parent, product) as work:
                folder = work / ".hikes" / info["workspace"]
                data = load(folder / "evidence-catalog.json")
                if data["revision"] != info["catalog"]:
                    raise Hold("stale_catalog")
                report[product] = {
                    "state": "planned",
                    "workspace": str(folder),
                    "catalog": info["catalog"],
                }
                if product == "slideshows":
                    report[product]["music"] = load(folder / "slideshow-request.json")
        if action == "plan":
            return report
    available = tuple(p for p in products if report.get(p, {}).get("state") != "held")
    if not available:
        return report
    key = await asyncio.to_thread(branch, studio, parent, available)
    manual = {}
    if action == "deliver":
        for name in available:
            manual[name] = validate_review(store.latest(key, name), reviews[name])
        action = "finish"
    if action != "finish":
        results = await submit(key, "prepare", available)
    ready = []
    for product in available:
        row = store.latest(key, product)
        if (
            not row
            or row["stage"] == "requested"
            or (action != "finish" and results.get(product) == "held")
        ):
            report[product] = {
                "state": "held",
                "reason": "review_required"
                if action == "finish"
                else "render_or_audio_hold",
            }
            failure = store.latest(key, "hold-prepare-" + product)
            if failure:
                report[product]["reason"] = failure["payload"]["reason"]
            if row and row["stage"] == "requested":
                report[product]["workspace"] = str(
                    studio.root
                    / key.hex
                    / product
                    / ".hikes"
                    / row["payload"]["workspace"]
                )
            continue
        payload = row["payload"]
        with studio.workspace(key, product) as work:
            files = await asyncio.to_thread(studio._verify, work, payload)
            report[product] = {
                "state": "draft",
                "operation": key.hex,
                "revision": payload["revision"],
                "workspace": str(work / ".hikes" / payload["workspace"]),
                "files": {name: str(path) for name, path in files.items()},
                "first_cut": payload["first_cut"],
            }
        if payload["first_cut"]:
            report[product].update(
                reason="first_cut_requires_editor", label="First cut — heuristic"
            )
            continue
        try:
            checks, metrics = await asyncio.to_thread(
                evaluate, studio, key, product, row
            )
            store.append(
                key,
                "checks-" + product,
                1,
                "assessed",
                {
                    "revision": payload["revision"],
                    "metrics": metrics,
                    "policy": digest(POLICY),
                },
            )
            report[product]["checks"] = metrics
            if action in ("create", "finish"):
                if row["stage"] == "draft":
                    decision = manual.get(
                        product,
                        (
                            payload["revision"],
                            uuid5(store.tenant, "private-local-v1"),
                            checks,
                        ),
                    )
                    await asyncio.to_thread(studio.approve, key, product, *decision)
                ready.append(product)
        except Hold as exc:
            report[product].update(state="held", reason=str(exc))
    if ready:
        delivered = await submit(key, "deliver", tuple(ready))
        for product in ready:
            if delivered.get(product) != report[product]["revision"]:
                report[product].update(state="held", reason="delivery_conflict")
                continue
            await asyncio.to_thread(studio.deliver, key, product)
            dest = studio.root / "editions" / (key.hex + "-" + product)
            report[product].update(
                state="delivered",
                files={n: str(dest / n) for n in report[product]["files"]},
            )
        await asyncio.to_thread(publish_private, studio, key, report)
    return report
