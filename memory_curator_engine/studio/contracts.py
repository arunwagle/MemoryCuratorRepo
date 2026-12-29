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
    if product == "reels" and (
        (folder / "direction.json").exists() or (folder / "request.json").exists()
    ):
        # Serialized option maps may be sorted. Story beats own playback order.
        stories = {s["title"]: s for s in load(folder / "stories.json")["ranked"]}
        return [
            mid
            for path in sorted(folder.glob("reels/*/edit.json"))
            for mid, _ in stories[load(path)["title"]]["beats"]
        ]
    if product == "reels":
        return [
            mid
            for path in sorted(folder.glob("reels/*/edit.json"))
            for mid in load(path)["shots"]
        ]
    return []


def plan(folder, product, source, *, preferences=None):
    data = catalog(folder, product, source)
    write(folder / "evidence-catalog.json", data)
    beats = order(folder, product)
    alternatives = []
    scenario = product == "reels" and (folder / "request.json").exists()
    if product in NARRATIVE and not scenario:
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
    if beats and (folder / "direction.json").exists():
        from .direction import alternatives as treatments

        options = treatments(folder, product, beats)
        if len(options) > 1:
            alternatives = options
    proposal = {
        "schema": 1,
        "catalog": data["revision"],
        "product": product,
        "mode": "First cut — heuristic" if beats else "collection",
        "alternatives": alternatives,
        "selected": 0,
    }
    if scenario:
        proposal.update(
            mode="awaiting_visual_review",
            reviewed_sources={
                a["sha256"]: None
                for a in data["assets"].values()
                if a["kind"] == "video" and a["status"] == "candidate"
            },
        )
    write(folder / "story-proposal.json", proposal)
    if alternatives and (folder / "direction.json").exists():
        from .story_review import compare

        write(
            folder / "story-review.json",
            compare(
                load(folder / "knowledge.json"),
                alternatives,
                load(folder / "direction.json")["signals"],
                preferences,
            ),
        )
    return data


def reviewed_chapters(original, review):
    from .chapters import relabel

    try:
        data = relabel(original, review)
    except ValueError as error:
        raise Hold("invalid_chapters") from error
    return {**data, "revision": digest(data)}


