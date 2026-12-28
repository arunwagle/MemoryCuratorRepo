"""Offline development benchmark. Synthetic speech only, no release authority."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from memory_curator_engine.studio.audio import analyze
from memory_curator_engine.studio.quality import Hold, redactions
from memory_curator_engine.studio.speech import LocalSpeech

TINY = {
    "model.bin": "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
    "config.json": "a73a28cdfe1c43ccc7202fa333d1f89c202477271407ae9a7f19afa52039cac8",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}
ES = "Llegamos a la montaña antes del amanecer. El cielo estaba despejado y el agua era azul."
CASES = [
    (
        "en",
        "Samantha",
        "We arrived at the mountain before sunrise. The sky was clear and the water was blue.",
    ),
    ("es", "Mónica", ES),
    ("es", "Paulina", ES),
]


def wer(reference, actual):
    words = re.findall(r"\w+", reference.casefold())
    other = re.findall(r"\w+", actual.casefold())
    row = list(range(len(other) + 1))
    for i, word in enumerate(words, 1):
        current = [i]
        for j, candidate in enumerate(other, 1):
            current.append(
                min(row[j] + 1, current[-1] + 1, row[j - 1] + (word != candidate))
            )
        row = current
    return row[-1] / len(words)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    model = LocalSpeech(parser.parse_args().snapshot, TINY)
    passed = True
    with tempfile.TemporaryDirectory() as work:
        for language, voice, phrase in CASES:
            audio = Path(work) / (voice + ".aiff")
            subprocess.run(
                ["/usr/bin/say", "-v", voice, "-o", audio, phrase],
                timeout=30,
                check=True,
            )
            turns = model.transcribe(audio)
            error = wer(phrase, " ".join(t.transcript for t in turns))
            detected = {t.language for t in turns}
            held = False
            try:
                redactions(analyze(audio, model), 60, "public")
            except Hold as exc:
                if str(exc) != "audio_review":
                    raise
                held = True
            passed &= held and detected == {language} and error <= 0.1
            print(
                json.dumps(
                    {
                        "voice": voice,
                        "expected": language,
                        "detected": sorted(detected),
                        "wer": round(error, 4),
                        "held": held,
                    }
                )
            )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
