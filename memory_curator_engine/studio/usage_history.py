"""Read local Codex counters for completed Studio deliveries. No account or network access."""

import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from uuid import UUID

from ..intent import PRODUCTS
from ..operations.postgres_identity import atomic, private_dir, read
from .token_cost import RATES, count


def session(thread):
    """Only the active thread or a thread marked by a successful local delivery."""
    if not thread or not re.fullmatch("[0-9a-f-]{36}", thread):
        return None
    try:
        if str(UUID(thread)) != thread:
            return None
    except ValueError:
        return None
    home = (
        Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        .expanduser()
        .resolve()
    )
    for base in ("sessions", "archived_sessions"):
        root = home / base
        pattern = (
            ("????/??/??/" if base == "sessions" else "")
            + "rollout-*-"
            + thread
            + ".jsonl"
        )
        for path in root.glob(pattern):
            if (
                path.resolve() == path
                and path.is_file()
                and path.stat().st_uid == os.getuid()
            ):
                return path
    return None


def receipt(item, studio):
    """Match successful structured launcher results to a local evidence catalog."""
    if item.get("type") != "CommandExecution" or item.get("exit_code") != 0:
        return None
    command = str(item.get("command", ""))
    if not any(
        s in command
        for s in (
            "private_studio.py create ",
            "private_studio.py deliver ",
            "memory-curator create ",
            "memory_curator_engine create ",
        )
    ):
        return None
    text = item.get("aggregated_output") or ""
    return match_report(text, studio)


def match_report(text, studio):
    start = text.rfind("\n{\n")
    result = json.loads(text[start + 1 :])
    if not result or not set(result) <= PRODUCTS.keys():
        return None
    states = {v["state"] for v in result.values()}
    if len(states) != 1 or not states <= {"planned", "draft", "delivered"}:
        return None
    state = states.pop()
    catalogs = []
    operations = set()
    photos = videos = 0
    focused = False
    for product, row in sorted(result.items()):
        workspace = Path(row["workspace"])
        parts = workspace.relative_to(studio).parts
        if (
            len(parts) != 5
            or parts[2:5] != (product, ".hikes", workspace.name)
            or workspace.resolve() != workspace
        ):
            return None
        tenant, operation = parts[:2]
        if not all(re.fullmatch("[0-9a-f]{32}", s) for s in (tenant, operation)):
            return None
        if state == "delivered":
            revision = row["revision"]
            if (
                row["operation"] != operation
                or not re.fullmatch("[0-9a-f]{64}", revision)
                or not (workspace.parents[1] / "approved" / revision).is_file()
                or not (
                    studio / tenant / "editions" / (operation + "-" + product)
                ).is_dir()
            ):
                return None
        operations.add(operation)
        catalog_file = workspace / "evidence-catalog.json"
        if catalog_file.resolve() != catalog_file:
            return None
        data = json.loads(catalog_file.read_bytes())
        catalogs.append(data["revision"])
        kinds = Counter(a.get("kind") for a in data["assets"].values())
        photos = max(photos, kinds["photo"])
        videos = max(videos, kinds["video"])
        if product == "reels":
            focused = any(
                (workspace / file).is_file()
                for file in ("request.json", "reel-scope.json")
            )
    if len(operations) != 1:
        return None
    scope = next(iter(result)) if len(result) == 1 else "all"
    return (
        state,
        operations.pop(),
        tuple(catalogs),
        {
            "scope": scope,
            "focused": focused,
            "photos": photos,
            "videos": videos,
            "products": sorted(result),
        },
    )


def measured(records):
    """Check every response against cumulative counters before using a turn."""
    totals = Counter()
    groups = defaultdict(Counter)
    seen = set()
    for row in records:
        key = row["response_id"]
        if not key or key in seen:
            raise ValueError("ambiguous_response")
        seen.add(key)
        model = row["model"]
        usage = row["usage"]
        incoming, cached, out = (
            count(usage[k])
            for k in ("input_tokens", "cached_input_tokens", "output_tokens")
        )
        if (
            model not in RATES
            or cached > incoming
            or row.get("service_tier", "default") not in ("default", "standard")
            or usage.get("cache_write_input_tokens", 0)
            or incoming + out != usage["total_tokens"]
        ):
            raise ValueError("unsupported_usage")
        totals.update(
            input_tokens=incoming, cached_input_tokens=cached, output_tokens=out
        )
        if any(row["turn_token_usage"][k] != v for k, v in totals.items()):
            raise ValueError("incomplete_usage")
        groups[model, int(incoming > 272000), row["day"]].update(
            input=incoming - cached, cached_input=cached, output=out
        )
    if not groups:
        raise ValueError("missing_usage")
    return groups


