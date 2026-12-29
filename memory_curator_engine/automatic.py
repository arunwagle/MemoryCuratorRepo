"""Folder-only trip production. A reviewed plan survives re-renders."""

import hashlib
import re
import shutil
import tempfile
from collections import defaultdict
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from . import editorial, selection
from .albums import books
from .chronology import trip_timeline as timeline
from .common.media import PHOTO_EXTENSIONS, VIDEO_EXTENSIONS, inputs
from .discovery import index, pilot
from .discovery.index import read, save
from .discovery.pilot import best_font
from .documentary import hike, sanitation
from .documentary.pitches import propose
from .selected_timeline import trip
from .time_capsule import archive
from .vision import observations

WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
]


def day_number(text):
    m = re.search(
        r"\bday[ _-]*(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b",
        text.lower(),
    )
    if m:
        word = m[1]
        return int(word) if word.isdigit() else WORDS.index(word)


def days(records):
    """Use date order unless folder names or a spoken opening identify a day."""
    result = {}
    dates = {}
    for date, number in sorted(records.values(), key=lambda pair: pair[0]):
        if number:
            dates.setdefault(date.date(), number)
    for name, (date, number) in sorted(records.items(), key=lambda x: (x[1][0], x[0])):
        day = date.date()
        if number:
            dates[day] = number
        result[name] = f"Day {dates[day]}" if day in dates else day.isoformat()
    return result


def basic(path, dest):
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(path))
    frames = []
    try:
        count = int(cap.get(7))
        fps = cap.get(5)
        if not count or not fps:
            raise ValueError(f"Unreadable clip {path}")
        samples = min(count, max(3, int(count / fps / 8)))
        for i in range(samples):
            k = int(count * (i + 0.5) / samples)
            cap.set(1, k)
            ok, img = cap.read()
            if not ok:
                continue
            small = cv2.resize(img, (320, 180))
            preview = dest.with_name(f"{dest.stem}-{i}.jpg")
            cv2.imwrite(str(preview), small)
            score = min(1, float(np.std(small)) / 60)
            frames.append(
                {
                    "image": preview.name,
                    "time": k / fps,
                    "labels": {"On the way": 1},
                    "quality": score,
                }
            )
        if not frames:
            raise ValueError(f"No frames in {path}")
        return {"duration": count / fps, "frames": frames, "requested": samples}
    finally:
        cap.release()


def analyze(root, folder, paths, clock, sources):
    with ExitStack() as resources:
        return _analyze(root, folder, paths, clock, sources, resources)


