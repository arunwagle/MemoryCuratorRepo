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
            # A file-level language cannot establish the language of each turn.
            language, probability, _ = self.model.detect_language(
                audio=audio[int(a * 16000) : int(b * 16000)]
            )
            speakers = {t.number for t in turns if t.start < b and a < t.end}
            known = next((t.number for t in turns if t.start <= a and t.end >= b), None)
            speaker = (
                f"speaker-{known}"
                if known is not None and len(speakers) == 1
                else "unknown"
            )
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
                    segment.text.strip(),
                    len(speakers) > 1,
                )
            )
        if fingerprint(source) != key:
            raise Hold("source_changed")
        return tuple(evidence)

    def classify(self, previous, current, following):
        if not self.classifier:
            return ("uncertain",)
        return self.classifier(previous, current, following)
