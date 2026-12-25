"""Local, resumable media analysis. Keep changing editorial notes outside the cache."""

import hashlib
import json
import subprocess
import sys

from memory_curator_engine.common.media import VIDEO_EXTENSIONS


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            digest.update(block)
    return digest.hexdigest()


def inventory(root, out, pattern="*", paths=None):
    files = {}
    previous = read(out / "inventory.json", {})
    for path in sorted(root.rglob(pattern) if paths is None else paths):
        if (
            not path.is_file()
            or path.suffix.lower() not in VIDEO_EXTENSIONS
            or path.name.startswith("._")
        ):
            continue
        name = path.relative_to(root).as_posix()
        stat = path.stat()
        stamp = [str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]
        old = previous.get(name, {})
        key = old["key"] if old.get("stamp") == stamp else fingerprint(path)
        files[name] = {"key": key, "stamp": stamp}
    if not files:
        raise ValueError(f"No source videos matching {pattern} in {root}")
    save(out / "inventory.json", files)
    return files


def analyze(root, out, files, stage, factory):
    worker = None
    (out / "cache" / stage).mkdir(parents=True, exist_ok=True)
    for i, (name, record) in enumerate(files.items(), 1):
        dest = out / "cache" / stage / (record["key"] + ".json")
        if dest.exists():
            continue
        if worker is None:
            worker = factory()
        print(stage, i, "/", len(files), name, flush=True)
        save(dest, worker(root / name, dest))


def speech(model_name, resources):
    if sys.platform != "darwin":
        return local_speech(model_name)
    from .av_worker import session

    request = resources.enter_context(session())
    request("speech", model_name)
    return lambda path, dest: request("transcribe", str(path.resolve()))


def local_speech(model_name):
    import imageio_ffmpeg
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel(
        model_name,
        device="cpu",
        compute_type="int8",
        cpu_threads=2,
        local_files_only=True,
    )

    def process(path, dest):
        result = subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-i",
                str(path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "-",
            ],
            check=False,
            capture_output=True,
        )
        if result.returncode:
            if b"does not contain any stream" in result.stderr:
                return {"language": None, "segments": [], "silent": True}
            raise ValueError(f"{path}: {result.stderr.decode(errors='replace')}")
        audio = np.frombuffer(result.stdout, dtype=np.float32)
        if not audio.size:
            return {"language": None, "segments": [], "silent": True}
        segments, info = model.transcribe(
            audio,
            beam_size=1,
            temperature=0.0,
            repetition_penalty=1.12,
            condition_on_previous_text=False,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 650},
        )
        return {
            "language": info.language,
            "segments": [
                [round(s.start, 2), round(s.end, 2), s.text.strip()]
                for s in segments
                if s.text.strip()
            ],
        }

    return process


def knowledge(out, files, settings, notes):
    """Bind each observation to a specific source revision and interval."""
    import re

    days = settings.get("days", {})
    missing = set(days) - files.keys()
    if missing:
        raise ValueError(f"Missing day markers: {sorted(missing)}")
    day = "Unassigned"
    seen = set()
    moments, sources, markers = {}, {}, []
    for name, record in files.items():
        day = days.get(name, day)
        key = record["key"]
        if key in seen:
            continue
        seen.add(key)
        visual = read(out / "cache/vision-v1" / (key + ".json"))
        model = settings.get("model", "tiny")
        audio = read(out / "cache" / ("speech-" + model) / (key + ".json"))
        audio["segments"] = [
            [max(0, start), min(end, visual["duration"]), text]
            for start, end, text in audio["segments"]
            if max(0, start) < min(end, visual["duration"])
        ]
        sources[name] = dict(key=key, day=day, **visual, **audio)
        for i, frame in enumerate(visual["frames"]):
            t = frame["time"]
            start = max(0, t - 4)
            end = min(visual["duration"], t + 4)
            words = " ".join(
                line for a, b, line in audio["segments"] if a < end and b > start
            )
            label = next(iter(frame["labels"]))
            moments[f"{key[:16]}-{i}"] = {
                "file": name,
                "key": key,
                "day": day,
                "start": start,
                "end": end,
                "frame": frame,
                "checked": False,
                "text": label,
                "speech": words,
            }
        for a, b, line in audio["segments"]:
            if re.search(
                r"\bday\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
                line,
                re.IGNORECASE,
            ):
                markers.append({"file": name, "start": a, "end": b, "text": line})

    for mid, note in notes.items():
        source = sources.get(note["file"])
        if not source or source["key"] != note["key"] or mid in moments:
            raise ValueError(f"Recheck source or ID for note {mid}")
        a, b = note["start"], note["end"]
        if not 0 <= a < b <= source["duration"]:
            raise ValueError(f"Invalid note interval {mid}")
        frame = min(source["frames"], key=lambda f: abs(f["time"] - (a + b) / 2))
        moments[mid] = dict(**note, day=source["day"], checked=True, frame=frame)
    return {"sources": sources, "moments": moments, "possible_announcements": markers}
