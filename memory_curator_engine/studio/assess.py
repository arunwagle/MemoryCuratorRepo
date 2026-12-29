"""Versioned local checks for a private edition. Never grant public approval."""

import json
from zipfile import ZipFile

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from .audio import verify_silence
from .contracts import NARRATIVE, load
from .quality import Evaluation


def narrative(folder, payload, outputs):
    if payload["first_cut"]:
        raise Hold("first_cut_requires_editor")
    product = payload["product"]
    if product in NARRATIVE:
        shots = load(folder / "render-plan.json")["shots"]
        observations = load(folder / "story-proposal.json")["observations"]
        days = {s["day"] for s in shots}
        if not days or {s["day"] for s in shots if s["id"] in observations} != days:
            raise Hold("unreviewed_day")
        if product == "reels" and (folder / "request.json").exists():
            from .scenario import validate

            if len(outputs) != 1:
                raise Hold("scenario_output_mismatch")
            measured = validate(folder)
            import av

            with av.open(str(next(iter(outputs.values())))) as media:
                stream = media.streams.video[0]
                if (
                    abs(float(stream.duration * stream.time_base) - measured["seconds"])
                    > 0.1
                ):
                    raise Hold("render_duration_mismatch")
            return measured
        if product == "timeline":
            import re

            labels = [s["day"] for s in shots]
            changes = [d for i, d in enumerate(labels) if i == 0 or d != labels[i - 1]]
            if len(changes) != len(days) or (
                all(re.fullmatch(r"Day [0-9]+", d) for d in changes)
                and changes != sorted(changes, key=lambda d: int(d.split()[1]))
            ):
                raise Hold("timeline_order")
        render_plan = load(folder / "render-plan.json")
        framing = render_plan.get("reel_framing", {})
        planned = render_plan.get("measurements")
        if planned:
            import av

            from .contracts import digest
            from .critics import review

            measured = review(folder, product)
            if digest(measured) != digest(planned):
                raise Hold("direction_changed")
            actual = []
            for _, path in sorted(outputs.items()):
                with av.open(str(path)) as media:
                    stream = media.streams.video[0]
                    actual.append(float(stream.duration * stream.time_base))
            if len(actual) != len(measured["durations"]) or any(
                abs(a - b) > 0.1 for a, b in zip(actual, measured["durations"])
            ):
                raise Hold("render_duration_mismatch")
            return {**measured, **({"reel_framing": framing} if framing else {})}
        return {
            "days": len(days),
            "shots": len(shots),
            **({"reel_framing": framing} if framing else {}),
        }
    if product in ("albums", "slideshows"):
        book = load(folder / "albums/book.json")
        if (
            not book["cover"]
            or not book["short"]
            or not book["complete"]
            or (product == "slideshows" and "motion" not in book)
        ):
            raise Hold("incomplete_books")
        from ..albums.social import (
            FPS,
            HOLD,
            MOVIE,
            chapters,
        )
        from ..albums.social import outputs as social_outputs

        extra = social_outputs(book) if product == "albums" else []
        scored = {}
        if "motion" in book:
            from ..albums.motion import critique

            scored = critique(folder, book)
            if scored != load(folder / "compiled-critique.json"):
                raise Hold("stale_assessment")
        expected = (
            {"Complete.pdf", "Highlights.pdf", *extra, *scored}
            if product == "albums"
            else set(scored)
        )
        if product == "albums" and (folder / "request.json").exists():
            from ..intent import ALBUM_FILES

            edition = load(folder / "request.json")["edition"]
            if extra or scored:
                raise Hold("album_only_requested")
            expected = {ALBUM_FILES[edition]}
        if set(outputs) != expected:
            raise Hold("incomplete_books")
        result = {"sections": len(book["complete"])}
        if extra or scored:
            import av

            count = sum(len(s["photos"]) for s in chapters(book))
            if extra:
                result.update(carousel_pages=len(extra) - 1, slideshow_photos=count)
                with av.open(str(outputs[MOVIE])) as media:
                    stream = media.streams.video[0]
                    if stream.frames != count * HOLD or stream.average_rate != FPS:
                        raise Hold("incomplete_slideshow")
            for name, cut in scored.items():
                with av.open(str(outputs[name])) as media:
                    video = media.streams.video[0]
                    track = media.streams.audio[0]
                    if (
                        video.average_rate != FPS
                        or video.frames != cut["frames"]
                        or abs(
                            float(track.duration * track.time_base) - video.frames / FPS
                        )
                        > 0.05
                    ):
                        raise Hold("incomplete_slideshow")
            if scored:
                result.update(scored_shows=scored)
        return result
    if product != "capsule" or len(outputs) != 1:
        raise Hold("invalid_product")
    with ZipFile(next(iter(outputs.values()))) as archive:
        rows = json.loads(archive.read("search_index.json"))
        if not rows or {r["file"] for r in rows} != set(
            load(folder / "selection.json")["sources"]
        ):
            raise Hold("archive_coverage")
        return {"indexed": len(rows)}