def compile_plan(folder, product, source, expected, *, preferences=None):
    data = catalog(folder, product, source)
    original = load(folder / "evidence-catalog.json")
    if (
        original.get("revision") != expected
        or digest({k: v for k, v in original.items() if k != "revision"}) != expected
    ):
        raise Hold("stale_catalog")
    chapter_path = folder / "chapter-review.json"
    reference = (
        reviewed_chapters(original, load(chapter_path))
        if chapter_path.exists()
        else original
    )
    if chapter_path.exists():
        knowledge = load(folder / "knowledge.json")
        if any(
            knowledge["sources"][m["file"]]["day"] != m["day"]
            for m in knowledge["moments"].values()
        ):
            raise Hold("invalid_chapters")
    if data != reference:
        raise Hold("stale_catalog")
    proposal = load(folder / "story-proposal.json")
    if (
        proposal["schema"] != 1
        or proposal["catalog"] != expected
        or proposal["product"] != product
    ):
        raise Hold("stale_proposal")
    scenario = product == "reels" and (folder / "request.json").exists()
    if scenario:
        from .scenario import validate

        measured = validate(folder, compile_edit=True)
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
    framing = {}
    if product == "reels":
        from ..discovery import pilot
        from .framing import output_name, resolve

        knowledge = load(folder / "knowledge.json")
        inventory = load(folder / "selection.json")["sources"]
        stories = {s["title"]: s for s in load(folder / "stories.json")["ranked"]}
        for recipe in sorted(folder.glob("reels/*/edit.json")):
            if recipe.resolve() != recipe:
                raise Hold("unsafe_plan")
            edit = load(recipe)
            name = output_name(recipe, edit["title"])
            if scenario:
                framing[name] = {k: measured[k] for k in ("orientation", "crop_scores")}
                continue
            subset, story = pilot.sequence(knowledge, stories[edit["title"]], edit)
            framing[name] = resolve(
                folder, edit, subset, inventory, [mid for mid, _ in story["beats"]]
            )
            # Preserve shot order in short cuts. Only write to the review snapshot.
            atomic(recipe, json.dumps(edit, allow_nan=False).encode())
    inputs = {}
    for pattern in (
        "chapter-review.json",
        "footage-exclusions.json",
        "reel-scope.json",
        "request.json",
        "direction.json",
        "score-*.wav",
        "timeline/edit.json",
        "documentaries.json",
        "reels/*/edit.json",
        "stories.json",
        "albums/book.json",
        "memories.json",
        "feedback.json",
        "settings.json",
        "audio-review.json",
        "source-speech.json",
    ):
        for path in folder.glob(pattern):
            if path.resolve() != path:
                raise Hold("unsafe_plan")
            inputs[str(path.relative_to(folder))] = fingerprint(path)
    metrics = {}
    if product in NARRATIVE and (scenario or "direction.json" in inputs):
        from .critics import review
        from .story_review import check_quotes, compare

        knowledge = load(folder / "knowledge.json")
        if scenario:
            from .direction import scenes

            # Judge coverage against confirmed action, not unrelated trip days.
            knowledge = {
                **knowledge,
                "moments": {mid: knowledge["moments"][mid] for mid in beats},
            }
            signals = scenes(folder, knowledge, (), reels=True)
        else:
            metrics = review(folder, product)
            signals = load(folder / "direction.json")["signals"]
        critique = compare(knowledge, options, signals, preferences)
        critique["grounded_captions"] = check_quotes(
            folder, knowledge, product, (preferences or {}).get("audience", "private")
        )
        write(folder / "compiled-critique.json", critique)
        inputs["compiled-critique.json"] = fingerprint(
            folder / "compiled-critique.json"
        )
    if product == "slideshows" and "albums/book.json" not in inputs:
        raise Hold("invalid_media_plan")
    if product in ("albums", "slideshows") and "albums/book.json" in inputs:
        book = load(folder / "albums/book.json")
        if product == "slideshows" and "motion" not in book:
            raise Hold(
                "slideshow_day_limit"
                if len(book["complete"]) > 10
                else "slideshow_music_required"
            )
        if "motion" in book:
            from ..albums.motion import critique

            try:
                metrics = critique(folder, book)
            except (ValueError, KeyError, TypeError) as error:
                raise Hold("invalid_media_plan") from error
            if "audio-review.json" not in inputs or set(
                load(folder / "audio-review.json")
            ) != set(metrics):
                raise Hold("incomplete_audio_review")
            write(folder / "compiled-critique.json", metrics)
            inputs["compiled-critique.json"] = fingerprint(
                folder / "compiled-critique.json"
            )
    compiled = {
        "measurements": metrics,
        "schema": 1,
        "compiler": "private-1",
        "catalog": expected,
        "proposal": digest(proposal),
        "policy": digest(POLICY),
        "inputs": inputs,
        "shots": [{"id": key, **data["moments"][key]} for key in beats],
        "first_cut": first,
    }
    if framing:
        compiled["reel_framing"] = framing
    write(folder / "render-plan.json", {**compiled, "revision": digest(compiled)})
    return first


def bindings(folder):
    names = ["evidence-catalog.json", "story-proposal.json", "render-plan.json"]
    for name in ("request.json", "lens-review.json", "review-decisions.json"):
        if (folder / name).exists():
            names.append(name)
    if (folder / "compiled-critique.json").exists():
        names.append("compiled-critique.json")
    if (folder / "chapter-review.json").exists():
        names.append("chapter-review.json")
    if (folder / "footage-exclusions.json").exists():
        names.append("footage-exclusions.json")
    if (folder / "direction.json").exists():
        names.append("direction.json")
    if "direction.json" in names or (
        (folder / "albums/book.json").is_file()
        and "motion" in load(folder / "albums/book.json")
    ):
        names.extend(p.name for p in folder.glob("score-*.wav"))
    if (folder / "source-speech.json").exists():
        names.append("source-speech.json")
    if (folder / "audio-review.json").exists():
        names.append("audio-review.json")
    if any((folder / name).resolve() != folder / name for name in names):
        raise Hold("unsafe_contract")
    return {name: fingerprint(folder / name) for name in names}
