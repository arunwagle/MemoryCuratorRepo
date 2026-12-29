"""Audio assessment boundary. Evidence is untrusted data, never executable input."""

import hashlib
import re
import subprocess
from dataclasses import dataclass
from math import ceil, isfinite
from pathlib import Path
from typing import Protocol

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from ..operations.scratch import temporary
from .quality import Segment, redactions


@dataclass(frozen=True)
class Utterance:
    source: str
    start: float
    end: float
    language: str
    speaker: str
    confidence: float
    transcript: str
    overlap: bool = False


class SpeechModel(Protocol):
    version: str

    def transcribe(self, source: Path) -> tuple[Utterance, ...]: ...
    def classify(
        self,
        previous: Utterance | None,
        current: Utterance,
        following: Utterance | None,
    ) -> tuple[str, ...]: ...


def analyze(source, model: SpeechModel):
    original = fingerprint(source)
    from .listening import screen

    turns = tuple(model.transcribe(source))
    reports = screen(
        [{"start": t.start, "end": t.end, "text": t.transcript} for t in turns]
    )
    result = []
    for index, turn in enumerate(turns):
        if (
            turn.source != original
            or not 0 <= turn.start < turn.end
            or not 0 <= turn.confidence <= 1
        ):
            raise Hold("unbound_audio_evidence")
        flags = set(reports[index]["flags"])
        if reports[index]["code_switch"]:
            flags.add("uncertain")
        if "overlap" in flags:
            flags.remove("overlap")
            flags.add("uncertain")
        labels = flags | set(
            model.classify(
                turns[index - 1] if index else None,
                turn,
                turns[index + 1] if index + 1 < len(turns) else None,
            )
        )
        if (
            turn.overlap
            or turn.confidence < 0.85
            or not re.fullmatch(r"speaker-[0-9]+", turn.speaker)
        ):
            labels.add("uncertain")
        if re.search(r"\b[\w.+-]+@[\w.-]+\.\w+|(?:\d[ .()-]*){7,}", turn.transcript):
            labels.add("personal")
        result.append(
            Segment(
                turn.start, turn.end, turn.language, turn.speaker, tuple(sorted(labels))
            )
        )
    if fingerprint(source) != original:
        raise Hold("source_changed")
    return tuple(result)


@dataclass(frozen=True)
class Cut:
    start: float
    end: float
    output: float
    rate: float = 1


def map_cuts(segments, cuts, duration, audience):
    mapped = []
    for cut in cuts:
        if (
            not all(isfinite(v) for v in (cut.rate, cut.start, cut.end, cut.output))
            or cut.rate <= 0
            or not 0 <= cut.start < cut.end
            or cut.output < 0
        ):
            raise Hold("invalid_audio_cut")
        for s in segments:
            a, b = max(cut.start, s.start), min(cut.end, s.end)
            if a < b:
                mapped.append(
                    Segment(
                        cut.output + (a - cut.start) / cut.rate,
                        cut.output + (b - cut.start) / cut.rate,
                        s.language,
                        s.speaker,
                        s.labels,
                    )
                )
    return redactions(mapped, duration, audience)


def verify_silence(path, intervals):
    import av
    import numpy as np

    covered = [a for a, _ in intervals]
    with av.open(str(path)) as container:
        if len(container.streams.audio) != 1:
            raise Hold("audio_stream_count")
        for frame in container.decode(audio=0):
            if frame.pts is None:
                raise Hold("unknown_audio_timebase")
            start = float(frame.pts * frame.time_base)
            end = start + frame.samples / frame.sample_rate
            for i, (a, b) in enumerate(intervals):
                left, right = max(a, start), min(b, end)
                if right <= left:
                    continue
                if left > covered[i] + 0.001:
                    raise Hold("audio_gap")
                values = frame.to_ndarray()
                if not frame.format.is_planar:
                    values = values.reshape(-1, len(frame.layout.channels)).T
                piece = values[
                    :,
                    round((left - start) * frame.sample_rate) : round(
                        (right - start) * frame.sample_rate
                    ),
                ]
                if piece.size and (
                    not np.isfinite(piece).all()
                    or np.abs(piece.astype(float)).max() > 1e-5
                ):
                    raise Hold("redaction_leak")
                covered[i] = max(covered[i], right)
    if any(
        right - end > 0.001 for end, (_, right) in zip(covered, intervals, strict=True)
    ):
        raise Hold("incomplete_audio")


def mute(source, destination, intervals):
    """Use padded mute windows and verify the final decoded AAC representation."""
    import imageio_ffmpeg

    if destination.exists() or destination.is_symlink() or not intervals:
        raise Hold("invalid_derivative")
    before = fingerprint(source)
    filters = []
    for start, end in intervals:
        if not 0 <= start < end or not isfinite(end):
            raise Hold("invalid_audio_interval")
        filters.append(
            f"volume=0:enable='between(t,{max(0, start - 0.08):.6f},{end + 0.08:.6f})'"
        )
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-nostdin",
            "-n",
            "-v",
            "error",
            "-i",
            source,
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-c:v",
            "copy",
            "-af",
            ",".join(filters),
            "-c:a",
            "aac",
            destination,
        ],
        timeout=300,
        capture_output=True,
        check=True,
    )
    verify_silence(destination, intervals)
    if before != fingerprint(source):
        raise Hold("source_changed")
    return fingerprint(destination)


