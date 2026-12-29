"""A single cross-day story. Candidate retrieval never authorizes a cut."""

from ..discovery import pilot
from ..operations.postgres_identity import Hold
from .contracts import load, write
from .framing import resolve


def initialize(folder):
    first = folder / "reels/01/edit.json"
    first.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    title = "Trip highlights"
    write(
        first,
        {
            "title": title,
            "label": "",
            "font": pilot.best_font(),
            "shots": {},
        },
    )
    write(
        folder / "stories.json",
        {
            "ranked": [
                {
                    "title": title,
                    "theme": load(folder / "request.json")["topic"],
                    "beats": [],
                }
            ]
        },
    )


def validate(folder, *, compile_edit=False):
    """Confirm one reviewed recipe and account for every source, even nonmatches."""
    from .direction import PROFILES

    proposal = load(folder / "story-proposal.json")
    catalog = load(folder / "evidence-catalog.json")
    data = load(folder / "knowledge.json")
    moments = catalog["moments"]
    sources = {
        s["sha256"]
        for s in catalog["assets"].values()
        if s["kind"] == "video" and s["status"] == "candidate"
    }
    reviewed = proposal.get("reviewed_sources")
    if (
        proposal.get("mode") != "reviewed"
        or not isinstance(reviewed, dict)
        or set(reviewed) != sources
    ):
        raise Hold("scenario_review_required")
    confirmed = []
    for key, ids in reviewed.items():
        if not isinstance(ids, list) or any(
            not isinstance(mid, str) or mid not in moments or moments[mid]["key"] != key
            for mid in ids
        ):
            raise Hold("invalid_scenario_match")
        confirmed.extend(ids)
    if not confirmed:
        raise Hold("no_confirmed_matches")
    wanted = set(confirmed)
    if len(confirmed) != len(wanted) or set(proposal.get("observations", {})) != wanted:
        raise Hold("scenario_evidence_required")
    recipes = list(folder.glob("reels/*/edit.json"))
    if recipes != [folder / "reels/01/edit.json"]:
        raise Hold("invalid_scenario_recipe")
    edit = load(recipes[0])
    stories = load(folder / "stories.json")["ranked"]
    if len(stories) != 1 or stories[0]["title"] != edit["title"] or "timeline" in edit:
        raise Hold("invalid_scenario_recipe")
    beats = [b[0] for b in stories[0]["beats"]]
    if (
        set(beats) != wanted
        or len(beats) != len(wanted)
        or set(edit["shots"]) != wanted
        or any(
            len(o["beats"]) != len(wanted) or set(o["beats"]) != wanted
            for o in proposal["alternatives"]
        )
    ):
        raise Hold("scenario_selection_mismatch")
    if any(
        set(shot) & {"panels", "ambience", "carry_audio", "speech_window"}
        for shot in edit["shots"].values()
    ):
        raise Hold("unreviewed_scenario_layer")
    framing = resolve(
        folder,
        edit,
        data,
        load(folder / "selection.json")["sources"],
        beats,
        load(folder / "request.json"),
    )
    try:
        shots = pilot.plan(data, stories[0], edit)
    except ValueError as exc:
        raise Hold("invalid_scenario_cut") from exc
    duration = sum(s["frames"] for s in shots) / pilot.FPS
    if duration > PROFILES["reels"].maximum:
        raise Hold("scenario_too_long")
    if compile_edit:
        # Resolve only in the review snapshot, before the recipe is fingerprinted.
        write(recipes[0], edit)
    return {
        "shots": len(beats),
        "sources": len(sources),
        "seconds": duration,
        **framing,
    }