def visual(folder, outputs, *, reels=False):
    import av
    import numpy as np

    from .framing import check_frame

    checked = 0
    for name, path in outputs.items():
        if path.suffix != ".mp4":
            continue
        # Muting produces a separate MP4. Keep the original picture scan bound
        # to that source, and decode the delivered derivative independently.
        picture = path
        if (folder / "review-draft.json").is_file():
            record = load(folder / "review-draft.json")["files"][name]
            picture = folder / record["path"]
            if (
                picture.resolve() != picture
                or not picture.is_relative_to(folder)
                or (picture != path and fingerprint(picture) != record["sha256"])
            ):
                raise Hold("derivative_changed")
        scan_path = picture.parent / "sanitation/scan.json"
        if (
            (folder / "direction.json").is_file() or (folder / "request.json").is_file()
        ) and not scan_path.is_file():
            raise Hold("missing_visual_evidence")
        scan = load(scan_path) if scan_path.is_file() else None
        if scan and scan["priority"]:
            from .visual_review import RECORD, inspect

            if not (folder / RECORD).is_file():
                raise Hold("visual_review_required")
            inspect(folder, picture, scan)
        with av.open(str(path)) as media:
            media.streams.video[0].codec_context.thread_count = 3
            media.streams.video[0].codec_context.thread_type = "AUTO"
            if scan and scan["frames"] != media.streams.video[0].frames:
                raise Hold("incomplete_visual_scan")
            step = max(1, media.streams.video[0].frames // 120)
            for i, frame in enumerate(media.decode(video=0)):
                if reels:
                    check_frame(frame)
                    checked += 1
                    continue
                if i % step:
                    continue
                pixels = frame.reformat(
                    width=160, height=90, format="gray"
                ).to_ndarray()
                if (
                    pixels[:, 30:-30].mean() > 35
                    and max(
                        np.percentile(pixels[:, :6], 95),
                        np.percentile(pixels[:, -6:], 95),
                    )
                    < 10
                ):
                    raise Hold("pillarbox_detected")
                checked += 1
    if not checked:
        from PIL import Image

        sheets = {
            r["sheet"] for r in load(folder / "contact-sheets/index.json").values()
        }
        for sheet in sheets:
            p = folder / "contact-sheets" / sheet
            if p.resolve() != p or p.parent != folder / "contact-sheets":
                raise Hold("invalid_sheet")
            with Image.open(p) as image:
                image.verify()
        if not sheets:
            raise Hold("missing_visual_evidence")
        return {"contact_sheets": len(sheets)}
    return {"sampled_frames": checked}


def audio(payload, outputs):
    import av
    import numpy as np

    checked = 0
    for name, path in outputs.items():
        if path.suffix != ".mp4":
            continue
        decision = payload["audio"][name]
        if decision["treatment"] == "mute":
            verify_silence(path, decision["windows"])
        with av.open(str(path)) as media:
            if len(media.streams.audio) > 1:
                raise Hold("audio_stream_count")
            if not media.streams.audio:
                continue
            for frame in media.decode(audio=0):
                values = frame.to_ndarray()
                if not np.isfinite(values).all() or (
                    decision["treatment"] == "silent" and np.any(values)
                ):
                    raise Hold("audio_mismatch")
                checked += frame.samples
    return {"decoded_samples": checked, "applicable": bool(payload["audio"])}


def authenticity(source, folder):
    assets = load(folder / "evidence-catalog.json")["assets"]
    checked = 0
    for name, entry in assets.items():
        path = source / name
        if not path.is_relative_to(source) or path.resolve() != path:
            raise Hold("unsafe_reference")
        if entry["sha256"]:
            if fingerprint(path) != entry["sha256"]:
                raise Hold("source_changed")
            checked += 1
    if not checked:
        raise Hold("unverified_source")
    return {"source_matches": checked}


def evaluate(studio, key, product, row):
    payload = row["payload"]
    with studio.workspace(key, product) as work:
        outputs = studio._verify(work, payload)
        folder = work / ".hikes" / payload["workspace"]
        observations = {
            "narrative": narrative(folder, payload, outputs),
            "visual": visual(folder, outputs, reels=product == "reels"),
            "audio": audio(payload, outputs),
            "authenticity": authenticity(studio.source, folder),
        }
        # Studio._verify already decoded every output under the same lock.
        observations["technical"] = {"decoded_outputs": len(outputs)}
        # Binary conformance only. No subjective or calibrated model score.
        checks = [
            Evaluation(name, "private-" + name + "-v1", payload["revision"], None)
            for name in observations
        ]
        return checks, observations
