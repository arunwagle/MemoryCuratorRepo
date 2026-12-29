"""Inventory and rank the same source files for every trip product."""

from pathlib import Path

from .albums.books import photo
from .dedupe.report import difference_hash_from_pillow, hamming_distance
from .discovery.index import fingerprint, read, save
from .inventory.report import build_media_record
from .scoring.report import (
    ManifestItem,
    load_quality_config,
    sampled_video_frames,
    score_item,
)


def inspect_source(root, path, kind, config):
    record = build_media_record(path, root)
    if kind == "photo":
        prepared = photo(root, path.relative_to(root))
        frames = [prepared]
    else:
        frames, note = sampled_video_frames(path, config.video_sample_positions)
        if not frames:
            raise ValueError(note)
        prepared = frames
    width, height = frames[0].size
    record.metadata.width, record.metadata.height = width, height
    hashes = []
    for frame in frames:
        frame.thumbnail((1024, 1024))
        try:
            hashes.append(difference_hash_from_pillow(frame))
        except ValueError:
            hashes.append(None)
    quality = score_item(
        config, root, ManifestItem("trip", path), record=record, prepared=prepared
    )
    return {
        "width": width,
        "height": height,
        "duration_seconds": record.metadata.duration_seconds,
        "sample_hashes": hashes,
        "scores": {
            key: getattr(quality, key + "_score")
            for key in (
                "technical",
                "sharpness",
                "exposure",
                "resolution",
                "stability",
                "video_motion",
                "album_purpose",
                "reel_purpose",
                "documentary_purpose",
                "time_capsule_purpose",
            )
        },
        "scoring_notes": quality.scoring_notes,
    }


def similar(left, right):
    if left["kind"] != right["kind"]:
        return False
    a, b = left["sample_hashes"], right["sample_hashes"]
    if not a or len(a) != len(b) or None in a + b:
        return False
    if left["kind"] == "video":
        x, y = left["duration_seconds"], right["duration_seconds"]
        if not x or not y or len(a) < 3 or abs(x - y) > max(0.25, 0.02 * min(x, y)):
            return False
    return all(hamming_distance(u, v) <= 5 for u, v in zip(a, b))


def audit(root, folder, paths, clock):
    dest = folder / "selection.json"
    if dest.exists():
        return read(dest)
    config = load_quality_config({}, root)
    records = {}
    by_digest = {}
    warnings = []
    ordered = [root / n for n in clock] + [
        p for p in paths if p.relative_to(root).as_posix() not in clock
    ]
    for path in ordered:
        name = path.relative_to(root).as_posix()
        row = records[name] = {"status": "unreadable"}
        if name not in clock:
            row["reason"] = "unreadable metadata"
            continue
        row.update(clock[name])
        try:
            row["bytes"] = path.stat().st_size
            digest = row["sha256"] = fingerprint(path)
            if digest in by_digest:
                row.update(status="exact_copy", original=by_digest[digest])
                continue
            row.update(inspect_source(root, path, row["kind"], config))
        except (ValueError, OSError) as exc:
            row["reason"] = str(exc)
            warnings.append(f"Skipped {name}: {exc}")
            continue
        by_digest[digest] = name
        row["status"] = "candidate"
    # Similarity is advisory. Distinct audio or expressions deserve review.
    matches = []
    for kind, purpose in [("video", "reel_purpose"), ("photo", "album_purpose")]:
        candidates = [
            k
            for k, r in records.items()
            if r["status"] == "candidate" and r["kind"] == kind
        ]
        leaders = []
        for name in sorted(candidates, key=lambda k: -records[k]["scores"][purpose]):
            row = records[name]
            other = next((n for n in leaders if similar(row, records[n])), None)
            if other:
                matches.append([other, name])
                row["similar_to"] = other
            else:
                leaders.append(name)
    report = {"sources": records, "similar_pairs": matches, "warnings": warnings}
    save(dest, report)
    return report


def check_sources(root, folder):
    report = read(folder / "selection.json")
    if not report:
        raise ValueError("Missing selection report. Plan the trip again.")
    for name, row in report["sources"].items():
        if "sha256" not in row:
            continue
        path = (root / name).resolve()
        if not path.is_relative_to(root) or fingerprint(path) != row["sha256"]:
            raise ValueError(f"Source changed since planning: {name}")


def selected_timeline(data):
    """Chronological alternatives used by both planners, retaining every candidate."""
    # Only suppress silent exports. Transcription can miss distinct audio.
    groups = {}
    for m in data["moments"].values():
        name = m["file"]
        source = data["sources"][name]
        group = (source.get("similar_to") or name, m["day"])
        groups.setdefault(group, set()).add(name)

    def priority(name):
        src = data["sources"][name]
        return (bool(src.get("silent")), -src["scores"]["reel_purpose"], name)

    best = {key: min(names, key=priority) for key, names in groups.items()}
    rows = []
    for mid, m in data["moments"].items():
        source = data["sources"][m["file"]]
        leader = best[source.get("similar_to") or m["file"], m["day"]]
        m.pop("alternate_for", None)
        if leader != m["file"] and source.get("silent") and not m.get("speech"):
            m["alternate_for"] = leader
        scores = source["scores"]
        visual = m["frame"]["quality"]
        for purpose in ("reel", "documentary"):
            m[purpose + "_rank"] = round(
                0.7 * visual + 0.3 * scores[purpose + "_purpose"] / 100, 4
            )
        rows.append(
            {
                "id": mid,
                "file": m["file"],
                "day": m["day"],
                "start": m["start"],
                "end": m["end"],
                "reel_rank": m["reel_rank"],
                "documentary_rank": m["documentary_rank"],
                "alternate_for": m.get("alternate_for"),
                "similar_to": source.get("similar_to"),
            }
        )
    return rows


