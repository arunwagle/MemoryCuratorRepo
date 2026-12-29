"""Compile a chosen hike treatment into a reproducible, chaptered film."""

import hashlib
import math
import os
import re
import tempfile
from pathlib import Path

from ..discovery import pilot
from ..discovery.index import fingerprint, read, save
from . import film, sanitation
from .pitches import propose


def compile_story(book, story, data, ranked):
    if not all(story.get(k, "").strip() for k in ("title", "hook", "why", "ending")):
        raise ValueError("A documentary needs a title, hook, rationale and ending")
    if not story["chapters"]:
        raise ValueError("Supply at least one chapter")
    moments = dict(data["moments"])
    for mid, m in book.get("moments", {}).items():
        if mid in moments:
            raise ValueError(f"Duplicate moment {mid}")
        moments[mid] = m
    beats, chapters = [], []
    opts = {}
    for c in story["chapters"]:
        section = c.get("beats")
        if "pitch" in c:
            if section is not None or c["pitch"] not in ranked:
                raise ValueError("Choose one known pitch or explicit beats per chapter")
            section = ranked[c["pitch"]]["beats"]
        if not section or not c["title"].strip() or not c["purpose"].strip():
            raise ValueError("Each chapter needs a title, purpose and evidence")
        chapters.append(
            {
                "title": c["title"],
                "purpose": c["purpose"],
                "first": len(beats),
                "cues": c.get("cues", []),
            }
        )
        for mid, direction in section:
            if mid not in moments or not direction.strip():
                raise ValueError(f"Unknown or undirected beat {mid}")
            m = moments[mid]
            if m["key"] != data["sources"][m["file"]]["key"]:
                raise ValueError(f"Stale source for {mid}")
            opt = {
                **book.get("shots", {}).get(mid, {}),
                **story.get("shots", {}).get(mid, {}),
            }
            opts[mid] = {**opt, "clean": True}
            beats.append([mid, direction])
    edit = {
        "shots": opts,
        "landscape": True,
        "font": book.get("font"),
        "serif": book.get("serif"),
        "label": story["title"],
    }
    shots = pilot.plan({**data, "moments": moments}, {"beats": beats}, edit)
    for s in shots:
        s["key"] = moments[s["id"]]["key"]
        sanitation.validate_ranges(s)
    for c in chapters:
        c["at"] = shots[c["first"]]["at"]
    shot_files = {s["layers"][0][0] for s in shots}
    for i, shot in enumerate(shots):
        if shot.get("ambience"):
            name, start = shot["ambience"]
            original = shot["layers"][0][0]
            if (
                name not in shot_files
                or data["sources"][name]["day"] != data["sources"][original]["day"]
                or start < 0
                or start + shot["frames"] / pilot.FPS
                > data["sources"][name]["duration"]
            ):
                raise ValueError("Use an in-range ambient excerpt from the same day")
        if shot.get("carry_audio"):
            if not i:
                raise ValueError("No previous audio to carry")
            prev = shots[i - 1]
            name, start, _ = prev["layers"][0]
            end = start + (prev["frames"] + shot["frames"]) / pilot.FPS
            if end > data["sources"][name]["duration"]:
                raise ValueError("Insufficient audio following previous shot")
    days = list(dict.fromkeys(x["day"] for x in data["sources"].values()))
    selected = book.get("days", days)
    used = {s["layers"][0][0] for s in shots}
    expected = {name for name, x in data["sources"].items() if x["day"] in selected}
    if not selected or set(selected) - set(days) or used - expected:
        raise ValueError("Unknown or excluded hike day")
    missing = set(selected) - {data["sources"][name]["day"] for name in used}
    if missing:
        raise ValueError(f"Missing hike days: {sorted(missing)}")
    stills = []
    for name in story.get("stills", []):
        if name not in expected or name in used:
            raise ValueError(f"Unknown, repeated or excluded still {name}")
        settings = story.get("still_edits", {}).get(name, {})
        if (
            not 0 <= settings.get("start", 0) < data["sources"][name]["duration"]
            or not 0 < settings.get("brighten", 1) <= 4
        ):
            raise ValueError("Invalid contact sheet edit")
        stills.append({**settings, "file": name, "key": data["sources"][name]["key"]})
        used.add(name)
    callbacks = []
    by_id = {s["id"]: s for s in shots}
    for mid in story.get("callbacks", []):
        if mid not in by_id or len(callbacks) >= (-len(stills)) % 8:
            raise ValueError(
                "Callbacks must use existing beats and fit the final contact sheet"
            )
        shot = by_id[mid]
        name, start, _ = shot["layers"][0]
        callbacks.append(
            {"file": name, "start": start + shot["frames"] / pilot.FPS / 2}
        )
    if story.get("complete") and expected - used:
        raise ValueError(f"Missing recordings: {sorted(expected - used)}")
    if not edit["font"] and (
        stills or any(x.get("heading") or x.get("subs") for x in shots)
    ):
        raise ValueError("Specify a font for titles or subtitles")
    for c, part in sections({"chapters": chapters, "shots": shots}):
        length = sum(x["frames"] for x in part) / pilot.FPS
        end = 0
        for cue in c["cues"]:
            if not cue["file"] or not (
                end <= cue["at"]
                and cue["seconds"] > 0
                and cue.get("start", 0) >= 0
                and cue["at"] + cue["seconds"] <= length
            ):
                raise ValueError(f"Invalid music cue in {c['title']}")
            end = cue["at"] + cue["seconds"]
    mix = story.get("mix", {})
    if not isinstance(mix, dict) or any(not -60 <= v <= 0 for v in mix.values()):
        raise ValueError("Use mix levels between -60 and 0 dB")
    return {
        "mix": mix,
        "days": selected,
        "unused": sorted(expected - used),
        "stills": stills,
        "callbacks": callbacks,
        "credit": story.get("credit"),
        "outro": story.get("outro"),
        **{k: story[k] for k in ("title", "hook", "why", "ending")},
        "chapters": chapters,
        "shots": shots,
        "edit": edit,
    }


