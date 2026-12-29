"""Align local score attacks to picture edits without trimming dialogue."""

import wave
from math import isfinite

from .storage import Hold


def align(path, length, cuts):
    import numpy as np

    with wave.open(str(path)) as track:
        rate = track.getframerate()
        available = track.getnframes() / rate - length
        if not isfinite(length) or length <= 0 or available < -0.001:
            raise Hold("invalid_music")
        if track.getsampwidth() != 2 or not cuts or available < 0.02:
            return 0
        # 20ms energy envelope, bounded lookahead. Avoid phase cancellation on stereo.
        step = max(1, rate // 50)
        count = int(min(available, 1.5) * rate / step)
        blocks = []
        for _ in range(int(length) + 3):
            samples = np.frombuffer(track.readframes(step * 50), "<i2").astype(
                "float32"
            )
            width = step * track.getnchannels()
            if len(samples) < width:
                break
            blocks.extend(
                np.mean(
                    samples[: len(samples) // width * width].reshape(-1, width) ** 2,
                    axis=1,
                )
            )
    onset = np.maximum(0, np.diff(np.log1p(blocks)))
    points = [round(c * rate / step) - 1 for c in cuts if 0.5 < c < length - 0.5]
    if not points or max(points) + count >= len(onset):
        return 0
    scores = [sum(onset[i + k] for i in points) for k in range(count + 1)]
    return round(scores.index(max(scores)) * step / rate, 6)


def direct_score(folder, cues, picks, options):
    boundaries = []
    clock = 0
    for i, (key, (a, b)) in enumerate(picks.items()):
        if i:
            boundaries.append(clock)
        shot = options[key]
        if not shot.get("dialogue"):
            # Give the arrival a lift while keeping the introduction restrained.
            shot["music"] = -8 if not i else -4 if shot["chapter_out"] else -6
        clock += round((b - a) * 30) / 30
    for cue in cues:
        cuts = [x - cue["at"] for x in boundaries]
        cue["offset"] = align(folder / cue["file"], cue["seconds"], cuts)