def _analyze(root, folder, paths, clock, sources, resources):
    import cv2

    from .discovery.vision import vision

    files = {}
    for path in paths:
        name = path.relative_to(root).as_posix()
        stat = path.stat()
        files[name] = {
            "key": sources[name]["sha256"],
            "stamp": [str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns],
        }
    save(folder / "inventory.json", files)
    workers = {}
    warnings = []
    records = {}
    for name, record in files.items():
        path = root / name
        try:
            date = datetime.fromisoformat(clock[name]["time"])
            audio = clock[name]["audio"]
            for stage, factory in [
                ("vision-v1", vision),
                ("speech-tiny", lambda: index.speech("tiny", resources)),
            ]:
                target = folder / "cache" / stage / (record["key"] + ".json")
                if not target.exists():
                    target.parent.mkdir(exist_ok=True, parents=True)
                    if stage not in workers and (stage != "speech-tiny" or audio):
                        try:
                            workers[stage] = factory()
                        except (OSError, RuntimeError, ImportError, ValueError) as e:
                            workers[stage] = None
                            warnings.append(
                                f"{stage} unavailable, using local fallback ({type(e).__name__})"
                            )
                    worker = workers.get(stage)
                    if stage == "vision-v1":
                        try:
                            result = (worker or basic)(path, target)
                        except (OSError, RuntimeError, ValueError, cv2.error) as exc:
                            if not worker:
                                raise
                            warnings.append(
                                f"{name}: visual model failed, fallback used ({exc})"
                            )
                            result = basic(path, target)
                    else:
                        try:
                            result = (
                                worker(path, target)
                                if audio and worker
                                else {"segments": []}
                            )
                        except (RuntimeError, ValueError, OSError) as exc:
                            warnings.append(f"{name}: no transcript ({exc})")
                            result = {"segments": []}
                        result["silent"] = not audio or result.get("silent", False)
                    save(target, result)
                if stage == "speech-tiny":
                    segments = read(target)["segments"]
            duration = read(folder / "cache/vision-v1" / (record["key"] + ".json"))[
                "duration"
            ]
            segments = [
                [max(0, a), min(b, duration), text]
                for a, b, text in segments
                if max(0, a) < min(b, duration)
            ]
            explicit = day_number(name)
            spoken = next(
                (day_number(t) for a, b, t in segments if a < 30 and day_number(t)),
                None,
            )
            records[name] = (date, explicit or spoken)
        except (OSError, ValueError, cv2.error) as e:
            warnings.append(f"{name}: {e}")
    labels = days({k: v for k, v in records.items() if "sequence" not in clock[k]})
    current = {}
    for name, meta in clock.items():
        if name not in records or "sequence" not in meta:
            continue
        camera = meta["camera"]
        marker = records[name][1]
        if marker:
            current[camera] = f"Day {marker}"
        labels[name] = current.get(camera, "Camera sequence")

    if not records:
        save(folder / "analysis.json", {"warnings": warnings})
        return {"sources": {}, "moments": {}}
    settings = {"input": str(root), "days": labels, "model": "tiny"}
    save(folder / "settings.json", settings)
    data = index.knowledge(folder, {n: files[n] for n in labels}, settings, {})
    for name, source in data["sources"].items():
        source["scores"] = sources[name]["scores"]
        source["similar_to"] = sources[name].get("similar_to")
    selection.bound_previews(data, sources)
    rejected = []
    for mid, m in list(data["moments"].items()):
        f = m["frame"]
        image = cv2.imread(str(folder / "cache/vision-v1" / f["image"]))
        if image is None:
            raise ValueError(f"Missing preview for {mid}")
        row = sanitation.features(
            cv2.resize(image, (sanitation.WIDTH, sanitation.HEIGHT))
        )
        reasons = []
        if m["end"] - m["start"] < 1:
            reasons.append("too short")
        if "obstructed" in m["text"]:
            reasons.append("model obstruction flag")
        if row[3] < 8:
            reasons.append("low contrast")
        if row[0] + row[1] > 0.55:
            reasons.append("possible lens obstruction")
        if reasons:
            rejected.append({"id": mid, "reasons": reasons, "moment": m})
            del data["moments"][mid]
    save(
        folder / "selected-timeline.json",
        {"candidates": selection.selected_timeline(data), "rejected": rejected},
    )
    unused = set(data["sources"]) - {m["file"] for m in data["moments"].values()}
    warnings.extend("No suitable excerpt: " + name for name in sorted(unused))
    save(
        folder / "analysis.json",
        {
            "warnings": warnings,
            "markers": data["possible_announcements"],
            "days": labels,
        },
    )
    save(folder / "knowledge.json", data)
    return data


def reels(data, preferences):
    """Two complementary edits when there is enough distinct footage."""
    by_day = defaultdict(list)
    for key, m in data["moments"].items():
        if m.get("alternate_for"):
            continue
        by_day[m["day"]].append(key)
    moments = data["moments"]
    result = []
    for day, ids in by_day.items():
        distinct = len({moments[k]["file"] for k in ids})
        target = (distinct + 1) // 2 if distinct >= 4 else 12
        used = []
        for people, title in [(False, "The route"), (True, "Along the way")]:

            def score(key, voices=people):
                m = moments[key]
                personal = bool(m["speech"] or m.get("people_visible")) or any(
                    x in m["text"] for x in ("people", "friends", "hiker", "laughing")
                )
                return (
                    m.get("reel_rank", m["frame"]["quality"])
                    + 0.45 * (personal == voices)
                    + preferences.get(m["text"], 0)
                )

            chosen = []
            seconds = 0
            for key in sorted(ids, key=score, reverse=True):
                m = moments[key]
                if any(
                    m["key"] == prev["key"]
                    and m["start"] < prev["end"] + 0.1
                    and prev["start"] < m["end"] + 0.1
                    for prev in used + chosen
                ):
                    continue
                if sum(m["file"] == z["file"] for z in chosen) >= 2:
                    continue
                if seconds + m["end"] - m["start"] > 90:
                    continue
                chosen.append(m)
                seconds += m["end"] - m["start"]
                if len(chosen) >= 12 or (not people and len(chosen) >= target):
                    break
            if not chosen or people and len(chosen) < 2:
                continue
            used.extend(chosen)
            result.append(
                {
                    "title": f"{day} · {title}",
                    "day": day,
                    "theme": title,
                    "beats": [
                        [k, moments[k]["text"]] for k in ids if moments[k] in chosen
                    ],
                }
            )
    return result