def treatment(plan):
    def clock(seconds):
        m, s = divmod(round(seconds), 60)
        return f"{m:02}:{s:02}"

    runtime = sum(s["frames"] for s in plan["shots"]) / pilot.FPS
    runtime += 6 * math.ceil(len(plan["stills"]) / 8)
    recordings = {s["layers"][0][0] for s in plan["shots"]}
    lines = [
        f"# {plan['title']}",
        plan["hook"],
        plan["why"],
        f"**{clock(runtime)}** · {len(plan['days'])} days · {len(recordings)} moving sources · {len(plan['stills'])} stills · {len(plan['unused'])} unused recordings",
    ]
    for c, shots in sections(plan):
        lines.extend([f"## {clock(c['at'])}  {c['title']}", c["purpose"]])
        highlights = [s for s in shots if s.get("heading") or s.get("subs")]
        if not highlights:
            highlights = (
                shots
                if len(shots) <= 6
                else [shots[0], shots[len(shots) // 2], shots[-1]]
            )
        for shot in highlights:
            words = " ".join(sub[2].replace("|", " ") for sub in shot.get("subs", []))
            description = " ".join(shot.get("heading", []))
            if words:
                description += f"  “{words}”"
            lines.append(
                f"- **{clock(shot['at'])}**  {description.strip() or shot['direction']}"
            )
    if plan["stills"]:
        lines.append(
            f"## {clock(runtime - 6 * math.ceil(len(plan['stills']) / 8))}  Closing contact sheets"
        )
    lines.extend(["## Ending", plan["ending"]])
    return "\n\n".join(lines) + "\n"


def sections(plan):
    chapters = plan["chapters"]
    for i, c in enumerate(chapters):
        end = chapters[i + 1]["first"] if i + 1 < len(chapters) else len(plan["shots"])
        yield c, plan["shots"][c["first"] : end]


def render(folder, out, plan, *, retained=None):
    root = Path(read(folder / "settings.json")["input"]).expanduser().resolve()
    index = read(folder / "inventory.json", {})
    shots = plan["shots"]
    sources = {s["layers"][0][0]: s["key"] for s in shots}
    sources.update({s["file"]: s["key"] for s in plan["stills"]})
    for name, key in sources.items():
        src = (root / name).resolve()
        if not src.is_relative_to(root):
            raise ValueError("Source outside trip")
        st = src.stat()
        stamp = [str(src), st.st_size, st.st_mtime_ns, st.st_ctime_ns]
        record = index.get(name, {})
        if (record.get("stamp") != stamp or record.get("key") != key) and fingerprint(
            src
        ) != key:
            raise ValueError(f"Changed footage: {name}")
    cache = out / "cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        files = []
        for i, s in enumerate(shots):
            print(i + 1, len(shots), s["id"], flush=True)
            part = work / f"s{i}.mp4"
            cached = cache / (film.token(s, plan["edit"]) + ".mp4")
            if not cached.exists():
                film.picture(root, work, s, plan["edit"], work / "part.mp4")
                (work / "part.mp4").replace(cached)
            os.link(cached, part)
            files.append(f"file '{part.name}'\nduration {s['frames'] / pilot.FPS:.9f}")
        audit_shots = list(shots)
        for part in film.credits(root, work, plan):
            files.append(f"file '{part.name}'")
            audit_shots.append(
                {
                    "id": part.stem,
                    "credits": True,
                    "at": audit_shots[-1]["at"] + audit_shots[-1]["frames"] / pilot.FPS,
                    "frames": 180,
                }
            )
        (work / "list").write_text("\n".join(files))
        audio = cache / (film.audio_key(folder, plan) + ".raw")
        if not audio.exists():
            film.soundtrack(root, folder, work, plan, sections)
            (work / "audio.raw").replace(audio)
        os.link(audio, work / "audio.raw")
        finish(work, plan)
        report = film.audit(work / "final.mp4", audit_shots)
        visual = sanitation.check(work / "final.mp4", plan, out / "sanitation")
        report["visual_flags"] = len(visual["findings"])
        report["priority"] = visual["priority"]
        (work / "final.mp4").replace(out / "documentary.mp4")
        sanitation.review_page(visual, out / "sanitation", out / "documentary.mp4")
        save(out / "review.json", report)
        save(out / "selected.json", plan)
        completed = {cache / (film.token(s, plan["edit"]) + ".mp4") for s in shots}
        completed.add(audio)
        if retained is not None:
            retained.update(completed)
        else:
            for path in completed:
                path.unlink(missing_ok=True)


def finish(work, plan):
    meta = [";FFMETADATA1"]
    start = 0
    for c, shots in sections(plan):
        end = start + sum(s["frames"] for s in shots)
        if c is plan["chapters"][-1]:
            end += 180 * math.ceil(len(plan["stills"]) / 8)
        title = re.sub(r"([\\;=#])", r"\\\1", " ".join(c["title"].splitlines()))
        meta.extend(
            [
                "[CHAPTER]",
                f"TIMEBASE=1/{pilot.FPS}",
                f"START={start}",
                f"END={end}",
                f"title={title}",
            ]
        )
        start = end
    (work / "chapters").write_text("\n".join(meta) + "\n", encoding="utf8")
    pilot.ff(
        "-f",
        "concat",
        "-i",
        work / "list",
        "-f",
        "f32le",
        "-ar",
        pilot.RATE,
        "-ac",
        2,
        "-i",
        work / "audio.raw",
        "-f",
        "ffmetadata",
        "-i",
        work / "chapters",
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-map_chapters",
        2,
        "-c:v",
        "copy",
        "-af",
        pilot.master_filter(work / "audio.raw"),
        "-ar",
        pilot.RATE,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        work / "final.mp4",
    )


def run(args, project, *, treatment_book=None, retained=None):
    if not re.fullmatch(r"[\w][\w .-]*", args.trip):
        raise ValueError("Use a simple trip name")
    folder = project / ".hikes" / args.trip
    if args.check_film:
        if args.execute or args.writer or args.story:
            raise ValueError(
                "Run --check-film separately against the most recent render"
            )
        out = folder / "documentaries"
        selected = read(out / "selected.json")
        if not selected:
            raise ValueError("No selected film plan for this trip")
        sanitation.check(args.check_film, selected, out / "sanitation")
        return 0
    data = read(folder / "knowledge.json")
    if not data:
        raise ValueError("Run discover-stories first")
    ranked = {
        p["title"]: p for p in read(folder / "stories.json", {}).get("ranked", [])
    }
    book = (
        treatment_book
        if treatment_book is not None
        else read(folder / "documentaries.json", {})
    )
    stories = book.get("stories", [])
    if args.writer and (stories or args.execute or args.story):
        raise ValueError("Use --writer to create a new story board before selection")
    if not stories:
        if args.execute or args.story:
            raise ValueError("Plan the hike before selecting a story")
        days = book.setdefault(
            "days", list(dict.fromkeys(x["day"] for x in data["sources"].values()))
        )
        stories = propose(
            data, ranked, days, read(folder / "feedback.json", {}), args.writer
        )
        if not stories:
            raise ValueError("No documentary proposals")
        book["stories"] = stories
    out = folder / "documentaries"
    if len({s["title"] for s in stories}) != len(stories):
        raise ValueError("Duplicate documentary title")
    for s in stories:
        if args.story and s["title"] != args.story:
            continue
        plan = compile_story(book, s, data, ranked)
        slug = re.sub(r"[^\w]+", "-", s["title"]).strip("-").lower()
        dest = out / (slug + "-" + hashlib.sha256(s["title"].encode()).hexdigest()[:8])
        path = dest / "plan.json"
        if args.execute:
            if not args.story or read(path) != plan:
                raise ValueError(
                    "Plan the selected story first, then execute with --story"
                )
            if retained is None:
                render(folder, out, plan)
            else:
                render(folder, out, plan, retained=retained)
            print(out / "documentary.mp4")
            return 0
        save(path, plan)
        (dest / "treatment.md").write_text(treatment(plan), encoding="utf8")
        print(s["title"], dest / "treatment.md")
    if not read(folder / "documentaries.json", {}).get("stories"):
        save(folder / "documentaries.json", book)
    if args.story and not any(s["title"] == args.story for s in stories):
        raise ValueError("Unknown documentary title")
    return 0
