"""Content-addressed editorial exclusions. Half-open times are source milliseconds."""

from collections import defaultdict
from math import isfinite
from uuid import uuid5

from ..operations.postgres_identity import Hold
from .storage import digest

REASONS = frozenset(("lens", "gear", "unusable", "privacy", "editorial"))
STREAM = "source-exclusions-v1"


def decisions(store, assets, changes=None):
    """One atomic append per editorial batch. Never inherit decisions from media."""
    stream = uuid5(store.tenant, STREAM)
    row = store.latest(stream, STREAM)
    current = dict(row["payload"]["active"]) if row else {}
    if changes is not None:
        if not isinstance(changes, dict) or set(changes) - {"reject", "restore"}:
            raise Hold("invalid_exclusion_request")
        reject, restore = changes.get("reject", []), changes.get("restore", [])
        if (
            not isinstance(reject, list)
            or not isinstance(restore, list)
            or len(reject) + len(restore) > 256
        ):
            raise Hold("invalid_exclusion_request")
        for key in restore:
            if (
                not isinstance(key, str)
                or key not in current
                or current[key]["sha256"] not in assets
            ):
                raise Hold("unknown_exclusion")
            del current[key]
        for entry in reject:
            if not isinstance(entry, dict) or set(entry) != {
                "sha256",
                "start_ms",
                "end_ms",
                "reason",
            }:
                raise Hold("invalid_exclusion")
            sha = entry["sha256"]
            a, b = entry["start_ms"], entry["end_ms"]
            if (
                not isinstance(sha, str)
                or sha not in assets
                or type(a) is not int
                or type(b) is not int
                or not 0 <= a < b
                or not isinstance(entry["reason"], str)
                or entry["reason"] not in REASONS
            ):
                raise Hold("invalid_exclusion")
            if b > duration_ms(assets[sha], sha):
                raise Hold("invalid_exclusion")
            current[digest(entry)] = entry
        if current != (row["payload"]["active"] if row else {}):
            store.append(
                stream,
                STREAM,
                row["revision"] + 1 if row else 1,
                "decided",
                {"active": current},
            )
    return {k: current[k] for k in sorted(current) if current[k]["sha256"] in assets}


def duration_ms(path, expected):
    from math import ceil

    import av

    from ..discovery.index import fingerprint

    if path.resolve() != path or not path.is_file():
        raise Hold("unsafe_reference")
    before = fingerprint(path)
    if before != expected:
        raise Hold("source_changed")
    with av.open(str(path)) as source:
        if not source.streams.video:
            raise Hold("not_video")
        stream = source.streams.video[0]
        if not stream.duration or not stream.time_base:
            raise Hold("duration_unknown")
        result = ceil(stream.duration * stream.time_base * 1000)
    if fingerprint(path) != before:
        raise Hold("source_changed")
    return result


class Exclusions:
    def __init__(self, active):
        self.by_asset = defaultdict(list)
        for key, entry in active.items():
            if digest(entry) != key:
                raise Hold("stale_exclusions")
            self.by_asset[entry["sha256"]].append((entry["start_ms"], entry["end_ms"]))

    def overlaps(self, sha, start, end):
        if not (isfinite(start) and isfinite(end) and 0 <= start <= end):
            raise Hold("invalid_source_range")
        a = round(start * 1_000_000)
        b = max(a + 1, round(end * 1_000_000))
        return any(
            a < right * 1000 and b > left * 1000
            for left, right in self.by_asset.get(sha, ())
        )

    def filter(self, data):
        for src in data.get("sources", {}).values():
            if src["key"] in self.by_asset:
                src["frames"] = [
                    f
                    for f in src.get("frames", [])
                    if not self.overlaps(src["key"], f["time"], f["time"])
                ]
        for mid, m in list(data.get("moments", {}).items()):
            src = data["sources"][m["file"]]
            if m["key"] != src["key"]:
                raise Hold("source_changed")
            sample = m.get("frame", {}).get("time")
            if (
                sample is not None and self.overlaps(m["key"], sample, sample)
            ) or self.overlaps(
                m["key"],
                m["start"],
                max(m["end"], m["start"] + round((m["end"] - m["start"]) * 30) / 30),
            ):
                del data["moments"][mid]

    def check(self, folder, product):
        from ..discovery.pilot import FPS
        from .contracts import NARRATIVE, load
        from .critics import sequences

        if product not in NARRATIVE and product != "capsule":
            return
        data = load(folder / "knowledge.json")
        sources = data["sources"]
        if (folder / "selection.json").exists():
            inventory = load(folder / "selection.json")["sources"]
            for name, source in sources.items():
                if inventory.get(name, {}).get("sha256") != source["key"]:
                    raise Hold("source_changed")

        def verify(name, a, b):
            if self.overlaps(sources[name]["key"], a, b):
                raise Hold("rejected_footage")

        if product == "capsule":
            for name, s in sources.items():
                for f in s.get("frames", []):
                    verify(name, f["time"], f["time"])
            return
        if product == "documentary":
            doc = load(folder / "documentaries.json")
            story = next(s for s in doc["stories"] if s["title"] == doc["selected"])
            for name in story.get("stills", []):
                if sources[name]["key"] in self.by_asset:
                    raise Hold("rejected_footage")
        for shots, _ in sequences(folder, product, data):
            previous = None
            for shot in shots:
                length = shot["frames"] / FPS
                for name, start, _ in shot["layers"]:
                    verify(name, start, start + length)
                name, start, _ = shot["layers"][0]
                if shot.get("ambience"):
                    name, start = shot["ambience"]
                if shot.get("carry_audio"):
                    if not previous:
                        raise Hold("invalid_audio_cut")
                    name, start = previous
                verify(name, start, start + length)
                previous = (name, start + length)
