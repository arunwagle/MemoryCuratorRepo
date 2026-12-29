"""Resume an exact private render after reviewing individual lens warnings."""

import shutil
from pathlib import Path
from uuid import UUID

from .. import editorial
from ..discovery.index import fingerprint
from .contracts import load, write
from .storage import Hold

RECORD = "lens-review.json"


def verify(scan, decision, sha):
    if not isinstance(decision, dict) or decision.get("sha256") != sha:
        raise Hold("visual_review_required")
    findings = scan["findings"]
    # The only adjudicable class is an ambiguous lens alert. Borders,
    # persistent exposure errors and missing observations require repair.
    lens = {
        str(r["frame"]) for r in findings if r["reason"] == "possible lens obstruction"
    }
    if not lens or any(
        r["reason"] == "black borders"
        or (
            r["reason"] in {"low detail", "exposure"}
            and r.get("consecutive_frames", 0) >= 30
            and r["score"] > 0.9
        )
        for r in findings
    ):
        raise Hold("visual_repair_required")
    notes = decision.get("frames")
    if (
        not isinstance(notes, dict)
        or set(notes) != lens
        or any(
            not isinstance(note, str) or not 16 <= len(note.strip()) <= 500
            for note in notes.values()
        )
    ):
        raise Hold("visual_review_required")


def inspect(folder, path, scan):
    record = load(folder / RECORD)
    if not isinstance(record["editor"], str) or not record["editor"].strip():
        raise Hold("visual_review_required")
    decision = record["files"][str(path.relative_to(folder))]
    if decision["scan"] != fingerprint(path.parent / "sanitation/scan.json"):
        raise Hold("stale_visual_review")
    verify(scan, decision, fingerprint(path))


def restore(studio, key, product, folder):
    """Use only a sibling held on the same parent plan. No authority is copied."""
    from .coordinator import inventory

    if product not in {"timeline", "reels"}:
        raise Hold("invalid_scope")
    review = load(folder / RECORD)
    previous = UUID(review["operation"])
    left = studio.store.latest(previous, product)
    right = studio.store.latest(key, product)
    if (
        previous == key
        or not left
        or left["stage"] != "requested"
        or not right
        or right["stage"] != "requested"
    ):
        raise Hold("stale_visual_review")
    for attr in ("parent", "workspace", "source", "catalog", "direction_hash"):
        if not left["payload"].get(attr) or left["payload"][attr] != right[
            "payload"
        ].get(attr):
            raise Hold("stale_visual_review")
    with studio.workspace(previous, product) as work:
        prior = work / ".hikes" / folder.name
        if prior.resolve() != prior:
            raise Hold("unsafe_workspace")
        before = inventory(prior)
        draft = load(prior / "review-draft.json")
        if draft["plans"] != editorial.signature(prior) or load(
            prior / "render-plan.json"
        ) != load(folder / "render-plan.json"):
            raise Hold("stale_visual_review")
        notes = {}
        paths = set()
        for item in draft["files"].values():
            path = Path(item["path"])
            valid = (
                path == Path("timeline/reel.mp4")
                if product == "timeline"
                else (
                    len(path.parts) == 3
                    and path.parts[0] == "reels"
                    and path.parts[1].isdecimal()
                    and path.name == "reel.mp4"
                )
            )
            if not valid or fingerprint(prior / path) != item["sha256"]:
                raise Hold("derivative_changed")
            for name in (
                "storyboard.json",
                "repairs.json",
                "review.json",
                "reel.mp4",
                "selection.json",
                "sanitation",
            ):
                src = prior / path.parent / name
                dest = folder / path.parent / name
                if not src.exists():
                    continue
                if dest.resolve() != dest:
                    raise Hold("unsafe_workspace")
                if src.is_dir():
                    shutil.copytree(src, dest, dirs_exist_ok=True)
                else:
                    shutil.copyfile(src, dest)
            if item["priority"]:
                paths.add(str(path))
                inspect(
                    folder,
                    folder / path,
                    load(folder / path.parent / "sanitation/scan.json"),
                )
                notes[item["sha256"]] = (
                    "Lens findings reviewed individually in lens-review.json"
                )
        if (
            not paths
            or paths != set(review["files"])
            or inventory(prior) != before
            or editorial.signature(folder) != draft["plans"]
        ):
            raise Hold("stale_visual_review")
        write(folder / "review-decisions.json", notes)
        write(folder / "review-draft.json", draft)