def make_plans(folder, root, data, preferences, *, film_data=None, include_film=True):
    stories = reels(data, preferences)
    if not stories:
        raise ValueError("No usable video moments. See analysis.json")
    save(folder / "stories.json", {"ranked": stories})
    font = best_font()

    def options(mid):
        m = data["moments"][mid]
        return {
            "clean": True,
            "silent": data["sources"][m["file"]].get("silent", False),
            "level": -20 if m["speech"] else -24,
        }

    for i, s in enumerate(stories, 1):
        shots = {key: options(key) for key, _ in s["beats"]}
        if font:
            shots[next(iter(shots))].update(heading=[s["theme"]], hold=3)
        edit = {
            "title": s["title"],
            "label": f"{root.name}   /   {s['day']}",
            "font": font,
            "shots": shots,
        }
        save(folder / "reels" / f"{i:02}" / "edit.json", edit)
    if not include_film:
        return
    if film_data is not None:
        # In a combined run documentary pitches still use only wide originals.
        data = film_data
        stories = reels(data, preferences)
        if not stories:
            return
    selected = list(dict.fromkeys(s["day"] for s in stories))
    treatments = propose(data, {s["title"]: s for s in stories}, selected, {})
    # Restore capture order across cameras before selecting the treatment.
    order = {name: i for i, name in enumerate(data["sources"])}
    for story in treatments:
        for ch in story["chapters"]:
            ch["beats"].sort(key=lambda b: order[data["moments"][b[0]]["file"]])
    main = (
        treatments[0]
        if any(m["speech"] for m in data["moments"].values())
        else treatments[-1]
    )
    shots = {mid: options(mid) for mid in data["moments"]}
    if font:
        for ch in main["chapters"]:
            shots[ch["beats"][0][0]].update(
                heading=[ch["title"]], label=root.name, hold=3
            )
    save(
        folder / "documentaries.json",
        {
            "days": selected,
            "stories": treatments,
            "font": font,
            "shots": shots,
            "selected": main["title"],
        },
    )