def scan(path, thread, studio, links=()):
    """Ignore messages, tool arguments and unrelated turns. Never store source text."""
    records = defaultdict(list)
    jobs = defaultdict(list)
    active = None
    pending = defaultdict(list)
    samples = {}
    with path.open("rb") as stream:
        for raw in stream:
            if not any(
                tag in raw
                for tag in (
                    b'"token_usage_record"',
                    b'"task_complete"',
                    b'"turn_context"',
                    b'"CommandExecution"',
                )
            ):
                continue
            try:
                event = json.loads(raw)
                item = event["payload"]
                if event["type"] == "turn_context":
                    active = item.get("model")
                    continue
                turn = item["turn_id"]
                if (
                    event["type"] == "token_usage_record"
                    and item["thread_id"] == thread
                ):
                    item["day"] = (
                        datetime.fromisoformat(
                            event["timestamp"].replace("Z", "+00:00")
                        )
                        .astimezone()
                        .date()
                        .isoformat()
                    )
                    records[turn].append(item)
                if event["type"] != "event_msg":
                    continue
                if item["type"] == "item_completed" and item["thread_id"] == thread:
                    info = receipt(item["item"], studio)
                    if info:
                        jobs[turn].append(info)
                if item["type"] != "task_complete":
                    continue
                entries = jobs.pop(turn, [])
                linked = [
                    (state, operation, tuple(catalog), profile)
                    for tid, state, operation, catalog, profile in links
                    if tid == turn
                ]
                if linked:
                    entries = linked
                rows = records.pop(turn, [])
                if (
                    not entries
                    or len({j[2] for j in entries}) != 1
                    or sum(j[0] == "delivered" for j in entries) > 1
                ):
                    continue
                state, operation, catalog, profile = entries[-1]
                if state == "delivered" and operation in samples:
                    continue
                pending[catalog].append(({j[0] for j in entries}, rows))
                if state != "delivered":
                    continue
                stages = pending.pop(catalog)
                kinds = set.union(*(s for s, _ in stages))
                if not kinds & {"planned", "draft"}:
                    continue
                groups = defaultdict(Counter)
                for _, calls in stages:
                    for key, counts in measured(calls).items():
                        groups[key].update(counts)
                samples[operation] = dict(
                    **profile,
                    run_id=operation,
                    rerender="planned" not in kinds,
                    completed=event["timestamp"],
                    turns=len(stages),
                    groups=[
                        dict(model=m, tier=t, day=day, **values)
                        for (m, t, day), values in sorted(groups.items())
                    ],
                )
            except (KeyError, ValueError, OSError, TypeError, AttributeError):
                continue
    return active, samples


def register(root, report, *, single=False):
    """Link a successful stage before returning the report, even with redirected stdout."""
    thread = os.environ.get("CODEX_THREAD_ID")
    path = session(thread)
    if not path or not report:
        return
    link = match_report(report.decode("utf8"), root / "installation/studio")
    if not link:
        return
    active = None
    with path.open("rb") as stream:
        for line in stream:
            if b'"turn_context"' not in line:
                continue
            event = json.loads(line)
            if event.get("type") == "turn_context":
                active = event["payload"].get("turn_id")
    if not active:
        return
    folder = private_dir(root / "budget-history", create=True)
    marker = folder / ("pending-" + thread)
    links = json.loads(read(marker, limit=2**20)) if marker.is_file() else []
    entry = [active, link[0], link[1], list(link[2]), link[3]]
    if entry not in links:
        if single and link[0] == "delivered":
            links.append([active, "planned", *entry[2:]])
        links.append(entry)
        atomic(marker, json.dumps(links).encode())


def retire(root):
    """Retire synced session pointers only after the database projection is durable."""
    folder = root / "budget-history"
    synced = {
        s["run_id"]
        for s in json.loads(read(folder / "projection.json", limit=16 * 1024**2))
    }
    for path in folder.glob("pending-*"):
        links = json.loads(read(path, limit=2**20))
        if links and links[-1][1] == "delivered" and links[-1][2] in synced:
            path.unlink()


def project_sessions():
    """Explicit backfill only. Restrict older sessions to this source checkout."""
    home = (
        Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        .expanduser()
        .resolve()
    )
    checkout = Path(__file__).resolve().parents[2]
    for pattern in (
        "sessions/????/??/??/rollout-*.jsonl",
        "archived_sessions/rollout-*.jsonl",
    ):
        for path in home.glob(pattern):
            try:
                if (
                    path.resolve() != path
                    or not path.is_file()
                    or path.stat().st_uid != os.getuid()
                ):
                    continue
                with path.open("rb") as stream:
                    header = json.loads(stream.readline(1024**2))
                if header["type"] == "session_meta" and header["payload"].get(
                    "cwd"
                ) == str(checkout):
                    yield header["payload"]["id"]
            except (KeyError, ValueError, OSError, TypeError):
                continue


def history(root, *, backfill=False):
    """Use a private projection of SQL history for service-free quote previews."""
    folder = root / "budget-history"
    active = os.environ.get("CODEX_THREAD_ID")
    model = None
    samples = {}
    if folder.exists():
        private_dir(folder)
        cache = folder / "projection.json"
        if cache.exists():
            samples = {
                s["run_id"]: s for s in json.loads(read(cache, limit=16 * 1024**2))
            }
    threads = {p.name[8:] for p in folder.glob("pending-*")}
    if backfill:
        threads.update(project_sessions())
    if active:
        threads.add(active)
    new = {}
    for thread in sorted(threads):
        path = session(thread)
        if not path:
            continue
        marker = folder / ("pending-" + thread)
        links = json.loads(read(marker, limit=2**20)) if marker.is_file() else []
        current, rows = scan(path, thread, root / "installation/studio", links)
        if active == thread:
            model = current
        for operation, sample in rows.items():
            if operation not in samples and (
                operation not in new
                or sample["completed"] < new[operation]["completed"]
            ):
                new[operation] = sample
    samples.update(new)
    return (
        model,
        sorted(samples.values(), key=lambda s: s["completed"]),
        list(new.values()),
    )
