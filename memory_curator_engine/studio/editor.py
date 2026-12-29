"""Bounded proposal tools. Untrusted observations cannot select executables."""

from dataclasses import asdict, dataclass
from typing import Protocol

from .storage import Hold, digest


@dataclass(frozen=True)
class Evidence:
    key: str
    day: str
    start: float
    end: float
    source: str


@dataclass(frozen=True)
class Proposal:
    beats: tuple[str, ...]
    rationale: str


@dataclass(frozen=True)
class Plan:
    catalog: str
    policy: str
    model: str
    first_cut: bool
    alternatives: tuple[Proposal, ...]


class Specialist(Protocol):
    version: str

    def suggest(self, catalog: tuple[Evidence, ...]) -> tuple[Proposal, ...]: ...


class ExecutiveProducer:
    def direct(self, folder, product, data, tracks=(), *, preferences=None, blocked=()):
        """Dispatch only local specialist tools, leaving final approval to the editor."""
        from collections import defaultdict

        from .contracts import write
        from .critics import review
        from .direction import direct

        seconds = defaultdict(float)
        for src in data["sources"].values():
            if product == "reels" or src.get("widescreen", True):
                seconds[src["day"]] += src["duration"]
        if not seconds or min(seconds.values()) < 400 or sum(seconds.values()) < 900:
            return None
        from ..operations.postgres_identity import atomic
        from .contracts import order

        paths = {
            "documentary": [folder / "documentaries.json"],
            "timeline": [folder / "timeline/edit.json"],
            "reels": [folder / "stories.json", *folder.glob("reels/*/edit.json")],
        }[product]
        if any(p.resolve() != p for p in paths):
            raise Hold("unsafe_plan")
        originals = {p: p.read_bytes() for p in paths}

        # A single coordinator owns retries. Renderers and proposal tools cannot
        # reset this counter, alter policy, approve a revision or initiate egress.
        history = []
        from .policy import Limits

        for revision in range(Limits().revisions):
            if revision:
                for p, content in originals.items():
                    atomic(p, content)
            direct(
                folder,
                product,
                tracks,
                blocked=blocked,
                revision=revision,
                preferences=preferences,
            )
            selection = digest(order(folder, product))
            if any(h["selection"] == selection for h in history):
                raise Hold("unchanged_revision")
            try:
                decision = review(folder, product)
            except Hold as exc:
                if str(exc) not in {"repeated_scene", "insufficient_scene_variety"}:
                    raise
                history.append({"selection": selection, "reason": str(exc)})
                write(folder / "editorial-checks.json", {"history": history})
            else:
                write(
                    folder / "editorial-checks.json",
                    {"history": history, "accepted_for_review": decision},
                )
                return decision
        raise Hold("revision_budget_exhausted")

    def propose(self, items, tool: Specialist | None = None):
        catalog = tuple(items)
        refs = {e.key: e for e in catalog}
        if (
            not refs
            or len(refs) != len(catalog)
            or any(not 0 <= e.start < e.end or not e.source for e in catalog)
        ):
            raise Hold("invalid_evidence")
        if tool:
            try:
                ideas = tool.suggest(catalog)
            except (TimeoutError, ConnectionError):
                tool = None
        if not tool:
            ordered = tuple(refs)
            ideas = (Proposal(ordered, "Chronological first cut"),)
            if len(ordered) > 1:
                ideas += (
                    Proposal(
                        (ordered[-1], *ordered[:-1]), "Open on the last recorded moment"
                    ),
                )
        if (
            not isinstance(ideas, tuple)
            or not 1 <= len(ideas) <= 3
            or len({i.beats for i in ideas}) != len(ideas)
        ):
            raise Hold("invalid_alternatives")
        for idea in ideas:
            if (
                not idea.beats
                or len(set(idea.beats)) != len(idea.beats)
                or not set(idea.beats) <= refs.keys()
                or not 0 < len(idea.rationale) <= 512
            ):
                raise Hold("ungrounded_story")
        return Plan(
            digest([asdict(e) for e in catalog]),
            "editor-v1",
            tool.version if tool else "chronology-v1",
            not tool,
            ideas,
        )

    def compile(self, catalog, plan, index=0):
        if digest([asdict(e) for e in catalog]) != plan.catalog or not 0 <= index < len(
            plan.alternatives
        ):
            raise Hold("stale_catalog")
        refs = {e.key: e for e in catalog}
        return tuple(refs[key] for key in plan.alternatives[index].beats)


def inspect_legacy(folder):
    """Read-only import inventory. Never import secrets or infer approval."""
    from ..discovery.index import fingerprint

    if folder.resolve() != folder or not folder.is_dir():
        raise Hold("unsafe_workspace")
    inventory = {}
    for pattern in (
        "feedback.json",
        "stories.json",
        "albums/book.json",
        "documentaries.json",
        "timeline/edit.json",
        "reels/*/edit.json",
        "review-draft.json",
        "review-decisions.json",
        "memories.json",
    ):
        for file in folder.glob(pattern):
            if file.resolve() != file or not file.is_file():
                raise Hold("unsafe_workspace")
            inventory[file.relative_to(folder).as_posix()] = fingerprint(file)
    return inventory
