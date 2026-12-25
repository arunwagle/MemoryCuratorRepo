"""Normalize camera clocks before mixing images and clips from different devices."""

import itertools
import re
import sys
from collections import Counter
from datetime import datetime, timezone

from .common.media import PHOTO_EXTENSIONS


def parse(value):
    value = re.sub(r"^(\d{4}):(\d\d):(\d\d)", r"\1-\2-\3", str(value).strip())
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.year > 1904:
            return stamp
    except ValueError:
        pass


def capture(path):
    if path.suffix.lower() in PHOTO_EXTENSIONS:
        from PIL import Image
        from pillow_heif import register_heif_opener

        register_heif_opener()
        with Image.open(path) as image:
            exif = image.getexif()
            tags = exif.get_ifd(34665)
            for key, offset, subsec in [
                (36867, 36881, 37521),
                (36868, 36882, 37522),
                (306, 36880, 37520),
            ]:
                raw = str(tags.get(key) or exif.get(key) or "")
                stamp = parse(raw)
                if stamp:
                    fraction = str(tags.get(subsec, ""))
                    if fraction.isdigit():
                        stamp = stamp.replace(
                            microsecond=int(fraction[:6].ljust(6, "0"))
                        )
                    zone = tags.get(offset) or exif.get(offset)
                    if zone and stamp.tzinfo is None:
                        stamp = parse(stamp.isoformat() + str(zone)) or stamp
                    return (
                        stamp,
                        "EXIF" if key != 306 else "image modification tag",
                        None,
                    )
    else:
        import av

        with av.open(str(path)) as clip:
            audio = bool(clip.streams.audio)
            sources = [clip.metadata, *[s.metadata for s in clip.streams.video]]
            for tag in ("com.apple.quicktime.creationdate", "creation_time"):
                for source in sources:
                    stamp = parse(source.get(tag))
                    if stamp:
                        return stamp, tag, audio
    match = re.search(
        r"(?<!\d)((?:19|20)\d{2})[-_]?(\d{2})[-_]?(\d{2})[T _-]?(\d{2})[-_]?(\d{2})[-_]?(\d{2})(?!\d)",
        path.stem,
    )
    if match:
        try:
            return (
                datetime(*map(int, match.groups())),
                "filename",
                None if path.suffix.lower() in PHOTO_EXTENSIONS else audio,
            )
        except ValueError:
            pass
    return (
        datetime.fromtimestamp(path.stat().st_mtime),
        "file modification time",
        None if path.suffix.lower() in PHOTO_EXTENSIONS else audio,
    )


def trip_timeline(root, paths):
    if sys.platform == "darwin" and any(
        p.suffix.lower() not in PHOTO_EXTENSIONS for p in paths
    ):
        from .discovery.av_worker import session

        with session() as request:
            return request(
                "timeline", str(root), [str(p.relative_to(root)) for p in paths]
            )
    return timeline(root, paths)


def timeline(root, paths):
    items = []
    warnings = []
    for path in paths:
        name = path.relative_to(root).as_posix()
        try:
            stamp, source, audio = capture(path)
        except (ValueError, OSError) as exc:
            warnings.append(f"Skipped {name}: {exc}")
            continue
        items.append((stamp, name, source, audio))
    # The generic video creation_time is often UTC. Prefer offsets recorded by
    # local cameras on the same date, preserving wall time for unzoned cameras.
    offsets = Counter()
    by_date = {}
    for stamp, _, source, _ in items:
        if stamp.tzinfo and (
            source != "creation_time" or stamp.utcoffset().total_seconds() != 0
        ):
            offsets[stamp.utcoffset()] += 1
            by_date.setdefault(stamp.date(), Counter())[stamp.utcoffset()] += 1
    result = {}
    for stamp, name, source, audio in items:
        local = stamp
        if stamp.tzinfo and offsets:
            zone = by_date.get(stamp.date(), offsets).most_common(1)[0][0]
            local = stamp.astimezone(timezone(zone))
        result[name] = {
            "time": local.replace(tzinfo=None).isoformat(timespec="microseconds"),
            "recorded": stamp.isoformat(),
            "source": source,
            "audio": audio,
            "kind": "photo" if audio is None else "video",
        }
    for origin in ("file modification time", "image modification tag"):
        count = sum(r["source"] == origin for r in result.values())
        if count:
            warnings.append(
                f"{count} files rely on {origin}. Check timing against adjacent shots."
            )
    return camera_order(result, warnings), warnings


def camera_order(result, warnings):
    """Quik exports may have conversion time in reverse recording order."""
    from pathlib import Path

    cameras = {}
    for name, item in result.items():
        path = Path(name)
        match = re.fullmatch(r"G[HX](\d\d)(\d{4})", path.stem, re.IGNORECASE)
        if match and item["kind"] == "video":
            cameras.setdefault(str(path.parent), []).append(
                (int(match[2]), int(match[1]), name)
            )
    for parent, rows in cameras.items():
        rows.sort()
        # Count inversions over the whole sequence. Parallel exports and
        # missing tags can scramble adjacent files even when the trend is clear.
        times = [
            result[name]["time"]
            for _, _, name in rows
            if result[name].get("source") != "file modification time"
        ]
        if len(times) < 4:
            times = [result[name]["time"] for _, _, name in rows]
        if len(times) < 4:
            continue
        sample = times[:: max(1, len(times) // 96)]
        pairs = len(sample) * (len(sample) - 1) // 2
        if sum(a > b for a, b in itertools.combinations(sample, 2)) < 0.8 * pairs:
            continue
        warnings.append(
            f"{parent} has reversed GoPro dates. Camera sequence retained separately. Exact cross-camera timing is unknown."
        )
        for i, (_, _, name) in enumerate(rows):
            result[name].update(sequence=i, camera=parent)
    return dict(
        sorted(
            result.items(),
            key=lambda pair: (
                (1, pair[1]["camera"], pair[1]["sequence"])
                if "sequence" in pair[1]
                else (0, pair[1]["time"], pair[0])
            ),
        )
    )
