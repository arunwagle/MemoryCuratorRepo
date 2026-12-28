"""Private, replayable evidence and editorial contracts for the native renderer."""

import json

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold, atomic
from .storage import digest

NARRATIVE = ("documentary", "reels", "timeline")
POLICY = {
    "version": "private-v2",
    "audience": "private",
    "egress": False,
    "publication": False,
    "provider_budget_usd": 0,
    "attempts": 2,
    "quality_min": 80,
}


def load(path):
    if not path.is_file() or path.resolve() != path:
        raise Hold("invalid_contract_path")
    return json.loads(path.read_bytes())


def write(path, value):
    atomic(path, json.dumps(value, sort_keys=True, allow_nan=False).encode())


def catalog(folder, product, source):
    sources = load(folder / "selection.json")["sources"]
    assets = {
        name: {
            k: s.get(k)
            for k in (
                "sha256",
                "kind",
                "time",
                "source",
                "duration_seconds",
                "status",
                "scores",
            )
        }
        for name, s in sources.items()
    }
    moments = {}
    if product in NARRATIVE:
        for key, item in load(folder / "knowledge.json")["moments"].items():
            asset = assets[item["file"]]
            if (
                asset["status"] != "candidate"
                or item["key"] != asset["sha256"]
                or not 0
                <= item["start"]
                < item["end"]
                <= asset["duration_seconds"] + 0.05
            ):
                raise Hold("invalid_moment")
            moments[key] = {
                k: item.get(k)
                for k in (
                    "day",
                    "key",
                    "start",
                    "end",
                    "people_visible",
                    "reel_rank",
                    "documentary_rank",
                )
            }
    data = {
        "schema": 1,
        "source": source,
        "policy": digest(POLICY),
        "product": product,
        "assets": assets,
        "moments": moments,
    }
    return {**data, "revision": digest(data)}


def order(folder, product):
    if product == "timeline":
        return [item["id"] for item in load(folder / "timeline/edit.json")["timeline"]]
    if product == "documentary":
        book = load(folder / "documentaries.json")
        (chosen,) = [s for s in book["stories"] if s["title"] == book["selected"]]
        return [beat[0] for chapter in chosen["chapters"] for beat in chapter["beats"]]
    if product == "reels":
        return [
            mid
            for path in sorted(folder.glob("reels/*/edit.json"))
            for mid in load(path)["shots"]
        ]
    return []


def plan(folder, product, source):
    data = catalog(folder, product, source)
    write(folder / "evidence-catalog.json", data)
    beats = order(folder, product)
    alternatives = []
    if product in NARRATIVE:
        if not beats or set(beats) - data["moments"].keys():
            raise Hold("invalid_selection")
        alternatives = [{"beats": beats, "rationale": "Existing edit in shot order"}]
        if len(set(beats)) > 1:
            alternatives.append(
                {
                    "beats": beats[-1:] + beats[:-1],
                    "rationale": "Preview the closing moment first",
                }
            )
    proposal = {
        "schema": 1,
        "catalog": data["revision"],
        "product": product,
        "mode": "First cut — heuristic" if beats else "collection",
        "alternatives": alternatives,
        "selected": 0,
    }
    write(folder / "story-proposal.json", proposal)
    return data


def compile_plan(folder, product, source, expected):
    data = catalog(folder, product, source)
    if data["revision"] != expected or load(folder / "evidence-catalog.json") != data:
        raise Hold("stale_catalog")
    proposal = load(folder / "story-proposal.json")
    if (
        proposal["schema"] != 1
        or proposal["catalog"] != expected
        or proposal["product"] != product
    ):
        raise Hold("stale_proposal")
    beats = order(folder, product)
    first = False
    if product in NARRATIVE:
        options = proposal["alternatives"]
        index = proposal["selected"]
        if (
            not 1 <= len(options) <= 3
            or type(index) != int
            or not 0 <= index < len(options)
        ):
            raise Hold("invalid_alternatives")
        for option in options:
            if (
                not option["beats"]
                or set(option["beats"]) - data["moments"].keys()
                or not 1 <= len(option["rationale"].strip()) <= 1024
            ):
                raise Hold("ungrounded_story")
        if (
            len({tuple(o["beats"]) for o in options}) != len(options)
            or options[index]["beats"] != beats
        ):
            raise Hold("selection_mismatch")
        first = proposal["mode"] == "First cut — heuristic"
        if not first:
            if (
                proposal["mode"] != "reviewed"
                or not isinstance(proposal.get("editor"), str)
                or not proposal["editor"].strip()
            ):
                raise Hold("editor_required")
            if len(set(beats)) > 1 and len(options) < 2:
                raise Hold("missing_alternative")
            notes = proposal.get("observations", {})
            if (
                not notes
                or set(notes) - set(beats)
                or any(
                    not isinstance(note, str) or not 4 <= len(note.strip()) <= 512
                    for note in notes.values()
                )
            ):
                raise Hold("missing_observations")
            if {data["moments"][k]["day"] for k in notes} != {
                data["moments"][k]["day"] for k in beats
            }:
                raise Hold("missing_day_evidence")
    inputs = {}
    for pattern in (
        "timeline/edit.json",
        "documentaries.json",
        "reels/*/edit.json",
        "stories.json",
        "albums/book.json",
        "memories.json",
        "feedback.json",
        "settings.json",
    ):
        for path in folder.glob(pattern):
            if path.resolve() != path:
                raise Hold("unsafe_plan")
            inputs[str(path.relative_to(folder))] = fingerprint(path)
    compiled = {
        "schema": 1,
        "compiler": "private-1",
        "catalog": expected,
        "proposal": digest(proposal),
        "policy": digest(POLICY),
        "inputs": inputs,
        "shots": [{"id": key, **data["moments"][key]} for key in beats],
        "first_cut": first,
    }
    write(folder / "render-plan.json", {**compiled, "revision": digest(compiled)})
    return first


def bindings(folder):
    names = ["evidence-catalog.json", "story-proposal.json", "render-plan.json"]
    if any((folder / name).resolve() != folder / name for name in names):
        raise Hold("unsafe_contract")
    return {name: fingerprint(folder / name) for name in names}
