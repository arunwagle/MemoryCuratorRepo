"""Pure preflight arithmetic. These records cannot authorize or invoke a provider."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Units:
    """Aggregate units per attempt. Only validated prior evidence may be deducted."""

    kind: str
    low: int
    high: int
    maximum: int
    reused: int = 0


@dataclass(frozen=True)
class Work:
    stage: str
    capability: str
    minimum_quality: int
    units: tuple[Units, ...]
    retries: int = 0
    revisions: int = 0


@dataclass(frozen=True)
class Offer:
    capability: str
    model: str
    quality: int
    # Exact integer billionths of a US dollar per billable unit.
    rates: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class PriceCard:
    provider: str
    version: str
    valid_from: int
    expires: int
    offers: tuple[Offer, ...]


@dataclass(frozen=True)
class Line:
    stage: str
    model: str
    low: int
    high: int
    maximum: int
    avoided: int


@dataclass(frozen=True)
class Preview:
    scope_sha256: str
    provider: str
    pricing_version: str
    expires: int
    lines: tuple[Line, ...]
    low: int
    high: int
    maximum: int

    def review(self, proposed_ceiling: int | None = None):
        """Produce presentation data only. Always round displayed cents upward."""
        if proposed_ceiling is not None and _count(proposed_ceiling) % 10_000_000:
            raise ValueError("ceiling_requires_whole_cents")

        def usd(n):
            cents = (n + 9_999_999) // 10_000_000
            return f"${cents // 100}.{cents % 100:02d}"

        return {
            "scope": self.scope_sha256,
            "pricing_version": self.pricing_version,
            "provider": self.provider,
            "expires": self.expires,
            "estimated_usd": [usd(self.low), usd(self.high)],
            "bounded_usd": usd(self.maximum),
            "proposed_ceiling_usd": None
            if proposed_ceiling is None
            else usd(proposed_ceiling),
            "proposal_covers_bound": proposed_ceiling is not None
            and proposed_ceiling >= self.maximum,
            "paid_execution_enabled": False,
            "stages": [
                {
                    "stage": x.stage,
                    "model": x.model,
                    "estimated_usd": [usd(x.low), usd(x.high)],
                    "bounded_usd": usd(x.maximum),
                    "avoided_high_usd": usd(x.avoided),
                }
                for x in self.lines
            ],
        }


def _count(n):
    if type(n) is not int or n < 0 or n >= 2**63:
        raise ValueError("invalid_cost_quantity")
    return n


def _label(v):
    if not isinstance(v, str) or not re.fullmatch("[A-Za-z0-9._-]{1,128}", v):
        raise ValueError("invalid_cost_identifier")
    return v


def _quality(n):
    if _count(n) > 100:
        raise ValueError("invalid_quality")
    return n


def _line(work: Work, offers: tuple[Offer, ...], permitted: frozenset[str]):
    _label(work.stage)
    _label(work.capability)
    _quality(work.minimum_quality)
    attempts = (1 + _count(work.retries)) * (1 + _count(work.revisions))
    kinds = set()
    for u in work.units:
        if _label(u.kind) in kinds or not _count(u.reused) <= _count(u.low) <= _count(
            u.high
        ) <= _count(u.maximum):
            raise ValueError("invalid_usage_range")
        kinds.add(u.kind)
    if not kinds:
        raise ValueError("unbounded_usage")
    candidates = []
    for offer in offers:
        if offer.capability != work.capability or offer.model not in permitted:
            continue
        if _quality(offer.quality) < work.minimum_quality:
            continue
        rates = dict(offer.rates)
        if len(rates) != len(offer.rates) or set(rates) != kinds:
            continue
        low = high = maximum = avoided = 0
        for u in work.units:
            rate = _count(rates[u.kind])
            if not rate:
                raise ValueError("unpriced_unit")
            low += (u.low - u.reused) * rate
            high += (u.high - u.reused) * rate
            maximum += (u.maximum - u.reused) * rate
            avoided += u.reused * rate
        candidates.append(
            Line(
                work.stage,
                _label(offer.model),
                low,
                high * attempts,
                maximum * attempts,
                avoided * attempts,
            )
        )
    if not candidates:
        raise ValueError("no_eligible_price")
    return min(candidates, key=lambda x: (x.maximum, x.high, x.model))


def estimate(
    *,
    scope: str,
    work: tuple[Work, ...],
    card: PriceCard,
    provider: str,
    permitted: frozenset[str],
    expected_stages: frozenset[str],
    now: int,
) -> Preview:
    """Quote one explicitly selected provider. Missing bounds or rates block a quote.

    The caller supplies a trusted scope digest binding the production plan, policy
    and classified inputs. The clock and catalog come from trusted local code.
    """
    if not isinstance(scope, str) or not re.fullmatch("[0-9a-f]{64}", scope):
        raise ValueError("invalid_scope")
    if not _count(card.valid_from) <= _count(now) < _count(card.expires):
        raise ValueError("stale_pricing")
    if _label(provider) != card.provider:
        raise ValueError("provider_mismatch")
    _label(card.version)
    if (
        not work
        or len(expected_stages) != len(work)
        or {w.stage for w in work} != expected_stages
    ):
        raise ValueError("missing_or_duplicate_stage")
    if not isinstance(permitted, frozenset) or not permitted:
        raise ValueError("missing_model_policy")
    if len({(o.capability, o.model) for o in card.offers}) != len(card.offers):
        raise ValueError("ambiguous_price")
    lines = tuple(_line(w, card.offers, permitted) for w in work)
    payload = {
        "schema": 1,
        "scope": scope,
        "work": [asdict(w) for w in work],
        "card": asdict(card),
        "permitted": sorted(permitted),
    }
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return Preview(
        fingerprint,
        provider,
        card.version,
        card.expires,
        lines,
        sum(x.low for x in lines),
        sum(x.high for x in lines),
        sum(x.maximum for x in lines),
    )
