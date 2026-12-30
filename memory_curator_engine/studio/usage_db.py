"""Tenant-local cost history. Only counters and Studio run identifiers enter SQL."""

import json
import os
import re
import sys
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import text

from ..operations.locking import coordinator
from ..operations.postgres import Postgres
from ..operations.postgres_identity import Hold, atomic, private_dir, read
from ..persistence.schema import prepare_application
from .forecast import PRICING
from .storage import Store, install
from .token_cost import RATES, count, usd

STREAM = "assistant-usage-v1"
KEYS = ("input", "cached_input", "output")


def save(store, samples):
    for sample in samples:
        key = UUID(sample["run_id"])
        if store.latest(key, STREAM):
            continue
        rows = [store.latest(key, product) for product in sample["products"]]
        if not rows or any(not r or r["stage"] != "delivered" for r in rows):
            continue
        priced = []
        for group in sample["groups"]:
            rates = RATES[group["model"]][group["tier"]]
            amount = sum(count(group[k]) * rate for k, rate in zip(KEYS, rates))
            priced.append({**group, "rates_nano_usd": rates, "cost_nano_usd": amount})
        store.append(
            key,
            STREAM,
            1,
            "measured",
            {**sample, "groups": priced, "pricing_source": PRICING},
        )


def deliveries(store):
    return store._run(
        lambda db: (
            db.execute(
                text("""
        SELECT d.production, max(d.recorded) AS delivered, array_agg(d.product ORDER BY d.product) AS products,
          u.payload AS usage, e.payload->>'number' AS edition
        FROM mc_studio.events d
        LEFT JOIN mc_studio.events u ON (u.tenant,u.production)=(d.tenant,d.production)
          AND u.product=:stream AND u.revision=1
        LEFT JOIN mc_studio.events e ON (e.tenant,e.production)=(d.tenant,d.production)
          AND e.stage='exported' AND e.product LIKE 'edition-%'
        WHERE d.stage='delivered' AND d.tenant=:tenant
        GROUP BY d.production,u.payload,e.payload->>'number'
        ORDER BY delivered DESC,d.production
    """),
                {"stream": STREAM, "tenant": store.tenant},
            )
            .mappings()
            .all()
        )
    )


def selector(question, today):
    q = question.casefold().strip(" ?.!")
    run = re.search(
        r"\b(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{8,32})\b",
        q,
    )
    if run:
        return "run", run[0].replace("-", "")
    edition = re.search(r"\bedition\s*#?0*(\d+)\b", q)
    if edition:
        return "edition", str(int(edition[1]))
    if re.search(r"\b(last|latest|most recent) (?:production|run|job)\b", q) or q in (
        "",
        "last",
        "latest",
    ):
        return "last", ""
    period = re.search(r"\b\d{4}-\d{2}(?:-\d{2})?\b", q)
    prefix = ""
    if period:
        prefix = period[0]
        date.fromisoformat(prefix + "-01" if len(prefix) == 7 else prefix)
    elif "yesterday" in q or "today" in q:
        prefix = (today - timedelta(days=int("yesterday" in q))).isoformat()
    elif "last month" in q or "this month" in q:
        prefix = (
            (today.replace(day=1) - timedelta(days=1)) if "last month" in q else today
        ).isoformat()[:7]
    if not prefix:
        import calendar

        for month, name in enumerate(calendar.month_name):
            if month and (
                match := re.search(r"\b" + name.casefold() + r"(?:\s+(\d{4}))?\b", q)
            ):
                year = (
                    int(match[1]) if match[1] else today.year - int(month > today.month)
                )
                prefix = f"{year:04d}-{month:02d}"
                break
    if "monthly" in q or "by month" in q or "per month" in q:
        return "monthly", prefix
    if "daily" in q or "by day" in q or "per day" in q or prefix:
        return "daily", prefix
    if q in ("all", "runs", "all runs", "history") or "all runs" in q:
        return "all", ""
    raise ValueError("ask_for_last_run_run_id_edition_date_daily_or_monthly")


