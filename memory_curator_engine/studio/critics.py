"""Independent measurements from the executable edit, before render and at delivery."""

from collections import defaultdict
from pathlib import Path

from ..discovery import pilot
from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from ..selected_timeline.trip import capture_order
from .contracts import load, order
from .direction import PROFILES, VERSION
from .storage import digest


def sequences(folder, product, data):
    if product == "documentary":
        from ..documentary.hike import compile_story

        book = load(folder / "documentaries.json")
        story = next(s for s in book["stories"] if s["title"] == book["selected"])
        plan = compile_story(book, story, data, {})
        yield (
            plan["shots"],
            [cue for chapter in plan["chapters"] for cue in chapter["cues"]],
        )
        return
    ranked = (
        {}
        if product == "timeline"
        else {s["title"]: s for s in load(folder / "stories.json")["ranked"]}
    )
    for path in sorted(
        folder.glob(
            "timeline/edit.json" if product == "timeline" else "reels/*/edit.json"
        )
    ):
        edit = load(path)
        subset, story = pilot.sequence(data, ranked.get(edit["title"], {}), edit)
        yield pilot.plan(subset, story, edit), edit.get("score", [])


def review(folder, product):
    data = load(folder / "knowledge.json")
    record = load(folder / "direction.json")
    if (
        record["version"] != VERSION
        or record["source"] != digest(data)
        or record["product"] != product
    ):
        raise Hold("stale_direction")
    moments = data["moments"]
    sources = data["sources"]
    profile = PROFILES[product]
    positions = capture_order(data)
    available = defaultdict(float)
    ends = defaultdict(float)
    for m in sorted(moments.values(), key=lambda m: m["start"]):
        name = m["file"]
        available[m["day"]] += max(0, m["end"] - max(m["start"], ends[name]))
        ends[name] = max(m["end"], ends[name])
    ids = []
    days = set()
    durations = []
    history = defaultdict(list)
    music = set()
    seen = set()
    coverage = defaultdict(set)
    sources_per_day = defaultdict(set)
    for m in moments.values():
        sources_per_day[m["day"]].add(m["key"])
    joins = []
    prior_scenes = set()
    repeated = 0
    speech_count = 0
    scenic = 0
    personal = 0
    scored = 0
    unique_openings = set()
    voice_seconds = 0
    for shots, cues in sequences(folder, product, data):
        if not shots:
            raise Hold("empty_sequence")
        if record["tracks"] and not cues:
            raise Hold("score_missing")
        for cue in cues:
            name = cue["file"]
            if Path(name).name != name or not name.startswith("score-"):
                raise Hold("unsafe_music")
            path = folder / name
            if not path.is_file() or path.resolve() != path:
                raise Hold("unsafe_music")
            sha = fingerprint(path)
            if name != "score-" + sha + ".wav" or sha not in record["tracks"]:
                raise Hold("music_changed")
            if (
                product == "reels"
                and sha in music
                and len(music) < len(set(record["tracks"]))
            ):
                raise Hold("repeated_music")
            music.add(sha)
        unique_openings.add(shots[0]["id"])
        scored += sum(cue["seconds"] for cue in cues)
        voice_seconds += sum(
            s["frames"] / pilot.FPS
            for s in shots
            if not s.get("silent") and moments[s["id"]].get("speech")
        )
        day_order = [moments[s["id"]]["day"] for s in shots]
        if product == "reels" and len(set(day_order)) != 1:
            raise Hold("mixed_reel")
        last = (-1, -1)
        for i, shot in enumerate(shots):
            mid = shot["id"]
            m = moments[mid]
            day = m["day"]
            name, a, _ = shot["layers"][0]
            b = a + shot["frames"] / pilot.FPS
            if (
                name != m["file"]
                or mid not in record["signals"]
                or name in record["blocked"]
                or mid in record["blocked"]
            ):
                raise Hold("unverified_scene")
            if product == "timeline" and (positions[name], a) < last:
                raise Hold("timeline_order")
            last = (positions[name], a)
            if (
                product == "documentary"
                and day in days
                and i
                and day_order[i - 1] != day
            ):
                raise Hold("chapter_reentry")
            opening = i == 0 or day != day_order[i - 1]
            closing = i == len(shots) - 1 or day != day_order[i + 1]
            if (
                bool(shot.get("chapter_in")) != opening
                or bool(shot.get("chapter_out")) != closing
            ):
                raise Hold("missing_chapter_transition")
            if closing and not opening and not shot.get("silent"):
                raise Hold("open_chapter_audio")
            if opening and i:
                joins.append(round(shot["at"], 3))
            if not shot.get("silent"):
                audio_end = a + pilot.camera_end(shot)
                if "camera_end" in shot:
                    audio_end -= 0.25  # Protect the last word from the fade too.
                for x, y, _ in sources[name].get("segments", []):
                    if (
                        a + 0.02 < y
                        and b - 0.02 > x
                        and (a > x + 0.02 or audio_end < y - 0.02)
                    ):
                        raise Hold("interrupted_dialogue")
            if any(a < end and b > start for start, end in history[m["key"]]):
                raise Hold("duplicate_footage")
            history[m["key"]].append((a, b))
            ids.append(mid)
            days.add(day)
            coverage[day].add(m["key"])
            seen.add(record["signals"][mid]["scene"])
        selected = [record["signals"][s["id"]] for s in shots]
        current = {s["scene"] for s in selected}
        duplicates = len(current & prior_scenes)
        if product == "reels" and duplicates > max(1, len(current) // 5):
            raise Hold("repeated_scene")
        repeated += duplicates
        prior_scenes.update(current)
        speech_count += sum(
            bool(moments[s["id"]].get("speech")) and not s.get("silent") for s in shots
        )
        scenic += sum(bool(s.get("vista")) for s in selected)
        personal += sum(bool(s.get("people")) for s in selected)
        duration = sum(s["frames"] for s in shots) / pilot.FPS
        capacity = (
            available[day_order[0]] / 2
            if product == "reels"
            else sum(available.values())
        )
        floor = min(profile.minimum, 0.45 * capacity)
        if duration < floor or duration > profile.maximum + 0.02:
            raise Hold("runtime_outside_profile")
        durations.append(round(duration, 3))
    required = set(available)
    if product == "reels" and (folder / "reel-scope.json").exists():
        scope = load(folder / "reel-scope.json")
        required = {scope["day"]}
        if len(durations) != 1 or not required <= set(available):
            raise Hold("invalid_reel_scope")
    if not ids or ids != order(folder, product) or days != required:
        raise Hold("incomplete_story")
    if any(len(coverage[d]) < min(3, len(sources_per_day[d])) for d in required):
        raise Hold("insufficient_scene_variety")
    return {
        "version": VERSION,
        "repeated_scenes": repeated,
        "spoken_shots": speech_count,
        "scenic_shots": scenic,
        "people_shots": personal,
        "durations": durations,
        "scenes": len(seen),
        "distinct_sources": len(history),
        "chapter_changes": joins,
        "scores": len(music),
        "shots": len(ids),
        "scene_diversity_pct": round(100 * len(seen) / len(ids), 1),
        "scored_pct": round(100 * scored / sum(durations), 1),
        "voiced_shot_seconds": round(voice_seconds, 2),
        "unique_openings": len(unique_openings),
        "cuts_per_minute": round(60 * (len(ids) - len(durations)) / sum(durations), 2),
        "days": len(days),
    }
