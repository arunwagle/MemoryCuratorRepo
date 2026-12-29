"""Direct one story per book day and bind each cut to its reviewed score."""

import hashlib
import os
import re
import subprocess
import wave
from pathlib import Path

from ..discovery.index import fingerprint
from .social import FPS, HOLD, chapters

OVERVIEW = "Floating photos - Overview.mp4"


def direct(book, tracks, *, selections=None, captions=None):
    """Propose chronological acts, preserving first and last moments on long days."""
    days = book["complete"]
    if len(tracks) != len(days) + 1:
        raise ValueError("Supply a distinct score per day and overview")
    cuts = []
    for i, day in enumerate(days):
        photos = day["photos"]
        if selections is not None:
            photos = selections[i]
        elif len(photos) > 24:
            photos = [photos[round(j * (len(photos) - 1) / 23)] for j in range(24)]
        n = len(photos)
        parts = max(1, (n + 3) // 4)
        acts = []
        for j in range(parts):
            group = photos[j * n // parts : (j + 1) * n // parts]
            acts.append(
                {
                    "title": day["title"],
                    "caption": captions[i][j]
                    if captions
                    else f"Day {i + 1}   /   {j + 1:02} of {parts:02}",
                    "photos": group,
                }
            )
        cuts.append({"day": i + 1, "acts": acts, "score": tracks[i + 1]})
    return {"version": 1, "overview": tracks[0], "days": cuts}


def movies(book):
    plan = book["motion"]
    return {
        OVERVIEW: (chapters(book), plan["overview"]),
        **{
            f"Floating photos - Day {day['day']:02}.mp4": (day["acts"], day["score"])
            for day in plan["days"]
        },
    }


def score_path(folder, score):
    sha = score["sha256"]
    if not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{64}", sha):
        raise ValueError("Invalid score identity")
    path = folder / f"score-{sha}.wav"
    if (
        path.resolve() != path
        or not path.is_file()
        or path.stat().st_size > 40_000_000
        or fingerprint(path) != sha
    ):
        raise ValueError("Missing or changed score")
    return path


def critique(folder, book):
    """Independently check membership, progression, duration and musical coverage."""
    import numpy as np

    plan = book["motion"]
    if (
        plan.get("version") != 1
        or not 1 <= len(plan["days"]) == len(book["complete"]) <= 10
    ):
        raise ValueError("Missing daily story")
    for number, (cut, day) in enumerate(
        zip(plan["days"], book["complete"], strict=True), 1
    ):
        acts = cut["acts"]
        if cut["day"] != number or not 1 <= len(acts) <= 6:
            raise ValueError("Invalid day sequence")
        names = []
        for act in acts:
            chapters({**book, "social": [act]})
            names.extend(act["photos"])
        allowed = day["photos"]
        if (
            len(names) != len(set(names))
            or [n for n in allowed if n in names] != names
            or len(names) < min(12, len(allowed))
        ):
            raise ValueError("Repeated, sparse, out-of-order or wrong-day photo")
    rejected = plan.get("rejections", {})
    if not isinstance(rejected, dict) or any(
        not isinstance(reason, str) or not reason.strip()
        for reason in rejected.values()
    ):
        raise ValueError("Invalid rejection record")
    if any(name in rejected for day in book["complete"] for name in day["photos"]):
        raise ValueError("Rejected photo reused")
    seen = set()
    report = {}
    for name, (acts, score) in movies(book).items():
        count = sum(len(a["photos"]) for a in acts)
        frames = score["frames"]
        if (
            type(frames) is not int
            or not 60 * count <= frames <= 135 * count
            or (name == OVERVIEW and frames != count * HOLD)
        ):
            raise ValueError("Unsafe photo pacing")
        path = score_path(folder, score)
        with wave.open(str(path)) as w:
            if (w.getframerate(), w.getsampwidth(), w.getnchannels()) != (48000, 2, 2):
                raise ValueError("Expected a stereo 48 kHz PCM16 score")
            raw = w.readframes(w.getnframes())
        identity = hashlib.sha256(raw).hexdigest()
        if identity in seen:
            raise ValueError("Repeated soundtrack")
        seen.add(identity)
        if len(raw) < frames * 6400:
            raise ValueError("Audio too short")
        samples = (
            np.frombuffer(raw, dtype="<i2", count=frames * 3200)
            .reshape(frames, -1)
            .astype("float32")
            / 32768
        )
        rms = np.sqrt(np.mean(samples**2, axis=1))
        if np.max(np.abs(samples)) >= 1 or np.any(
            np.convolve((rms > 0.003).astype(int), np.ones(60), "valid") == 0
        ):
            raise ValueError("Clipped or interrupted score")
        report[name] = {
            "photos": count,
            "acts": len(acts),
            "frames": frames,
            "score": score["sha256"],
        }
    return report


def mix(folder, score, path):
    """Prepare the exact AAC program for listening and subsequent stream copy."""
    import imageio_ffmpeg

    duration = score["frames"] / FPS
    filters = f"atrim=end={duration},asetpts=PTS-STARTPTS,afade=t=in:d=0.12,afade=t=out:st={duration - 1.65}:d=1.65"
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-i",
            str(score_path(folder, score)),
            "-map",
            "0:a:0",
            "-map_metadata",
            "-1",
            "-af",
            filters,
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            str(path),
        ],
        check=True,
        timeout=60,
    )


