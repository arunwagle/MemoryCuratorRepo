"""Offline speaker separation and transcription check with different utterances."""

import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from check_mac_speech import CASES, wer

from memory_curator_engine.studio.offline_review import cached_model, suggest
from memory_curator_engine.studio.voices import group, load


def main():
    encoder = load()
    model = cached_model()
    samples = []
    blocks = []
    passed = True
    offset = 0
    with tempfile.TemporaryDirectory() as directory:
        for repeat in (False, True):
            for lang, voice, reference in CASES:
                if repeat:
                    reference = (
                        "We stopped beside the river to eat lunch and take pictures of the mountains."
                        if lang == "en"
                        else "Después de cruzar el puente, encontramos un lugar tranquilo para comer junto al río."
                    )
                path = Path(directory) / f"{voice}-{repeat}.wav"
                subprocess.run(
                    [
                        "/usr/bin/say",
                        "-v",
                        voice,
                        "-o",
                        path,
                        "--file-format=WAVE",
                        "--data-format=LEI16@16000",
                        reference,
                    ],
                    check=True,
                    timeout=30,
                )
                import wave

                with wave.open(str(path)) as stream:
                    assert stream.getnchannels() == 1 and stream.getframerate() == 16000
                    pcm = (
                        np.frombuffer(
                            stream.readframes(stream.getnframes()), dtype="<i2"
                        ).astype("float32")
                        / 32768
                    )
                samples.append(pcm)
                blocks.append(
                    {"start": offset / 16000, "end": (offset + len(pcm)) / 16000}
                )
                offset += len(pcm)
                if repeat:
                    turns = model.transcribe(path)
                    error = wer(reference, " ".join(t.transcript for t in turns))
                    passed &= error <= 0.1 and {t.language for t in turns} == {lang}
                    print(json.dumps({"voice": voice, "wer": error}), flush=True)
    labels = list(group(encoder, np.concatenate(samples), blocks))
    passed &= (
        labels[:3] == labels[3:] and len(set(labels)) == 3 and "unknown" not in labels
    )
    # Exercise VAD and actual anonymous clustering without exposing reference boundaries.
    pieces = []
    centres = []
    offset = 0
    for sample in samples:
        centres.append((offset + len(sample) / 2) / 16000)
        pieces.extend([sample, np.zeros(16000, dtype="float32")])
        offset += len(sample) + 16000
    pcm = (np.concatenate(pieces) * 32768).astype("<i2").tobytes()
    report = suggest(pcm, model, speaker=encoder)
    detected = [
        next(
            (v["voice"] for v in report["voice_regions"] if v["start"] <= t < v["end"]),
            "unknown",
        )
        for t in centres
    ]
    passed &= (
        detected[:3] == detected[3:]
        and len(set(detected)) == 3
        and "unknown" not in detected
        and report["review_required"]
    )
    print(json.dumps({"groups": labels, "detected": detected, "passed": passed}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
