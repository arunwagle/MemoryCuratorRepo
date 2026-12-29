"""Offline speech evidence. The classifier and diarizer are independent trusted tools."""

import math
from dataclasses import dataclass
from pathlib import Path

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from .audio import Utterance


@dataclass(frozen=True)
class SpeakerTurn:
    start: float
    end: float
    number: int


def partition(segment, turns):
    """Split only at timestamped words with unambiguous diarizer coverage."""
    start, end = segment.start, segment.end
    matches = [t for t in turns if t.start < end and start < t.end]

    def owner(a, b):
        speakers = {t.number for t in matches if t.start < b and a < t.end}
        if len(speakers) == 1 and any(t.start <= a and b <= t.end for t in matches):
            return next(iter(speakers))
        return None

    number = owner(start, end)
    words = getattr(segment, "words", None)
    uncertain = (start, end, segment.text, None, len({t.number for t in matches}) > 1)
    if number is not None:
        return [(start, end, segment.text, number, False)]
    if (
        not matches
        or not words
        or "".join(w.word for w in words).strip() != segment.text.strip()
    ):
        return [uncertain]
    groups = []
    previous = start
    for w in words:
        speaker = owner(w.start, w.end)
        if speaker is None or not previous <= w.start < w.end <= end:
            return [uncertain]
        if groups and groups[-1][3] == speaker:
            a, _, text, _, _ = groups.pop()
            if owner(a, w.end) != speaker:
                return [uncertain]
            groups.append((a, w.end, text + w.word, speaker, False))
        else:
            groups.append((w.start, w.end, w.word, speaker, False))
        previous = w.end
    return groups if len(groups) > 1 else [uncertain]


class LocalSpeech:
    """Decode multilingual segments with a pinned, previously provisioned local model."""

    def __init__(
        self, folder: Path, inventory: dict[str, str], *, diarize=None, classify=None
    ):
        from faster_whisper import WhisperModel

        required = {"model.bin", "config.json", "tokenizer.json", "vocabulary.txt"}
        if not required <= inventory.keys() or {
            p.name for p in folder.iterdir()
        } != set(inventory):
            raise Hold("speech_inventory_mismatch")
        for name, expected in inventory.items():
            if not (folder / name).is_file() or fingerprint(folder / name) != expected:
                raise Hold("speech_inventory_mismatch")
        self.version = "faster-whisper/" + inventory["model.bin"]
        self.model = WhisperModel(
            str(folder),
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            local_files_only=True,
        )
        self.diarize = diarize
        self.classifier = classify

    def transcribe(self, source):
        import av
        import numpy as np

        key = fingerprint(source)
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        frames = []
        total = 0
        with av.open(str(source)) as container:
            if len(container.streams.audio) != 1:
                raise Hold("audio_stream_count")
            for frame in container.decode(audio=0):
                for sample in resampler.resample(frame):
                    total += sample.samples
                    if total > 16000 * 1800:
                        raise Hold("speech_chunk_budget")
                    frames.append(sample.to_ndarray().reshape(-1))
            frames.extend(
                sample.to_ndarray().reshape(-1) for sample in resampler.resample(None)
            )
        if not frames:
            raise Hold("empty_audio")
        audio = np.concatenate(frames)
        turns = tuple(self.diarize(source)) if self.diarize else ()
        if any(
            type(t.number) is not int
            or t.number < 0
            or not 0 <= t.start < t.end <= len(audio) / 16000 + 0.05
            for t in turns
        ):
            raise Hold("invalid_diarization")
        segments, _ = self.model.transcribe(
            audio,
            beam_size=3,
            temperature=0.0,
            condition_on_previous_text=False,
            multilingual=True,
            word_timestamps=True,
        )
        evidence = []
        for segment in segments:
            a, b = segment.start, segment.end
            if not 0 <= a < b or b > len(audio) / 16000 + 0.05:
                raise Hold("speech_alignment")
            for a, b, text, number, overlap in partition(segment, turns):
                # A file-level language cannot establish the language of each turn.
                language, probability, _ = self.model.detect_language(
                    audio=audio[int(a * 16000) : int(b * 16000)]
                )
                speaker = f"speaker-{number}" if number is not None else "unknown"
                confidence = min(
                    float(probability),
                    math.exp(segment.avg_logprob),
                    1 - segment.no_speech_prob,
                )
                evidence.append(
                    Utterance(
                        key,
                        a,
                        b,
                        language,
                        speaker,
                        confidence,
                        text.strip(),
                        overlap,
                    )
                )
        if fingerprint(source) != key:
            raise Hold("source_changed")
        return tuple(evidence)

    def classify(self, previous, current, following):
        if not self.classifier:
            return ("uncertain",)
        return self.classifier(previous, current, following)
