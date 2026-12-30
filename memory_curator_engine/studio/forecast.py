"""Offline, whole-production forecasts for assistant-guided Studio work."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from ..common.media import PHOTO_EXTENSIONS, inputs
from ..intent import ALBUM_FILES, PRODUCTS
from .run_budget import CENT, DEFAULT_RUN_CENTS
from .token_cost import RATES, count, estimate, price_groups, usd

REFERENCE = "gpt-6.3-astra"
PRICING = "https://developers.openai.com/api/docs/pricing"
# Heuristic allowances, not measured token usage. Each product adds editorial
# and final review work. Inventory and contact-sheet inspection are shared.
# Per product: fixed input, fixed output, evidence input/item, notes output/item.
WORK = {
    "albums": (14000, 3000, 24, 3),
    "slideshows": (16000, 3500, 32, 4),
    "capsule": (10000, 2000, 12, 2),
    "reels": (24000, 6000, 120, 10),
    "timeline": (22000, 5000, 80, 8),
    "documentary": (36000, 8000, 160, 14),
}


def inventory(folder, product):
    root = Path(folder).expanduser().resolve(strict=True)
    if (
        root in (Path.home(), Path(root.anchor))
        or (root / "memory_curator_engine/cli.py").is_file()
    ):
        raise ValueError("invalid_collection")
    scope = hashlib.sha256(str(root).encode())
    photos = videos = 0
    for path in inputs(root):
        photo = path.suffix.lower() in PHOTO_EXTENSIONS
        if product not in (None, "capsule") and photo != (
            product in ("albums", "slideshows")
        ):
            continue
        info = path.stat()
        scope.update(
            json.dumps(
                [str(path.relative_to(root)), info.st_size, info.st_mtime_ns]
            ).encode()
        )
        if photo:
            photos += 1
        else:
            videos += 1
    if not photos + videos:
        raise ValueError("no_matching_media")
    return photos, videos, scope.hexdigest()


def workload(photos, videos, product, focused):
    # Count context, tool output and review of compact previews, never raw
    # video frames as model calls. Local codecs and classifiers are offline.
    yield "planning", 18000, 2500
    yield (
        "source review",
        8000 + photos * 80 + videos * 320,
        1000 + photos * 2 + videos * 8,
    )
    for name in [product] if product else PRODUCTS:
        size = (
            photos
            if name in ("albums", "slideshows")
            else photos + videos
            if name == "capsule"
            else videos
        )
        if not size:
            continue
        base, answer, per_item, notes = WORK[name]
        if focused and name == "reels":
            # One edit still needs a search across the entire source set.
            base, answer, per_item, notes = 16000, 4000, 60, 5
        yield name, base + size * per_item, answer + size * notes
    yield "final checks and delivery", 14000, 2000


DESCRIPTIONS = {
    "planning": "Interpret the request, inventory media and plan the work",
    "source review": "Inspect previews, action, speech cues and candidate moments",
    "reels": "Choose shots, plan the story, framing, captions and soundtrack",
    "documentary": "Structure chapters, dialogue, music and pacing",
    "timeline": "Arrange events in order and check continuity",
    "albums": "Select photos, arrange pages and review captions",
    "slideshows": "Plan image order, timing and transitions",
    "capsule": "Organize memories and check search coverage",
    "final checks and delivery": "Review picture, sound, completeness and export checks",
}


def calibrate(base, upper, samples, profile, cap, other):
    """Blend recent whole-job counters with two prior jobs of heuristic weight."""
    calls = base["requests"]
    models = {r["model"] for r in calls}

    def similar(row):
        return (
            all(row[k] == profile[k] for k in ("scope", "focused", "rerender"))
            and all(
                3 * profile[k] <= 4 * row[k] <= 5 * profile[k]
                for k in ("photos", "videos")
            )
            and {g["model"] for g in row["groups"]} == models
        )

    matches = [s for s in samples if similar(s)][-20:]
    if not matches:
        return base, upper, 0
    weights = Counter()
    for r in calls:
        weights[r["model"]] += r["cost_nano_usd"]
    historical = defaultdict(Counter)
    for row in matches:
        for g in row["groups"]:
            historical[g["model"], g["tier"]].update(
                {k: g[k] for k in ("input", "cached_input", "output")}
            )

    # The host exposes turn totals, not editorial stage attribution. Apportion
    # measured work by the original stage weights within each model.
    def blend(numerator, denominator):
        groups = []
        labels = []
        for r in calls:
            model = r["model"]
            weight = weights[model]
            for tier in (0, 1):
                group = historical.get((model, tier), {})
                if tier and not group:
                    continue
                counts = []
                for key, item in r["items"].items():
                    prior = 0 if tier else 2 * item["tokens"] * weight
                    n = numerator * (prior + group.get(key, 0) * r["cost_nano_usd"])
                    d = denominator * weight * (2 + len(matches))
                    counts.append((n + d - 1) // d)
                fresh, cached, out = counts
                groups.append(
                    (
                        model,
                        fresh + cached,
                        cached,
                        out,
                        tier,
                        "calibrated stage allocation",
                    )
                )
                labels.append(r["stage"])
        quote = price_groups(groups, cap, other)
        for line, label in zip(quote["requests"], labels):
            line["stage"] = label
        return quote

    expected = blend(1, 1)
    guarded = blend(3, 2)
    return (
        expected,
        max(upper, guarded, key=lambda q: q["tokens_nano_usd"]),
        len(matches),
    )


def forecast(
    folder,
    *,
    product=None,
    request=None,
    reel=None,
    model=None,
    review_model=None,
    budget_cents=DEFAULT_RUN_CENTS,
    other_api_cents=0,
    revisions=0,
    samples=(),
    host_model=None,
    rerender=False,
):
    """A repeatable full-run estimate. Rechecking a stage does not add a new job."""
    if product is not None and product not in WORK:
        raise ValueError("unsupported_product")
    if any(m is not None and m not in RATES for m in (model, review_model)):
        raise ValueError("unsupported_pricing")
    if count(revisions) > 100 or count(other_api_cents) >= 2**63 // CENT:
        raise ValueError("invalid_quantity")
    count(budget_cents)
    cap = min(budget_cents, DEFAULT_RUN_CENTS)
    photos, videos, scope = inventory(folder, product)
    focused = reel is not None or bool(
        request and product == "reels" and "topic" in request
    )
    stages = list(workload(photos, videos, product, focused))
    # A revision reuses the inventory. Include edit work and quality review.
    if revisions:
        stages.extend(stages[2:] * revisions)
    pricing_model = model or host_model or REFERENCE

    def price(stages):
        calls = []
        labels = []
        for name, incoming, outgoing in stages:
            # Model a set of bounded review batches. Each additional batch
            # repeats 8k tokens of instructions and conversation context.
            batches = max((incoming + 95999) // 96000, (outgoing + 7999) // 8000)
            selected = pricing_model
            if review_model and name in ("source review", "final checks and delivery"):
                selected = review_model
            for i in range(batches):
                usage = {
                    "input_tokens": incoming // batches
                    + (i < incoming % batches)
                    + (8000 if i else 0),
                    "output_tokens": outgoing // batches + (i < outgoing % batches),
                }
                calls.append({"model": selected, "usage": usage})
                labels.append(name)
        quote = estimate(
            {
                "requests": calls,
                "budget_cents": cap,
                "other_api_nano_usd": other_api_cents * CENT,
            }
        )
        for line, label in zip(quote["requests"], labels):
            line.update(stage=label, basis="projected allowance")
        return quote

    expected = price(stages)
    # Reserve another half of assistant work for longer context and retries.
    upper = price([(n, (3 * i + 1) // 2, (3 * o + 1) // 2) for n, i, o in stages])
    profile = {
        "scope": product or "all",
        "focused": focused,
        "rerender": rerender,
        "photos": photos,
        "videos": videos,
    }
    expected, upper, matched = calibrate(
        expected,
        upper,
        samples if not revisions else (),
        profile,
        cap,
        other_api_cents * CENT,
    )
    breakdown = {}
    explanations = {}
    model_lines = {}

    for call in expected["requests"]:
        stage = call["stage"]
        if stage == "albums" and request and request.get("edition"):
            stage = ALBUM_FILES[request["edition"]]
        explanations[stage] = DESCRIPTIONS[call["stage"]]
        key = (call["model"], call["context"])
        row = model_lines.setdefault(
            key,
            {
                "model": key[0],
                "context": key[1],
                "stages": [],
                "cost_nano_usd": 0,
                "rates_usd_per_million": {
                    k: v["usd_per_million"] for k, v in call["items"].items()
                },
                "tokens": Counter(),
            },
        )
        if stage not in row["stages"]:
            row["stages"].append(stage)
        row["cost_nano_usd"] += call["cost_nano_usd"]
        row["cost_usd"] = usd(row["cost_nano_usd"])
        row["tokens"].update({k: v["tokens"] for k, v in call["items"].items()})
        breakdown[stage] = breakdown.get(stage, 0) + call["cost_nano_usd"]
    result = {
        "models": list(model_lines.values()),
        "stage_descriptions": explanations,
        "rerender": rerender,
        "calibration": {
            "matching_runs": matched,
            "prior_weight": 2,
            "basis": "completed Codex turns" if matched else "workload assumptions",
        },
        "stage_estimates_usd": {
            stage: usd(amount) for stage, amount in breakdown.items()
        },
        "version": "assistant-workload-v2",
        "pricing_source": PRICING,
        "rates_checked_utc": "2026-12-30",
        "review_model": review_model or pricing_model,
        "scope": product or "all",
        "focused_reel": focused,
        "pricing_model": pricing_model,
        "model_basis": "specified"
        if model
        else "observed Codex session model"
        if host_model
        else "reference only, host model unverified",
        "photos": photos,
        "videos": videos,
        "additional_edits": revisions,
        "expected": expected,
        "planning_upper": upper,
        "budget_cents": cap,
        "minimum_total_cents": upper["minimum_total_cents"],
        "remaining_cents": upper["remaining_cents"],
        "shortfall_cents": upper["shortfall_cents"],
        "decision": upper["decision"],
        "paid_execution_enabled": False,
    }
    # Bind confirmation to this collection, requested scope, rates and work.
    # The amount approved is exactly the displayed ceiling. Changing the
    # budget alone must not silently authorize an increase above the default.
    if budget_cents > DEFAULT_RUN_CENTS:
        result["decision"] = "approve_increase_or_abort"
    result["approval_cents"] = max(upper["minimum_total_cents"], budget_cents)
    result["shortfall_cents"] = max(0, result["approval_cents"] - cap)
    result["quote_id"] = hashlib.sha256(
        json.dumps([scope, product, request, reel, result], sort_keys=True).encode()
    ).hexdigest()
    return result


def decision(report, approval):
    if approval is not None:
        if (
            approval != report["quote_id"]
            or report["decision"] != "approve_increase_or_abort"
        ):
            raise ValueError("quote_changed")
        return "approved_increase"
    return report["decision"]


def summary(report, status):
    expected, upper = report["expected"], report["planning_upper"]

    def money(cents):
        return usd(cents * CENT)

    cap = (
        report["approval_cents"]
        if status == "approved_increase"
        else min(report["budget_cents"], DEFAULT_RUN_CENTS)
    )
    matched = report["calibration"]["matching_runs"]
    lines = [
        f"Whole-run estimate {money(expected['minimum_total_cents'])} | planning allowance {money(upper['minimum_total_cents'])} | approved budget {money(cap)}",
        f"Standard API equivalent ({report['model_basis']}). Actual host billing is separate.",
        f"Projected {expected['input_tokens']:,} input and {expected['output_tokens']:,} output tokens.",
    ]
    lines.append(
        f"Calibrated from {matched} comparable completed runs. Stage costs are allocations of whole-turn estimates."
        if matched
        else "Workload assumptions only. No matching history or cache discounts applied."
    )
    for row in report["models"]:
        rates = row["rates_usd_per_million"]
        tokens = row["tokens"]
        lines.extend(
            [
                f"  {row['model']} ({row['context']} context) {row['cost_usd']} for {', '.join(row['stages'])}",
                f"  Fresh input {tokens['input']:,} at {rates['input']}, cached input {tokens['cached_input']:,} at {rates['cached_input']}, output {tokens['output']:,} at {rates['output']} per million tokens",
            ]
        )
    lines.append(
        f"Assistant {expected['tokens_usd']} | additional API allowance {expected['other_api_usd']} | local processing has no API fee."
    )
    lines.extend(
        f"  {stage}  {amount}  {report['stage_descriptions'][stage]}"
        for stage, amount in report["stage_estimates_usd"].items()
    )
    if status == "approve_increase_or_abort":
        lines.append(
            f"Paused. Increase by {money(report['approval_cents'] - cap)} to {money(report['approval_cents'])} or abort? Only after approval repeat with --approve-quote {report['quote_id']}"
        )
    else:
        lines.append(
            f"Remaining after planning allowance {money(cap - upper['minimum_total_cents'])}. No paid calls authorized."
        )
    return "\n".join(lines)


OPTIONS = {
    "review_model": (str, "Separate model for source inspection and final checks"),
    "pricing_model": (str, "Standard API model for assistant cost projections"),
    "budget_cents": (int, "Whole-production budget in cents (default 1000)"),
    "other_api_cents": (
        int,
        "Combined additional API allowance, including prior reservations once",
    ),
    "extra_edits": (int, "Additional edit and review passes in this production"),
    "approve_quote": (
        str,
        "Confirm a specific increased production allowance after user approval",
    ),
}


def add_options(parser):
    parser.add_argument(
        "--rerender",
        action="store_true",
        help="Use history for edits of an already reviewed production",
    )
    parser.add_argument(
        "--quote-only",
        action="store_true",
        help="Estimate the full job offline and exit before setup",
    )
    for key, (kind, help_text) in OPTIONS.items():
        parser.add_argument("--" + key.replace("_", "-"), type=kind, help=help_text)


def options(args):
    if getattr(args, "rerender", False):
        yield "--rerender"
    if getattr(args, "quote_only", False):
        yield "--quote-only"
    for key in OPTIONS:
        value = getattr(args, key, None)
        if value is not None:
            yield "--" + key.replace("_", "-") + "=" + str(value)


def has_options(args):
    return any(options(args))
