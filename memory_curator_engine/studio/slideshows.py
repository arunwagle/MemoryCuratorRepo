"""Plan a separate private scored-photo product. Never infer listening approval."""

import hashlib
import wave
from pathlib import Path

from ..albums import motion, social
from ..operations.postgres_identity import Hold
from ..operations.scratch import temporary
from .contracts import load, write
from .direction import library


def _available(paths):
    """Index verified PCM by content. Different filenames cannot satisfy variety."""
    candidates = {}
    for path in paths:
        if path.stat().st_size > 40_000_000:
            continue
        try:
            with wave.open(str(path)) as wav:
                if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (
                    48000,
                    2,
                    2,
                ):
                    continue
                data = wav.readframes(wav.getnframes())
        except (wave.Error, EOFError):
            continue
        candidates.setdefault(
            hashlib.sha256(data).hexdigest(), (len(data) // 6400, path)
        )
    return candidates


def plan(folder, root):
    book_path = folder / "albums/book.json"
    if not book_path.is_file():
        raise Hold("invalid_media_plan")
    book = load(book_path)
    if "motion" in book:
        return
    book.update(social=True)
    # A path-derived album title may contain private details.
    if book["title"] == Path(book["root"]).name:
        book["title"] = "Our story"
    write(book_path, book)
    counts = [sum(len(a["photos"]) for a in social.chapters(book))]
    counts.extend(min(24, len(day["photos"])) for day in book["complete"])
    frames = [n * social.HOLD for n in counts]
    request = {
        "version": 1,
        "photo_counts": counts,
        "seconds": [n / social.FPS for n in frames],
        "status": "slideshow_music_required",
    }
    path = folder / "slideshow-request.json"
    if len(counts) > 11:
        write(path, {**request, "status": "slideshow_day_limit"})
        return
    write(path, request)
    pool = _available(library(root))
    sources = [None] * len(counts)
    # Reserve longer cues first. Rotate deterministic ties between collections.
    seed = motion.fingerprint(book_path)
    for i in sorted(range(len(frames)), key=lambda k: -frames[k]):
        options = [key for key, (length, _) in pool.items() if length >= frames[i]]
        if not options:
            return
        chosen = min(
            options,
            key=lambda key: (
                pool[key][0],
                hashlib.sha256((seed + key).encode()).digest(),
            ),
        )
        sources[i] = pool.pop(chosen)[1]
    try:
        with temporary(root) as (tmp, _):
            preview = Path(tmp) / "auditions"
            proposed = motion.prepare(folder, book, sources, preview)
            target = folder / "slideshow-auditions"
            if not target.exists():
                preview.rename(target)
            elif load(target / "listening.json") != load(preview / "listening.json"):
                raise Hold("stale_assessment")
    except ValueError:
        # Preserve the editable book and music request for a replacement cue.
        return
    write(book_path, proposed)
    write(
        path,
        {
            **request,
            "status": "listening_required",
            "previews": "slideshow-auditions/listening.json",
        },
    )