def bound_previews(data, inventory):
    """Clamp container-based previews to the shorter measured video stream before planning."""
    for name, source in data["sources"].items():
        limit = inventory[name].get("duration_seconds")
        if limit and limit > 0:
            source["duration"] = min(source["duration"], limit)
    moments = data["moments"]
    for key, item in list(moments.items()):
        limit = data["sources"][item["file"]]["duration"]
        if item["end"] > limit:
            if limit - item["start"] < 1 or item["frame"]["time"] >= limit:
                del moments[key]
            else:
                item["end"] = limit


def widescreen_data(data, inventory):
    """Keep the full source index for the archive but plan with native 16:9 shots."""
    sources = {}
    for name, src in data["sources"].items():
        row = inventory[name]
        width, height = row.get("width"), row.get("height")
        # Older analysis records may lack dimensions. The export scan still applies.
        wide = not (width and height) or width * 9 == height * 16
        sources[name] = dict(src, widescreen=wide)
    moments = {
        mid: m for mid, m in data["moments"].items() if sources[m["file"]]["widescreen"]
    }
    return {**data, "sources": sources, "moments": moments}


def validate_plans(
    folder, root, report, albums, reels, film, *, reel_scope=None, scenario=False
):
    """Resolve edits against the inspected sources before starting any encoder."""
    from .discovery import pilot
    from .discovery.editor import overlap
    from .documentary.hike import compile_story

    sources = report["sources"]
    if albums:
        book = read(folder / "albums/book.json")
        if not book or Path(book["root"]).resolve() != root:
            raise ValueError("The album must use this trip's originals")
        if book.get("social"):
            from .albums.social import chapters

            chapters(book)
            if "motion" in book:
                from .albums.motion import critique

                critique(folder, book)
        for page in book["complete"]:
            for name in page["photos"]:
                source = sources.get(name, {})
                if source.get("status") != "candidate" or source["kind"] != "photo":
                    raise ValueError(f"Unverified or duplicate album photo: {name}")
    if not reels and not film:
        return
    data = read(folder / "knowledge.json")
    if not data or Path(read(folder / "settings.json")["input"]).resolve() != root:
        raise ValueError("Video plans must use this trip's originals")
    for name, record in data["sources"].items():
        source = sources.get(name, {})
        if (
            source.get("status") != "candidate"
            or source["kind"] != "video"
            or source["sha256"] != record["key"]
        ):
            raise ValueError(f"Video no longer matches inventory: {name}")
    for mid, m in data["moments"].items():
        src = data["sources"].get(m["file"])
        if (
            not src
            or m["key"] != src["key"]
            or src["day"] != m["day"]
            or not 0 <= m["start"] < m["end"] <= src["duration"] + 0.02
        ):
            raise ValueError(f"Invalid source, day or time range for {mid}")
    if not reels:
        data = widescreen_data(data, sources)
    ordered = list(dict.fromkeys(m["day"] for m in data["moments"].values()))
    days = set(ordered)
    ranked = read(folder / "stories.json")["ranked"]
    stories = {s["title"]: s for s in ranked}
    if len(stories) != len(ranked):
        raise ValueError("Duplicate story titles")
    selections = {}
    if reels:
        prior = []
        covered = set()
        for path in sorted(folder.glob("reels/*/edit.json")):
            edit = read(path)
            story = stories.get(edit["title"])
            if not story or not story.get("beats"):
                raise ValueError(f"Missing story for {path}")
            if edit["title"] in selections:
                raise ValueError("Duplicate reel recipe")
            subset, cut = pilot.sequence(data, story, edit)
            shots = pilot.plan(subset, cut, edit)
            for shot in shots:
                for name, start, _ in shot["layers"]:
                    src = data["sources"][name]
                    if not scenario and src["day"] != story["day"]:
                        raise ValueError(f"Wrong day in {edit['title']}")
                    covered.add(src["day"])
                    interval = {
                        "key": src["key"],
                        "start": start,
                        "end": start + shot["frames"] / pilot.FPS,
                    }
                    if any(overlap(interval, p) for p in prior):
                        raise ValueError(
                            f"Repeated footage across reels: {name} at {start}"
                        )
                    prior.append(interval)
            selections[edit["title"]] = [s["id"] for s in shots]
        if scenario:
            if len(selections) != 1 or reel_scope or not covered:
                raise ValueError("Invalid scenario scope")
            ordered = [day for day in ordered if day in covered]
        elif reel_scope is not None:
            if covered != {reel_scope["day"]} or len(selections) != 1:
                raise ValueError("Wrong single reel scope")
            ordered = [reel_scope["day"]]
        elif days - covered:
            raise ValueError(f"Missing reel coverage: {sorted(days - covered)}")
    if film:
        if reels:
            data = widescreen_data(data, sources)
            days = {m["day"] for m in data["moments"].values()}
        book = read(folder / "documentaries.json")
        picks = [s for s in book["stories"] if s["title"] == book["selected"]]
        if len(picks) != 1:
            raise ValueError("Select exactly one documentary treatment")
        plan = compile_story(book, picks[0], data, stories)
        if days - set(plan["days"]):
            raise ValueError("Documentary omits a day with usable footage")
        selections["documentary"] = [s["id"] for s in plan["shots"]]
    save(folder / "coverage.json", {"days": ordered, "selections": selections})