def summarize(rows, question, today):
    mode, prefix = selector(question, today)
    if mode == "last":
        rows = rows[:1]
    elif mode in ("run", "edition"):
        rows = [
            r
            for r in rows
            if (
                r["production"].hex.startswith(prefix)
                if mode == "run"
                else r["edition"] == prefix
            )
        ]
        if len(rows) > 1:
            raise ValueError("ambiguous_run")
    periods = mode in ("daily", "monthly")
    details = []
    buckets = defaultdict(Counter)
    models = defaultdict(Counter)
    prices = defaultdict(Counter)
    missing = []
    for row in rows:
        run = row["production"].hex
        usage = row["usage"]
        day = row["delivered"].astimezone().date().isoformat()
        if not usage:
            if not periods or day.startswith(prefix):
                missing.append(run)
            continue
        total = 0
        included = False
        for g in usage["groups"]:
            if periods and not g["day"].startswith(prefix):
                continue
            included = True
            key = g["day"][: 7 if mode == "monthly" else 10]
            counts = {k: g[k] for k in KEYS + ("cost_nano_usd",)}
            models[g["model"]].update(counts)
            prices[g["model"], g["tier"], tuple(g["rates_nano_usd"])].update(counts)
            buckets[key].update(counts)
            total += g["cost_nano_usd"]
        if included:
            details.append(
                {
                    "run_id": run,
                    "edition": row["edition"],
                    "products": list(row["products"]),
                    "delivered": day,
                    "turns": usage["turns"],
                    "api_equivalent_usd": usd(total),
                    "models": sorted({g["model"] for g in usage["groups"]}),
                }
            )

    def amounts(groups):
        return {
            k: {**v, "api_equivalent_usd": usd(v["cost_nano_usd"])}
            for k, v in sorted(groups.items())
        }

    labels = {
        "input": "New instructions, tool results and other uncached context",
        "cached_input": "Previously processed context reused by the model",
        "output": "Generated text, tool calls and reasoning, counted once",
    }
    breakdown = []
    for (model, tier, rates), counts in prices.items():
        breakdown.append(
            {
                "model": model,
                "context": "long" if tier else "short",
                "items": {
                    k: {
                        "description": labels[k],
                        "tokens": counts[k],
                        "usd_per_million": usd(rate * 1000000),
                        "cost": usd(counts[k] * rate),
                    }
                    for k, rate in zip(KEYS, rates)
                },
            }
        )
    return {
        "breakdown": breakdown,
        "basis": "Measured whole Codex turns linked to completed Studio deliveries, including any accompanying edits or code work. Standard API equivalent only. External fees and account billing excluded.",
        "period_basis": "local date of each response",
        "query": mode,
        "filter": prefix or None,
        "coverage": {"measured_runs": len(details), "unmetered_runs": len(missing)},
        "api_equivalent_usd": usd(sum(v["cost_nano_usd"] for v in models.values()))
        if models
        else None,
        "models": amounts(models),
        "periods": amounts(buckets) if periods else {},
        "runs": details,
        "unmetered_run_ids": missing,
        "pricing_source": PRICING,
    }


def run():
    base = Path(sys.argv[1])
    state = private_dir(base / "state")
    journal = json.loads(read(state / "installation.json"))
    tenant = UUID(journal["installation_id"])
    manifest = read(state / "manifest.json", 2**21)
    if json.loads(manifest).get("profile") != "private-source-v1":
        raise Hold("wrong_profile")
    data = json.load(sys.stdin)
    if data["question"] is not None:
        selector(data["question"], date.today())
    with (
        coordinator(
            os.open(state / "installation.lock", os.O_RDWR | os.O_NOFOLLOW),
            os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW),
            tenant.hex,
            journal["revision"],
        ),
        ExitStack() as stack,
    ):
        pg = Postgres(base)
        stack.callback(
            lambda: (
                pg.stop_postgres() if (pg.data / "postmaster.pid").exists() else None
            )
        )
        runtime = prepare_application(pg, manifest)
        stack.callback(runtime.close)
        install(pg)
        store = Store(runtime, tenant)
        save(store, data["samples"])
        rows = deliveries(store)
        folder = private_dir(base.parent / "budget-history", create=True)
        atomic(
            folder / "projection.json",
            json.dumps([r["usage"] for r in rows if r["usage"]]).encode(),
        )
        if data["question"] is not None:
            print(json.dumps(summarize(rows, data["question"], date.today()), indent=2))


def main():
    try:
        run()
        return 0
    except (ValueError, Hold) as error:
        known = {
            "ambiguous_run",
            "ask_for_last_run_run_id_edition_date_daily_or_monthly",
        }
        print(
            json.dumps(
                {
                    "state": "held",
                    "reason": str(error)
                    if str(error) in known
                    else "invalid_usage_query_or_history",
                }
            )
        )
        return 3