def repair(shots, findings, options):
    """Hold a clean adjacent image for a brief obstruction at a cut. Keep sound synchronized."""
    corrections = {}
    lengths = {s["id"]: s["frames"] for s in shots if len(s["layers"]) == 1}
    for flag in findings:
        mid = flag["id"]
        if (
            flag["reason"] != "possible lens obstruction"
            or flag["score"] < 0.24
            or mid not in lengths
        ):
            continue
        opts = options.get(mid, {})
        if opts.get("edge_hold") or opts.get("keep_frames"):
            continue
        a, b, n = flag["first"], flag["last"], lengths[mid]
        limit = min(12, n // 5)
        if a <= 1 and b + 5 <= limit:
            hold = [b + 5, 0]
        elif b >= n - 2 and n - a + 4 <= limit:
            hold = [0, n - a + 4]
        else:
            continue
        options.setdefault(mid, {})["edge_hold"] = hold
        corrections[mid] = hold
    return corrections


def render_reel(folder, recipe, *, standalone=False):
    # A correction is a derived shot decision. Never rewrite the approved recipe.
    fixes = {}
    with tempfile.TemporaryDirectory(dir=recipe.parent) as scratch:
        for attempt in range(2):
            pilot.run(
                folder,
                recipe,
                standalone=standalone,
                corrections=fixes,
                scratch=Path(scratch),
            )
            shots = read(recipe.parent / "storyboard.json")
            report = sanitation.check(
                recipe.parent / "reel.mp4",
                {"shots": shots},
                recipe.parent / "sanitation",
            )
            if attempt:
                break
            fixes = repair(shots, report["findings"], read(recipe)["shots"])
            if not fixes:
                break
        save(recipe.parent / "repairs.json", fixes)


def render_documentary(folder, project):
    path = folder / "documentaries.json"
    book = read(path)
    out = folder / "documentaries"
    retained = set()
    for attempt in range(2):
        args = SimpleNamespace(
            trip=folder.name,
            story=book["selected"],
            writer=None,
            check_film=None,
            execute=False,
        )
        hike.run(args, project, treatment_book=book)
        args.execute = True
        hike.run(args, project, treatment_book=book, retained=retained)
        if attempt:
            break
        shots = read(out / "selected.json")["shots"]
        flags = read(out / "sanitation/scan.json")["findings"]
        fixes = repair(shots, flags, book["shots"])
        if not fixes:
            break
        save(out / "repairs.json", fixes)
    # Both passes succeeded. A failed pass leaves reusable intermediates for retry.
    for path in retained:
        path.unlink(missing_ok=True)


def create(
    root,
    project,
    plan_only=False,
    *,
    stage=None,
    only=None,
    reuse_analysis=False,
    scenario=False,
):
    root = root.expanduser().resolve()
    if (root / "memory_curator_engine/cli.py").is_file() or root in (
        Path.home(),
        Path(root.anchor),
    ):
        raise ValueError("Choose one trip folder, not a project or home directory.")
    paths = [
        p
        for p in inputs(root)
        if only in (None, "capsule", "intelligence")
        or (p.suffix.lower() in PHOTO_EXTENSIONS) == (only in ("albums", "slideshows"))
    ]
    if not paths:
        raise ValueError(f"No trip media in {root}")
    identity = ["selection-v3"] + [
        (str(p), p.stat().st_size, p.stat().st_mtime_ns, p.stat().st_ctime_ns)
        for p in paths
    ]
    if only:
        identity.append(only)
    key = hashlib.sha256(repr(identity).encode()).hexdigest()[:12]
    folder = project / ".hikes" / ("auto-" + key)
    if stage in ("review", "deliver") and not (folder / "brief.json").is_file():
        raise ValueError("No plan for these sources. Run the plan stage first.")
    folder.mkdir(parents=True, exist_ok=True)
    shared = project / "shared-analysis"
    if (
        reuse_analysis
        and stage == "plan"
        and shared.is_dir()
        and not (folder / "selection.json").exists()
    ):
        if shared.resolve() != shared or set(
            read(shared / "selection.json")["sources"]
        ) != {str(p.relative_to(root)) for p in paths}:
            raise ValueError("Shared analysis does not match collection")
        for path in shared.iterdir():
            path.rename(folder / path.name)
        shared.rmdir()
    print("Workspace", folder, flush=True)
    if stage == "deliver":
        files = editorial.reviewed_files(folder)
        selection.check_sources(root, folder)
        return deliver(root, folder, files, reviewed=True)
    clock_path = folder / "timeline.json"
    if not clock_path.exists():
        clock, skipped = timeline(root, paths)
        save(clock_path, {"media": clock, "warnings": skipped})
    else:
        clock = read(clock_path)["media"]
    if not clock:
        raise ValueError(f"No readable media. See {clock_path}")
    report = selection.audit(root, folder, paths, clock)
    sources = report["sources"]
    paths = [root / name for name in clock if sources[name]["status"] == "candidate"]
    if not paths:
        raise ValueError(f"No usable sources. See {folder / 'selection.json'}")
    photos = [p for p in paths if p.suffix.lower() in PHOTO_EXTENSIONS]
    videos = [p for p in paths if p.suffix.lower() in VIDEO_EXTENSIONS]
    albums = only in (None, "albums", "slideshows")
    reels_requested = only in (None, "reels")
    film = only in (None, "documentary")
    timeline_requested = only in (None, "timeline")
    capsule = only in (None, "capsule")
    book = folder / "albums/book.json"
    warnings = []
    data = read(folder / "knowledge.json", {})
    video_count = len(videos)
    if videos and not data:
        data = analyze(root, folder, videos, clock, sources)
    if videos and (stage == "plan" or stage == "review"):
        review = folder / "source-speech.json"
        if stage == "plan" and (project / review.name).exists():
            save(review, read(project / review.name))
        if review.exists():
            from .studio.speech_review import apply_review

            apply_review(data, read(review))
            save(folder / "knowledge.json", data)
    if videos and reuse_analysis and (project / "footage-exclusions.json").exists():
        from .studio.exclusions import Exclusions

        active = read(project / "footage-exclusions.json")
        Exclusions(active).filter(data)
        save(folder / "footage-exclusions.json", active)
        save(folder / "knowledge.json", data)
    if videos and stage == "plan" and data.get("sources"):
        selection.bound_previews(data, sources)
        sequence = trip.capture_order(data)
        data["sources"] = {n: data["sources"][n] for n in sequence}
        data["moments"] = dict(
            sorted(
                data["moments"].items(),
                key=lambda pair: (sequence[pair[1]["file"]], pair[1]["start"]),
            )
        )
        save(folder / "knowledge.json", data)
    intel = observations.observe(root, folder, report, data)
    for moment in data.get("moments", {}).values():
        samples = intel["sources"].get(moment["file"], {}).get("samples", [])
        moment["people_visible"] = any(
            f["time"] == moment["frame"]["time"] and (f["faces"] or f["people"])
            for f in samples
        )
    if albums and photos and not book.exists():
        try:
            save(
                book,
                books.propose(
                    root,
                    root.name,
                    photos,
                    clock,
                    sources=sources,
                    observations=intel["sources"],
                ),
            )
        except books.NoUsablePhotos as exc:
            warnings.append(str(exc))
    if scenario and not (reuse_analysis and only == "reels"):
        raise ValueError("Invalid scenario scope")
    if videos and not scenario and (timeline_requested or film or reels_requested):
        wide = (
            selection.widescreen_data(data, sources)
            if timeline_requested or film
            else None
        )
        if wide is not None:
            excluded = [
                name
                for name, source in wide["sources"].items()
                if not source["widescreen"]
            ]
            if excluded:
                save(folder / "widescreen-exclusions.json", excluded)
                warnings.append(
                    f"Excluded {len(excluded)} non-16:9 videos from timelines and documentaries. "
                    "See widescreen-exclusions.json."
                )
            if (
                timeline_requested
                and wide["moments"]
                and not (folder / "timeline/edit.json").exists()
            ):
                save(folder / "timeline/edit.json", trip.propose(wide))
            if not wide["moments"]:
                if data["moments"]:
                    warnings.append(
                        "No native widescreen moments for timeline or documentary."
                    )
                timeline_requested = film = False
        if not reels_requested:
            data = wide
        if not data["moments"]:
            warnings.append("No usable video moments. See analysis.json")
            videos = []
        elif (film or reels_requested) and not (folder / "stories.json").exists():
            make_plans(
                folder,
                root,
                data,
                read(project / ".hikes/preferences.json", {}).get("scene_weights", {}),
                film_data=wide if reels_requested else None,
                include_film=film,
            )
    if capsule and not (folder / "memories.json").exists():
        save(folder / "memories.json", {})
    warnings.extend(intel["warnings"])
    for warning in warnings:
        print("Warning:", warning)
    if stage == "plan":
        editorial.contact_sheets(folder, root, photos, data)
        save(
            folder / "brief.json",
            {
                "input": str(root),
                "scope": only or "all",
                "photos": len(photos),
                "videos": video_count,
                "day_labels": list(
                    dict.fromkeys(x["day"] for x in data.get("sources", {}).values())
                ),
                "source_report": "selection.json",
                "exact_copies": sum(
                    x["status"] == "exact_copy" for x in sources.values()
                ),
                "similar_pairs": len(report["similar_pairs"]),
                "warnings": read(clock_path)["warnings"]
                + warnings
                + report["warnings"]
                + read(folder / "analysis.json", {}).get("warnings", []),
                "preferences": read(project / ".hikes/preferences.json", {}),
                "feedback": read(folder / "feedback.json", {}),
                "contact_index": "contact-sheets/index.json",
            },
        )
        print("Editorial brief", folder / "brief.json")
    if not capsule and only != "intelligence" and not book.exists() and not videos:
        raise ValueError(f"No usable editions. Inspect {folder}")
    if not book.exists():
        photos = []
    if plan_only or stage == "plan" or only == "intelligence":
        return 0
    request = read(folder / "request.json", {}) if reuse_analysis else {}
    selection.validate_plans(
        folder,
        root,
        report,
        bool(photos),
        bool(videos) and reels_requested,
        bool(videos) and film,
        scenario=scenario,
        reel_scope=read(folder / "reel-scope.json", None)
        if reuse_analysis and only == "reels" and (folder / "reel-scope.json").is_file()
        else None,
    )
    output = {}
    if videos and timeline_requested:
        trip.validate(folder, wide)
        render_reel(folder, folder / "timeline/edit.json", standalone=True)
        output["Timeline.mp4"] = folder / "timeline/reel.mp4"
    if capsule:
        output["Time Capsule.zip"] = archive.build(root, folder, report, data, intel)

    if photos and only == "slideshows":
        from .albums.social import render as render_social

        output.update(render_social(folder, read(book), scored_only=True))
    elif photos and request.get("edition"):
        from .intent import ALBUM_FILES

        edition = request["edition"]
        name = ALBUM_FILES[edition]
        books.run(
            folder, SimpleNamespace(photos=None, execute=True, editions=(edition,))
        )
        output[name] = folder / "albums" / (edition + ".pdf")
    elif photos:
        books.run(folder, SimpleNamespace(photos=None, execute=True))
        book_plan = read(book)
        if book_plan.get("social"):
            from .albums.social import render as render_social

            output.update(render_social(folder, book_plan))
        output.update(
            {
                "Highlights.pdf": folder / "albums/short.pdf",
                "Complete.pdf": folder / "albums/complete.pdf",
            }
        )
    if videos and reels_requested:
        from .studio.framing import output_name

        for recipe in sorted((folder / "reels").glob("*/edit.json")):
            render_reel(folder, recipe)
            output[output_name(recipe, read(recipe)["title"])] = (
                recipe.parent / "reel.mp4"
            )
    if videos and film:
        render_documentary(folder, project)
        output["Documentary.mp4"] = folder / "documentaries/documentary.mp4"
    if not output:
        raise ValueError("No editions available")
    editorial.record_review(folder, output)
    if stage == "review":
        return 0
    files = editorial.reviewed_files(folder)
    selection.check_sources(root, folder)
    return deliver(root, folder, files, reviewed=True)


def deliver(root, folder, output, *, reviewed=False):
    delivery = root / "MemoryCurator Output"
    if delivery.is_symlink():
        raise ValueError("Output must be a local directory")
    delivery.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=delivery) as tmp:
        stage = Path(tmp) / "editions"
        stage.mkdir()
        for name, source in output.items():
            shutil.copyfile(source, stage / name)
        if reviewed:
            draft = read(folder / "review-draft.json")
            if set(draft["files"]) != set(output) or any(
                index.fingerprint(stage / name) != draft["files"][name]["sha256"]
                for name in output
            ):
                raise ValueError("Delivery copy differs from reviewed draft")
        for i in range(1, 10000):
            dest = delivery / f"Edition {i:02}"
            if dest.exists() or dest.is_symlink():
                continue
            stage.rename(dest)
            break
        else:
            raise ValueError("Too many existing editions")
    save(folder / "delivery.json", {"folder": str(dest), "files": list(output)})
    print("Finished", dest)
    return 0
