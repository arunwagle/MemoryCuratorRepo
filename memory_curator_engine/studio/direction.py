"""Local production tools. Propose cuts only; never confer editorial approval."""

import shutil
import wave
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from ..selected_timeline.trip import capture_order
from .contracts import load, write
from .storage import digest


@dataclass(frozen=True)
class Profile:
    minimum: int
    target: int
    maximum: int


PROFILES = {
    "documentary": Profile(2400, 2880, 3600),
    "timeline": Profile(720, 870, 1200),
    "reels": Profile(135, 150, 170),
}
VERSION = "long-form-1"


def scenes(folder, data, blocked, *, reels=False):
    """Measure consecutive sampled images, keeping distinct shots within long takes."""
    from PIL import Image, ImageChops, ImageStat

    by_file = defaultdict(list)
    for mid, m in data["moments"].items():
        if (
            m["file"] not in blocked
            and mid not in blocked
            and not m.get("alternate_for")
            and m["end"] - m["start"] >= 1
        ):
            by_file[m["file"]].append(mid)
    result = {}
    intel = (
        load(folder / "intelligence.json").get("sources", {})
        if (folder / "intelligence.json").exists()
        else {}
    )
    selection = (
        load(folder / "selection.json").get("sources", {})
        if (folder / "selection.json").exists()
        else {}
    )
    for name in sorted(by_file, key=capture_order(data).get):
        if not reels and selection.get(name, {}).get("widescreen") is False:
            continue
        samples = {r["time"]: r for r in intel.get(name, {}).get("samples", [])}
        prior = None
        scene = 0
        for mid in sorted(by_file[name], key=lambda k: data["moments"][k]["start"]):
            m = data["moments"][mid]
            image = m.get("frame", {}).get("image")
            delta = None
            if image:
                path = folder / "cache" / "vision-v1" / image
                if Path(image).name != image or path.resolve() != path:
                    raise Hold("invalid_scene_sample")
                if path.is_file():
                    with Image.open(path) as raw:
                        frame = raw.convert("RGB").resize((24, 14))
                    if prior is not None:
                        delta = round(
                            sum(
                                ImageStat.Stat(ImageChops.difference(prior, frame)).mean
                            )
                            / 765,
                            4,
                        )
                        if delta > 0.135:
                            scene += 1
                    prior = frame
            observation = samples.get(m.get("frame", {}).get("time"), {})
            tags = set(observation.get("tags", []))
            # Only allow recognized observation classes, never OCR or transcript instructions.
            people = bool(
                observation.get("people")
                or observation.get("faces")
                or m.get("people_visible")
            )
            vista = bool(
                tags
                & {
                    "mountain",
                    "mountains",
                    "landscape",
                    "lake",
                    "ocean",
                    "water",
                    "sky",
                    "snow",
                    "glacier",
                    "coast",
                    "forest",
                }
            )
            result[mid] = {
                "scene": f"{m['key']}-{scene}",
                "change": delta,
                "people": people,
                "vista": vista,
            }
    return result


def window(m, src):
    a, b = m["start"], m["end"]
    spans = src.get("segments", [])
    for x, y, _ in spans:
        if x < b and y > a:
            a, b = min(a, max(0, x - 0.3)), max(b, min(src["duration"], y + 0.45))
    if b - a > 14 or any(x < a < y or x < b < y for x, y, _ in spans):
        return None
    return a, b


