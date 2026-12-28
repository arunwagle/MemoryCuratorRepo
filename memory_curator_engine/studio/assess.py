"""Versioned local checks for a private edition. Never grant public approval."""

import json
from zipfile import ZipFile

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from .audio import verify_silence
from .contracts import NARRATIVE, load
from .quality import Evaluation, technical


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
        if product == "timeline" and [s["day"] for s in shots] != sorted(
            s["day"] for s in shots
        ):
            raise Hold("timeline_order")
        return {"days": len(days), "shots": len(shots)}
    if product == "albums":
        book = load(folder / "albums/book.json")
        if (
            not book["cover"]
            or not book["short"]
            or not book["complete"]
            or len(outputs) != 2
        ):
            raise Hold("incomplete_books")
        return {"sections": len(book["complete"])}
    if product != "capsule" or len(outputs) != 1:
        raise Hold("invalid_product")
    with ZipFile(next(iter(outputs.values()))) as archive:
        rows = json.loads(archive.read("search_index.json"))
        if not rows or {r["file"] for r in rows} != set(
            load(folder / "selection.json")["sources"]
        ):
            raise Hold("archive_coverage")
        return {"indexed": len(rows)}


def visual(folder, outputs):
    import av
    import numpy as np

    checked = 0
    for path in outputs.values():
        if path.suffix != ".mp4":
            continue
        scan = (
            load(path.parent / "sanitation/scan.json")
            if (path.parent / "sanitation/scan.json").exists()
            else None
        )
        if scan and scan["priority"]:
            raise Hold("visual_review_required")
        with av.open(str(path)) as media:
            step = max(1, media.streams.video[0].frames // 120)
            for i, frame in enumerate(media.decode(video=0)):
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
            "visual": visual(folder, outputs),
            "audio": audio(payload, outputs),
            "authenticity": authenticity(studio.source, folder),
        }
        for path in outputs.values():
            technical(path)
        observations["technical"] = {"decoded_outputs": len(outputs)}
        # Binary conformance only. No subjective or calibrated model score.
        checks = [
            Evaluation(name, "private-" + name + "-v1", payload["revision"], None)
            for name in observations
        ]
        return checks, observations
