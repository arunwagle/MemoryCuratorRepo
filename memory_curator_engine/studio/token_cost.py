"""Offline standard-tier text token estimates. No inference, account access or grants."""

import json
import sys

from .run_budget import CENT, DEFAULT_RUN_CENTS

# Nano-USD/token, in order: fresh input, cached input, output.
# https://developers.openai.com/api/docs/pricing (Standard, short / long context)
RATES = {
    "gpt-6.3-astra": ((8000, 400, 40000), (16000, 800, 60000)),
    "gpt-6.2-sol": ((2000, 100, 10000), (4000, 200, 15000)),
    "gpt-6.1-terra": ((1000, 50, 5000), (2000, 100, 7500)),
    "gpt-6-luna": ((100, 10, 500), (200, 20, 750)),
    "gpt-5.4": ((2500, 250, 15000), (5000, 500, 22500)),
}


def count(value):
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError("invalid_quantity")
    return value


def usd(amount):
    return (
        f"${amount // 10**9}.{amount % 10**9:09d}".rstrip("0").rstrip(".")
        if amount % CENT
        else f"${amount // 10**9}.{amount // CENT % 100:02d}"
    )


def estimate(data):
    """Price individual requests before aggregating. Cached input is a subset."""
    requests = data["requests"]
    if not isinstance(requests, list) or not requests:
        raise ValueError("missing_usage")
    cap = count(data.get("budget_cents", DEFAULT_RUN_CENTS))
    other = count(data.get("other_api_nano_usd", 0))
    groups = []
    for request in requests:
        model = request["model"]
        if model not in RATES or request.get("service_tier", "default") not in (
            "default",
            "standard",
        ):
            raise ValueError("unsupported_pricing")
        if "input_text" in request:
            # Byte-level BPE can merge bytes. Budget one token per UTF-8 byte
            # for the supplied text only. Never credit speculative cache hits.
            if "usage" in request or not isinstance(request["input_text"], str):
                raise ValueError("ambiguous_input")
            usage = {
                "input_tokens": len(request["input_text"].encode("utf8")),
                "output_tokens": request["max_output_tokens"],
            }
            basis = "UTF-8 byte ceiling for supplied text plus output allowance"
        else:
            usage = request["usage"]
            basis = "supplied token counts"
        incoming = count(usage["input_tokens"])
        cached = count(usage.get("input_tokens_details", {}).get("cached_tokens", 0))
        output = count(usage["output_tokens"])
        if cached > incoming:
            raise ValueError("invalid_cached_input")
        groups.append((model, incoming, cached, output, incoming > 272000, basis))
    return price_groups(groups, cap, other)


def price_groups(groups, cap, other):
    """Price counts grouped by the original request tier, never by the sum of a run."""
    lines = []
    total = input_count = output_count = 0
    for model, incoming, cached, output, long, basis in groups:
        input_count += incoming
        output_count += output
        rates = RATES[model][int(long)]
        before = total
        costs = {}
        for name, tokens, rate in zip(
            ("input", "cached_input", "output"),
            (incoming - cached, cached, output),
            rates,
        ):
            costs[name] = {
                "tokens": tokens,
                "usd_per_million": usd(rate * 1000000),
                "cost": usd(tokens * rate),
            }
            total += tokens * rate
        lines.append(
            {
                "model": model,
                "basis": basis,
                "context": "long" if long else "short",
                "items": costs,
                "cost_nano_usd": total - before,
            }
        )
    combined = total + other
    needed = (combined + CENT - 1) // CENT
    return {
        "basis": "Standard API equivalent for supplied token counts, not an invoice",
        "requests": lines,
        "input_tokens": input_count,
        "output_tokens": output_count,
        "tokens_usd": usd(total),
        "tokens_nano_usd": total,
        "non_token_cap_cents": max(0, cap - (total + CENT - 1) // CENT),
        "remaining_cents": max(0, cap - needed),
        "other_api_usd": usd(other),
        "estimated_total_usd": usd(combined),
        "budget_usd": usd(cap * CENT),
        "minimum_total_cents": needed,
        "shortfall_cents": max(0, needed - cap),
        "decision": "within_estimate" if needed <= cap else "approve_increase_or_abort",
        "paid_execution_enabled": False,
    }


def main():
    try:
        data = sys.stdin.read(1048577)
        if len(data) > 1048576:
            raise ValueError("too_large")
        print(json.dumps(estimate(json.loads(data))))
        return 0
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        print(json.dumps({"decision": "cost_unknown", "paid_execution_enabled": False}))
        return 3
