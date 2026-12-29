"""Separate mandatory assessments bound to exact derivative bytes."""

from dataclasses import dataclass
from math import isfinite
from zipfile import ZipFile

from ..operations.postgres_identity import Hold

DIMENSIONS = ("narrative", "visual", "audio", "authenticity", "technical")


@dataclass(frozen=True)
class Evaluation:
    dimension: str
    assessor: str
    revision: str
    score: int | None
    blocking: bool = False


def require_quality(revision, evaluations, *, measurements=None):
    if len(evaluations) != len(DIMENSIONS) or {e.dimension for e in evaluations} != set(
        DIMENSIONS
    ):
        raise Hold("missing_assessment")
    if len({e.assessor.strip().casefold() for e in evaluations}) != len(DIMENSIONS):
        raise Hold("assessment_independence")
    for e in evaluations:
        if (
            not e.assessor.strip()
            or e.revision != revision
            or e.blocking is not False
            or (
                not (type(e.score) is int and 80 <= e.score <= 100)
                and not (
                    e.score is None
                    and measurements is not None
                    and measurements.get(e.dimension)
                    and e.assessor == "private-" + e.dimension + "-v1"
                )
            )
        ):
            raise Hold("quality_hold")


def technical(path, *, slideshow=False, scored=False, reel_landscape=None):
    if path.suffix == ".jpg":
        from PIL import Image

        with Image.open(path) as im:
            if (
                im.format != "JPEG"
                or im.size != (1080, 1350)
                or im.mode != "RGB"
                or im.getexif()
            ):
                raise Hold("invalid_carousel")
            im.load()
        return
    if path.suffix == ".pdf":
        with path.open("rb") as f:
            if f.read(5) != b"%PDF-":
                raise Hold("invalid_pdf")
            f.seek(-32, 2)
            if b"%%EOF" not in f.read():
                raise Hold("incomplete_pdf")
    elif path.suffix == ".zip":
        with ZipFile(path) as archive:
            if archive.testzip() or "search_index.json" not in archive.namelist():
                raise Hold("invalid_capsule")
    elif path.suffix == ".mp4":
        import av

        with av.open(str(path)) as media:
            stream = media.streams.video[0]
            stream.codec_context.thread_count = 3
            stream.codec_context.thread_type = "AUTO"
            if slideshow:
                if (
                    (stream.codec_context.width, stream.codec_context.height)
                    != (1080, 1920)
                    or stream.codec_context.name != "h264"
                    or len(media.streams.video) != 1
                    or len(media.streams.audio) != int(scored)
                    or (scored and media.streams.audio[0].codec_context.name != "aac")
                ):
                    raise Hold("invalid_slideshow")
            elif reel_landscape is not None:
                expected = (1920, 1080) if reel_landscape else (1080, 1920)
                if (
                    type(reel_landscape) is not bool
                    or (stream.codec_context.width, stream.codec_context.height)
                    != expected
                    or stream.codec_context.name != "h264"
                    or len(media.streams.video) != 1
                    or len(media.streams.audio) != 1
                    or media.streams.audio[0].codec_context.name != "aac"
                ):
                    raise Hold("frame_coverage")
            elif stream.codec_context.width * 9 != stream.codec_context.height * 16:
                raise Hold("frame_coverage")
            frames = sum(1 for _ in media.decode(video=0))
            if not frames or frames != stream.frames:
                raise Hold("decode_failure")
    else:
        raise Hold("unsupported_derivative")


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    language: str
    speaker: str
    labels: tuple[str, ...]


def redactions(segments, duration, audience):
    """Turn independently labeled multilingual evidence into merged mute intervals."""
    if (
        audience not in ("private", "family", "public")
        or not isfinite(duration)
        or duration <= 0
    ):
        raise Hold("invalid_audience")
    intervals = []
    for segment in sorted(segments, key=lambda s: s.start):
        if not (
            segment.language
            and segment.speaker
            and 0 <= segment.start < segment.end <= duration
        ):
            raise Hold("incomplete_audio_evidence")
        labels = set(segment.labels)
        if (
            labels - {"profanity", "personal", "sensitive", "uncertain"}
            or "uncertain" in labels
        ):
            raise Hold("audio_review")
        if labels.intersection({"personal", "sensitive"}) or (
            "profanity" in labels and audience != "private"
        ):
            start = max(0, segment.start - 0.1)
            end = min(duration, segment.end + 0.1)
            if intervals and intervals[-1][1] >= start:
                intervals[-1] = (intervals[-1][0], max(end, intervals[-1][1]))
            else:
                intervals.append((start, end))
    return tuple(intervals)
