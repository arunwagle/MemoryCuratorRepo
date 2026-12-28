"""Audio assessment boundary. Evidence is untrusted data, never executable input."""

import re
import subprocess
import tempfile
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Protocol

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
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
    turns = model.transcribe(source)
    result = []
    for index, turn in enumerate(turns):
        if (
            turn.source != original
            or not 0 <= turn.start < turn.end
            or not 0 <= turn.confidence <= 1
        ):
            raise Hold("unbound_audio_evidence")
        labels = set(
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


def direct(path, work, model):
    """Plan against the finished mix so repeated shots are assessed independently."""
    import av
    import numpy as np

    with av.open(str(path)) as container:
        if not container.streams.audio:
            return {"treatment": "silent"}
        if len(container.streams.audio) != 1:
            raise Hold("audio_stream_count")
        audible = False
        duration = 0.0
        for frame in container.decode(audio=0):
            if frame.pts is None:
                raise Hold("unknown_audio_timebase")
            duration = (
                float(frame.pts * frame.time_base) + frame.samples / frame.sample_rate
            )
            samples = frame.to_ndarray()
            if not np.isfinite(samples).all():
                raise Hold("invalid_samples")
            audible = audible or bool(np.any(samples))
    if duration <= 0:
        raise Hold("audio_decode")
    if not audible:
        return {"treatment": "silent"}
    if model is None:
        raise Hold("audio_model_required")
    turns = analyze(path, model)
    if not turns:
        raise Hold("audio_review")
    windows = redactions(turns, duration, "private")
    decision = {"treatment": "retain", "model": model.version}
    if windows:
        name = fingerprint(path) + ".mp4"
        with tempfile.TemporaryDirectory(dir=work) as tmp:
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
