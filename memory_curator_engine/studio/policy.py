"""Private control plane. No text from media can change a capability."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from uuid import uuid5

from ..operations.postgres_identity import Hold
from .storage import digest

VERSION = "studio-controls-2"
ACTIONS = {
    "plan": ("observe", "propose"),
    "prepare": ("render", "evaluate"),
    "deliver": ("copy_private",),
}
DEFAULT = {"landscape": 0, "people": 0, "dialogue": 0, "audience": "private"}
KEY = "studio-preferences-v1"


def validate(values):
    if type(values) is not dict or set(values) - set(DEFAULT):
        raise Hold("invalid_preferences")
    for k, v in values.items():
        if k == "audience":
            if v not in ("private", "family"):
                raise Hold("invalid_preferences")
        elif type(v) is not int or not -2 <= v <= 2:
            raise Hold("invalid_preferences")
    return values


def preferences(store, experience, request=None):
    """Only explicit trusted feedback. A null replacement deletes one scope."""
    shared = uuid5(store.tenant, KEY)
    ids = {"studio": shared, "collection": experience}
    if isinstance(request, dict) and set(request) == {"feedback"}:
        # One replaceable example per collection, explicitly opted in.
        example = request["feedback"]
        if example is not None and ("audience" in validate(example) or not example):
            raise Hold("invalid_preferences")
        store.preference(experience, "editor-example-v1", example)
    elif request:
        if (
            not isinstance(request, dict)
            or set(request) != {"scope", "replace"}
            or not isinstance(request["scope"], str)
            or request["scope"] not in ids
        ):
            raise Hold("invalid_preferences")
        value = request["replace"]
        if value is not None:
            validate(value)
        store.preference(ids[request["scope"]], KEY, value)
    values = {k: validate(store.preference(v, KEY) or {}) for k, v in ids.items()}
    examples = store.examples()
    learned = {}
    for key in ("landscape", "people", "dialogue"):
        votes = [validate(v)[key] for v in examples if key in v]
        if len(votes) >= 2 and (all(v > 0 for v in votes) or all(v < 0 for v in votes)):
            learned[key] = 1 if votes[0] > 0 else -1
    effective = DEFAULT | learned | values["studio"] | values["collection"]
    if values["studio"].get("audience") == "family":
        effective["audience"] = "family"
    return {**values, "learned": learned, "effective": effective, "version": VERSION}


@dataclass(frozen=True)
class Limits:
    nano_usd: int = 0
    tokens: int = 0
    seconds: int = 5400
    revisions: int = 3
    reel_revisions: int = 7
    workers: int = 2

    def __post_init__(self):
        if any(type(v) is not int or v < 0 for v in asdict(self).values()):
            raise Hold("budget_exceeded")

    def restrict(self, **changes):
        current = asdict(self)
        if any(
            k not in current or type(v) is not int or not 0 <= v <= current[k]
            for k, v in changes.items()
        ):
            raise Hold("budget_exceeded")
        return replace(self, **changes)


def authorize(store, operation, stage, product, scope, profile):
    if (
        stage not in ACTIONS
        or not isinstance(scope, Mapping)
        or scope.get("stage") != "bound"
        or not isinstance(scope.get("payload"), dict)
        or not isinstance(scope["payload"].get("products"), list)
        or product
        not in ("timeline", "reels", "albums", "capsule", "documentary", "slideshows")
        or profile.get("version") != VERSION
        or product not in scope["payload"]["products"]
        or scope["payload"].get("controls") != digest(profile)
    ):
        raise Hold("scope_denied")
    check_audience(validate(profile["effective"]), product)
    decision = {
        "version": VERSION,
        "controls": digest(profile),
        "capabilities": list(ACTIONS[stage]),
        "limits": asdict(Limits()),
        "publication": False,
        "network": False,
    }
    stream = "grant-" + stage + "-" + product
    # Preserve the exact grant fingerprint when replaying a pre-upgrade stage.
    previous = store.latest(operation, stream)
    if previous:
        old_limits = previous["payload"]["limits"]
        if "reel_revisions" not in old_limits:
            decision["limits"].pop("reel_revisions")
        elif old_limits["reel_revisions"] in (5, 6):
            decision["limits"]["reel_revisions"] = old_limits["reel_revisions"]
    store.append(operation, stream, 1, "authorized", decision)
    return decision


def check_audience(profile, product):
    # The capsule includes private speech and metadata. Family video policy does
    # not establish permission for an archive or an album.
    if profile["audience"] == "family" and product not in ("timeline", "reels"):
        raise Hold("audience_requires_review")