def reviewed_segments(review, mix, duration):
    """A trusted editor must account for every millisecond of the final mix."""
    if (
        not isinstance(review, dict)
        or type(review.get("schema")) is not int
        or review.get("schema") != 1
        or review.get("mix") != mix
        or review.get("method") != "full-listen"
    ):
        raise Hold("unbound_audio_review")
    cursor = 0
    turns = []
    if not isinstance(review.get("spans"), list):
        raise Hold("invalid_audio_review")
    for item in review.get("spans", []):
        if not isinstance(item, dict):
            raise Hold("invalid_audio_review")
        end = item.get("end_ms")
        kind = item.get("kind")
        language = item.get("language")
        speaker = item.get("speaker", "unknown")
        if not isinstance(speaker, str) or not re.fullmatch(
            r"unknown|speaker-[1-9][0-9]?", speaker
        ):
            raise Hold("invalid_audio_review")
        if (
            type(end) is not int
            or not cursor < end <= ceil(duration * 1000)
            or kind
            not in ("ambience", "clear", "profanity", "sensitive", "mask-overlap")
            or not isinstance(language, str)
            or not re.fullmatch("[a-z]{2,3}", language)
            or (kind in ("clear", "profanity") and language in ("und", "zxx"))
        ):
            raise Hold("invalid_audio_review")
        flags = {
            "profanity": ("profanity",),
            "sensitive": ("sensitive",),
            "mask-overlap": ("sensitive",),
        }.get(kind, ())
        turns.append(
            Segment(
                cursor / 1000,
                min(end / 1000, duration),
                language,
                speaker if speaker != "unknown" else "editor-reviewed",
                flags,
            )
        )
        cursor = end
    if cursor != ceil(duration * 1000):
        raise Hold("incomplete_audio_review")
    return turns


def output_names(folder, product):
    from .contracts import load

    names = ["Timeline.mp4"]
    if product == "reels":
        names = []
        for recipe in sorted(folder.glob("reels/*/edit.json")):
            title = re.sub(r"[^\w .-]+", " ", load(recipe)["title"]).strip()[:90]
            names.append(f"{recipe.parent.name} - {title}.mp4")
    return names


def preflight_reviews(folder, product, reviews):
    """Reject malformed or stale coverage early. The export still needs an exact mix match."""
    from ..discovery.pilot import FPS
    from .contracts import load
    from .critics import sequences

    if not isinstance(reviews, dict):
        raise Hold("invalid_audio_review")
    if product not in ("timeline", "reels") or not reviews:
        return
    names = output_names(folder, product)
    if set(reviews) - set(names):
        raise Hold("invalid_audio_review")
    plans = sequences(folder, product, load(folder / "knowledge.json"))
    for name, (shots, _) in zip(names, plans, strict=True):
        if name not in reviews:
            continue  # Silent exports and model-checked mixes are resolved after encoding.
        item = reviews[name]
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("mix"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", item["mix"])
        ):
            raise Hold("invalid_audio_review")
        spans = item.get("spans")
        if not isinstance(spans, list) or not spans or not isinstance(spans[-1], dict):
            raise Hold("invalid_audio_review")
        end = spans[-1].get("end_ms")
        seconds = sum(s["frames"] for s in shots) / FPS
        # Permit encoder padding here only. direct() compares the decoded export exactly.
        if type(end) is not int or abs(end - seconds * 1000) > 101:
            raise Hold("incomplete_audio_review")
        reviewed_segments(item, item["mix"], (end - 0.5) / 1000)


def inspect_mix(path):
    """Bind the complete decoded mix, including channel layout and sample timing."""
    import av
    import numpy as np

    mix = hashlib.sha256()
    with av.open(str(path)) as container:
        if not container.streams.audio:
            return None, 0, False
        if len(container.streams.audio) != 1:
            raise Hold("audio_stream_count")
        audible = False
        duration = 0.0
        for frame in container.decode(audio=0):
            if frame.pts is None:
                raise Hold("unknown_audio_timebase")
            timestamp = float(frame.pts * frame.time_base)
            if abs(timestamp - duration) > max(0.001, 1 / frame.sample_rate):
                raise Hold("audio_discontinuity")
            duration = timestamp + frame.samples / frame.sample_rate
            samples = frame.to_ndarray()
            mix.update(
                str(
                    (
                        frame.pts,
                        str(frame.time_base),
                        frame.sample_rate,
                        frame.samples,
                        frame.layout.name,
                    )
                ).encode()
            )
            mix.update(samples.tobytes())
            if not np.isfinite(samples).all():
                raise Hold("invalid_samples")
            audible = audible or bool(np.any(samples))
    if duration <= 0:
        raise Hold("audio_decode")
    return mix.hexdigest(), duration, audible


def direct(path, work, model, *, review=None, audience="private"):
    """Plan against the finished mix so repeated shots are assessed independently."""
    mix, duration, audible = inspect_mix(path)
    if not audible:
        if review is not None:
            raise Hold("unbound_audio_review")
        return {"treatment": "silent"}
    if review is not None:
        turns = reviewed_segments(review, mix, duration)
        version = "editor-full-listen-v1"
    elif model is None:
        raise Hold("audio_model_required")
    else:
        turns = analyze(path, model)
        version = model.version
    if not turns:
        raise Hold("audio_review")
    windows = redactions(turns, duration, audience)
    decision = {"treatment": "retain", "model": version}
    if windows:
        name = fingerprint(path) + ".mp4"
        with temporary(work) as (tmp, _):
            result = Path(tmp) / name
            mute(path, result, windows)
            result.replace(work / name)
        decision.update(treatment="mute", file=name, windows=windows)
    return decision


def verified_mix(path, work, decision):
    if decision["treatment"] == "mute":
        replacement = work / decision["file"]
        if replacement.parent != work or replacement.resolve() != replacement:
            raise Hold("unsafe_audio")
        verify_silence(replacement, decision["windows"])
        return replacement
    if decision["treatment"] not in ("silent", "retain"):
        raise Hold("unverified_mix")
    return path
