"""Offline, resumable speech suggestions. Requires a cached, verified local model."""

import hashlib
import json
import sys
from pathlib import Path

from ..common.media import inputs
from ..operations.postgres_identity import Hold, atomic, private_dir
from .speech import LocalSpeech
from .transcription import BPS, chunks

TINY = {
    "model.bin": "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
    "config.json": "a73a28cdfe1c43ccc7202fa333d1f89c202477271407ae9a7f19afa52039cac8",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}


SMALL = {
    **TINY,
    "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
    "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
}
MODELS = {"small": SMALL, "tiny": TINY}


def cached_model():
    for name, inventory in MODELS.items():
        location = (
            Path.home()
            / f".cache/huggingface/hub/models--Systran--faster-whisper-{name}/snapshots"
        )
        for folder in sorted(location.glob("*")):
            try:
                return LocalSpeech(folder, inventory)
            except Hold:
                continue
    raise Hold("offline_model_unavailable")


def suggest(pcm, model, *, speaker=None):
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    windows = get_speech_timestamps(
        audio,
        VadOptions(
            threshold=0.25,
            min_speech_duration_ms=180,
            min_silence_duration_ms=400,
            speech_pad_ms=230,
        ),
    )
    segments = []
    if windows:
        segments, _ = model.model.transcribe(
            audio,
            beam_size=3,
            temperature=0.0,
            condition_on_previous_text=False,
            multilingual=True,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"threshold": 0.35, "min_speech_duration_ms": 150},
        )
    result = {
        "pcm_sha256": hashlib.sha256(pcm).hexdigest(),
        "model": model.version,
        "review_required": True,
        "chunk_relative_seconds": True,
        "listening_windows": [
            [float(t["start"]) / 16000, float(t["end"]) / 16000] for t in windows
        ],
        "turns": [
            {
                "start": float(s.start),
                "end": float(s.end),
                "text": s.text.strip(),
                "no_speech": float(s.no_speech_prob),
                "avg_logprob": float(s.avg_logprob),
            }
            for s in segments
            if s.text.strip() and 0 <= s.start < s.end <= len(pcm) / BPS + 0.05
        ],
    }

    from .listening import VERSION, screen, voice_regions

    turns = result["turns"]
    result["analysis_version"] = VERSION
    from .voices import PIN

    result["speaker_model"] = PIN if speaker is not None else "spectral"
    regions = voice_regions(audio, result["listening_windows"], model=speaker)
    result["voice_regions"] = regions
    for turn, hints in zip(turns, screen(turns), strict=True):
        voices = {
            r["voice"]
            for r in regions
            if r["start"] < turn["end"] and turn["start"] < r["end"]
        }
        turn.update(
            hints,
            speaker_hint=next(iter(voices)) if len(voices) == 1 else "unknown",
            possible_change=len(voices) > 1,
        )
    return result


def recover(source, cache):
    index = cache / "index.json"
    if index.resolve() != index or not index.is_file():
        raise Hold("missing_speech_cache")
    data = json.loads(index.read_bytes())
    if data["scope"] != cache.name or data["schema"] != 1:
        raise Hold("speech_scope_changed")
    remaining = {sha for _, _, sha, _ in data["sources"]}
    dest = private_dir(cache / "offline-review", create=True)
    model = speaker = None
    count = 0
    for path in inputs(source):
        if path.suffix.lower() != ".mp4":
            continue
        for pcm in chunks(path):
            sha = hashlib.sha256(pcm).hexdigest()
            if sha not in remaining:
                continue
            remaining.remove(sha)
            target = dest / (sha + ".json")
            response = cache / target.name
            if target.resolve() != target or response.resolve() != response:
                raise Hold("unsafe_speech_path")
            item = json.loads(response.read_bytes())
            if item["pcm_sha256"] != sha:
                raise Hold("speech_cache_mismatch")
            if target.is_file():
                cached = json.loads(target.read_bytes())
                if cached["pcm_sha256"] != sha or cached.get("model") not in {
                    "faster-whisper/" + m["model.bin"] for m in MODELS.values()
                }:
                    raise Hold("stale_local_evidence")
                continue
            if model is None:
                from .voices import load

                model = cached_model()
                speaker = load()
            atomic(
                target,
                json.dumps(
                    suggest(pcm, model, speaker=speaker), allow_nan=False
                ).encode(),
            )
            count += 1
    if remaining:
        raise Hold("speech_source_missing")
    return count


def main():
    try:
        print(
            json.dumps(
                {
                    "new_suggestions_checked": recover(
                        Path(sys.argv[1]), Path(sys.argv[2])
                    )
                }
            )
        )
        return 0
    except (Hold, OSError, ValueError, KeyError, ImportError, RuntimeError):
        print('{"state":"held","reason":"offline_speech_unavailable"}')
        return 3