def render(folder, book, out, silent):
    import imageio_ffmpeg

    from .social import encode

    results = {}
    for name, (acts, score) in movies(book).items():
        video = silent
        if name != OVERVIEW:
            video = out / "daily.mp4"
            encode(video, book, acts, score["frames"])
        soundtrack = out / "music.m4a"
        mix(folder, score, soundtrack)
        path = out / name
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-nostdin",
                "-y",
                "-i",
                str(video),
                "-i",
                str(soundtrack),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c",
                "copy",
                "-map_metadata",
                "-1",
                "-movflags",
                "+faststart",
                str(path),
            ],
            check=True,
            timeout=60,
        )
        results[name] = path
    return results


def prepare(
    folder, book, sources, previews, *, selections=None, captions=None, seconds=None
):
    """Editor tool for a private plan. Never issue listening or delivery approval."""
    import shutil
    import tempfile

    from ..discovery.index import save
    from ..studio.audio import inspect_mix

    if not book.get("social") or len(sources) != len(book["complete"]) + 1:
        raise ValueError("Expected a social overview and one score per book day")
    if not 2 <= len(sources) <= 11 or (
        seconds is not None and len(seconds) != len(sources)
    ):
        raise ValueError("Invalid score count")
    tracks = []
    for i, source in enumerate(sources):
        if (
            source.resolve() != source
            or not source.is_file()
            or source.stat().st_size > 40_000_000
        ):
            raise ValueError("Invalid score source")
        sha = fingerprint(source)
        dest = folder / f"score-{sha}.wav"
        if not dest.exists():
            with tempfile.NamedTemporaryFile(dir=folder) as tmp:
                with source.open("rb") as stream:
                    shutil.copyfileobj(stream, tmp)
                tmp.flush()
                if fingerprint(Path(tmp.name)) != sha:
                    raise ValueError("Source changed while staging")
                os.link(tmp.name, dest)
        tracks.append({"sha256": sha})
    draft = {
        **book,
        "motion": direct(book, tracks, selections=selections, captions=captions),
    }
    for i, (acts, score) in enumerate(movies(draft).values()):
        count = sum(len(a["photos"]) for a in acts)
        score["frames"] = (
            round(seconds[i] * FPS) if seconds is not None else count * HOLD
        )
    assessment = critique(folder, draft)
    previews.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, (_, score) in movies(draft).items():
        path = previews / (name.removesuffix(".mp4") + ".m4a")
        mix(folder, score, path)
        identity, duration, audible = inspect_mix(path)
        if not audible:
            raise ValueError("Silent music preview")
        assessment[name].update(mix=identity, seconds=duration)
    save(previews / "listening.json", assessment)
    save(previews / "proposal.json", draft)
    return draft