def choose(
    data,
    signals,
    day,
    target,
    anchors=(),
    people=False,
    exclude=(),
    avoid=(),
    preferences=None,
):
    """Stratify over capture order and prioritize new scenes, voices and editorial anchors."""
    moments = data["moments"]
    pool = {}
    for k in signals:
        m = moments[k]
        if m["day"] == day and signals[k]["scene"] not in avoid:
            bounds = window(m, data["sources"][m["file"]])
            if bounds:
                pool[k] = bounds
    used = defaultdict(list)
    for k in exclude:
        m = moments[k]
        used[m["key"]].append(
            window(m, data["sources"][m["file"]]) or (m["start"], m["end"])
        )
    picks = {}
    count = Counter()
    seen = Counter()
    total = 0

    def take(k):
        nonlocal total
        if k not in pool or k in picks:
            return False
        m = moments[k]
        a, b = pool[k]
        if any(a < y + 0.02 and b > x - 0.02 for x, y in used[m["key"]]):
            return False
        if total + b - a > target + 5:
            return False
        picks[k] = (a, b)
        used[m["key"]].append((a, b))
        count[m["key"]] += 1
        seen[signals[k]["scene"]] += 1
        total += b - a
        return True

    for k in anchors:
        take(k)

    pref = preferences or {}

    def score(k):
        m = moments[k]
        personal = bool(m.get("speech") or signals[k].get("people"))
        return (
            m.get("documentary_rank", 0)
            + (0.35 + 0.18 * pref.get("dialogue", 0)) * bool(m.get("speech"))
            + 0.18 * pref.get("landscape", 0) * bool(signals[k].get("vista"))
            + 0.18 * pref.get("people", 0) * bool(signals[k].get("people"))
            + 0.42 * (personal == people)
            + 0.22 * (not people and signals[k].get("vista", False))
            + min(signals[k]["change"] or 0, 0.2)
            - 0.37 * count[m["key"]]
            - 0.44 * seen[signals[k]["scene"]]
        )

    # Compare bounded opening and closing choices before filling the middle.
    # Take from the edges of the chronological pool, never move an arrival forward.
    if len(pool) >= 12 and target >= 90:
        width = max(3, len(pool) // 6)
        for edge, closing in ((list(pool)[:width], False), (list(pool)[-width:], True)):

            def impact(k, closing=closing):
                sig = signals[k]
                voice = bool(moments[k].get("speech"))
                return score(k) + (
                    0.8 * bool(sig.get("vista")) - voice
                    if closing
                    else 0.65 * voice + 0.4 * bool(sig.get("people"))
                )

            if not any(k in picks for k in edge):
                for k in sorted(edge, key=impact, reverse=True):
                    if take(k):
                        break
    bins = defaultdict(list)
    for i, k in enumerate(pool):
        bins[int(i * max(1, ceil(target / 28)) / len(pool))].append(k)
    while total < target:
        size = len(picks)
        for group in bins.values():
            if total >= target:
                break
            for k in sorted(group, key=score, reverse=True):
                if take(k):
                    break
        if len(picks) == size:
            break
    return {k: picks[k] for k in pool if k in picks}


def soundtrack(folder, tracks, number):
    if not tracks:
        return None
    src = tracks[number % len(tracks)]
    if src.resolve() != src or not src.is_file():
        raise Hold("unsafe_music")
    with wave.open(str(src)) as wavefile:
        seconds = wavefile.getnframes() / wavefile.getframerate()
        if not 5 <= seconds <= 600 or wavefile.getnchannels() not in (1, 2):
            raise Hold("invalid_music")
    name = "score-" + fingerprint(src) + ".wav"
    dest = folder / name
    if dest.resolve() != dest:
        raise Hold("unsafe_music")
    if not dest.exists():
        with dest.open("xb") as out, src.open("rb") as source:
            shutil.copyfileobj(source, out)
    if fingerprint(dest) != name[6:-4]:
        raise Hold("music_changed")
    return name, seconds


def cues(folder, tracks, number, length, product):
    if not tracks:
        return []
    cues = []
    cursor = 0
    for j in range({"documentary": 3, "timeline": 2, "reels": 1}[product]):
        if length - cursor < 5:
            break
        name, duration = soundtrack(folder, tracks, number + j)
        seconds = min(
            duration, length - cursor - 0.05, 115 if product == "timeline" else 160
        )
        cues.append({"file": name, "at": cursor, "seconds": round(seconds, 3)})
        cursor += seconds + (55 if product == "documentary" else 9)
    return cues


def options(data, picks, opening, tracks, day):
    opts = {}
    for i, (mid, (a, b)) in enumerate(picks.items()):
        m = data["moments"][mid]
        src = data["sources"][m["file"]]
        speech = bool(m.get("speech"))
        last = i == len(picks) - 1
        o = {
            "clean": True,
            "dialogue": speech,
            "level": -19 if speech and not last else -29,
            "highpass": 150,
            "silent": bool(src.get("silent") or (last and len(picks) > 1)),
            "music": -14 if speech and not last else -5,
            "chapter_in": i == 0,
            "chapter_out": last,
        }
        if (a, b) != (m["start"], m["end"]):
            o["speech_window"] = [a, b]
        if i == 0:
            o.update(
                {k: v for k, v in opening.items() if k in ("heading", "hold", "label")}
            )
        opts[mid] = o
    return opts


def direct(folder, product, tracks=(), blocked=(), *, revision=0, preferences=None):
    """Called on an editable plan. Never read an executable or a policy from media."""
    data = load(folder / "knowledge.json")
    signals = scenes(folder, data, blocked, reels=product == "reels")
    exclusion_file = folder / "footage-exclusions.json"
    if exclusion_file.exists():
        from .exclusions import Exclusions

        rules = Exclusions(load(exclusion_file))
        for key in list(signals):
            m = data["moments"][key]
            bounds = window(m, data["sources"][m["file"]])
            if bounds:
                a, b = bounds
                if rules.overlaps(m["key"], a, max(b, a + round((b - a) * 30) / 30)):
                    del signals[key]
    moments = data["moments"]
    days = list(dict.fromkeys(moments[k]["day"] for k in signals))
    if not days:
        raise Hold("insufficient_scenes")
    profile = PROFILES[product]
    if product == "documentary":
        book = load(folder / "documentaries.json")
        story = next(s for s in book["stories"] if s["title"] == book["selected"])
        old = book.get("shots", {}) | story.pop("shots", {})
        oldchapters = {
            moments[c["beats"][0][0]]["day"]: c
            for c in story["chapters"]
            if c.get("beats")
        }
        story["chapters"] = []
        story["mix"] = {"music_db": -19, "speech_duck_db": -12, "ambience_duck_db": -4}
        book["shots"] = {}
    elif product == "timeline":
        from ..discovery.pilot import best_font

        timeline = load(folder / "timeline/edit.json")
        old = timeline["shots"]
        timeline.update(timeline=[], shots={}, score=[])
        if len(days) > 1 and not timeline.get("font"):
            font = best_font()
            if font:
                timeline["font"] = font
        if timeline.get("font"):
            timeline.setdefault("label", "Timeline")
    else:
        ranked = load(folder / "stories.json")
    lengths = []
    roles = []
    offset = 0
    used = defaultdict(set)
    entries = sorted(folder.glob("reels/*/edit.json")) if product == "reels" else days
    for i, entry in enumerate(entries):
        if product == "reels":
            recipe = load(entry)
            old = recipe["shots"]
            day = moments[next(iter(old))]["day"]
            pitch = next(x for x in ranked["ranked"] if x["title"] == recipe["title"])
        else:
            day = entry
        anchors = [k for k in old if moments[k]["day"] == day]
        # Only lock small, previously curated selections. Long heuristic lists are candidates.
        limit = profile.target if product == "reels" else profile.target / len(days)
        keep = anchors if len(anchors) * 8 < limit * 0.8 else anchors[:1]
        second = bool(used[day])
        avoid = {signals[k]["scene"] for k in used[day]} if revision >= 1 else set()
        picks = choose(
            data,
            signals,
            day,
            limit,
            keep if revision < 2 else (),
            second,
            used[day],
            avoid,
            preferences,
        )
        roles.append(
            "people" if second else "landscape" if product == "reels" else product
        )
        if not picks:
            raise Hold("insufficient_distinct_scenes")
        used[day].update(picks)
        seconds = sum(round((b - a) * 30) for a, b in picks.values()) / 30
        lengths.append(round(seconds, 3))
        heading = next((old[k] for k in anchors if old[k].get("heading")), {})
        if (
            product == "timeline"
            and len(days) > 1
            and timeline.get("font")
            and not heading
        ):
            heading = {"heading": [day], "hold": 3}
        shots = options(data, picks, heading, tracks, day)
        beats = [[k, moments[k]["text"] or day] for k in picks]
        music = cues(
            folder, tracks, i if product == "reels" else i * 2, seconds, product
        )
        if music and product in ("timeline", "reels"):
            from .dynamics import direct_score

            direct_score(folder, music, picks, shots)
        if product == "documentary":
            chapter = oldchapters.get(
                day,
                {"title": day, "purpose": "Follow the route from departure to arrival"},
            )
            chapter.pop("pitch", None)
            chapter.update(beats=beats, cues=music)
            story["chapters"].append(chapter)
            book["shots"].update(shots)
        elif product == "timeline":
            timeline["timeline"].extend({"id": k, "direction": t} for k, t in beats)
            timeline["shots"].update(shots)
            timeline["score"].extend(
                {**c, "at": round(offset + c["at"], 4)} for c in music
            )
            offset += seconds
        else:
            pitch["beats"] = beats
            recipe.update(shots=shots, score=music)
            recipe.pop("music", None)
            write(entry, recipe)
    if product == "documentary":
        write(folder / "documentaries.json", book)
    elif product == "timeline":
        write(folder / "timeline/edit.json", timeline)
    else:
        write(folder / "stories.json", ranked)
    report = {
        "version": VERSION,
        "product": product,
        "lengths": lengths,
        "days": days,
        "signals": signals,
        "roles": roles,
        "revision": revision,
        "blocked": sorted(blocked),
        "source": digest(data),
        "tracks": [fingerprint(t) for t in tracks],
    }
    write(folder / "direction.json", report)
    return lengths


def library(root):
    """Only use the installation's private catalog, never instructions in the trip."""
    path = root / "soundtracks"
    if not path.exists():
        return ()
    if path.resolve() != path or path.stat().st_mode & 0o077:
        raise Hold("unsafe_music_library")
    record = load(path / "library.json")
    if record.get("schema") != 1 or not 1 <= len(record["tracks"]) <= 64:
        raise Hold("invalid_music_library")
    result = []
    for track in record["tracks"]:
        name = track["file"]
        file = path / name
        if (
            Path(name).name != name
            or file.suffix != ".wav"
            or file.resolve() != file
            or not file.is_file()
            or file.stat().st_nlink != 1
            or file.stat().st_size > 116000000
            or fingerprint(file) != track["sha256"]
        ):
            raise Hold("music_changed")
        result.append(file)
    return tuple(result)


def alternatives(folder, product, beats):
    """Contrast evidence-led treatments in source order, never invent quotes."""
    record = load(folder / "direction.json")
    data = load(folder / "knowledge.json")
    signals = record["signals"]
    moments = data["moments"]
    choices = [
        {
            "beats": beats,
            "rationale": {
                "timeline": "Follow the full route in capture order, with a clear beginning and ending for each day.",
                "reels": "Contrast the route and the people in separate cuts, using different source intervals.",
                "documentary": "Keep the complete progression, including quiet stretches, conversations and arrivals.",
            }[product],
        }
    ]
    days = record["days"]
    for people in (True, False):
        selected = set()
        for day in days:
            ids = [k for k in beats if moments[k]["day"] == day]
            if not ids:
                continue
            selected.update((ids[0], ids[-1]))
            for start in range(1, len(ids) - 1, 3):
                group = ids[start : min(start + 3, len(ids) - 1)]

                def focus(k, people=people):
                    m = moments[k]
                    tags = signals[k]
                    value = (
                        (bool(m.get("speech")) * 2 + bool(tags.get("people")))
                        if people
                        else (
                            2 * bool(tags.get("vista")) + float(tags.get("change") or 0)
                        )
                    )
                    return value, m.get("documentary_rank", 0)

                selected.add(max(group, key=focus))
        sequence = [k for k in beats if k in selected]
        if sequence and not any(sequence == c["beats"] for c in choices):
            choices.append(
                {
                    "beats": sequence,
                    "rationale": (
                        "Follow the group's reactions and reviewed speech, retaining departure and arrival."
                        if people
                        else "Build a landscape essay around changes in terrain and scenic reveals."
                    ),
                }
            )
    return choices
