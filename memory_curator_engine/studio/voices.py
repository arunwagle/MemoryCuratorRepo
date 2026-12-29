"""Optional offline WeSpeaker grouping. Embeddings never leave the current chunk."""

from pathlib import Path

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold

PIN = "6928c40c3b5c695352998c261cb6f2250c4e52a991e324c0f63c2e10fe7c31f8"


def load(path=None):
    path = path or Path.home() / ".cache/memorycurator/wespeaker-resnet34.onnx"
    if not path.is_file():
        return None
    if path.is_symlink() or path.stat().st_size != 26534404 or fingerprint(path) != PIN:
        raise Hold("speaker_inventory_mismatch")
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def embedding(model, audio):
    """16 kHz Kaldi-style 25 ms frames, 10 ms shift, 80 log mel bands."""
    import numpy as np

    if (
        audio.ndim != 1
        or not 16000 <= len(audio) <= 16000 * 8
        or not np.isfinite(audio).all()
    ):
        return None
    frames = (
        np.lib.stride_tricks.sliding_window_view(audio, 400)[::160].astype("float64")
        * 32768
    )
    frames -= frames.mean(axis=1, keepdims=True)
    if np.mean(frames**2) < 100:
        return None
    frames[:, 1:] -= 0.97 * frames[:, :-1]
    frames[:, 0] *= 0.03
    power = abs(np.fft.rfft(frames * np.hanning(400) ** 0.85, n=512)) ** 2
    mel = np.log1p(np.fft.rfftfreq(512, 1 / 16000) / 700)
    bins = np.linspace(np.log1p(20 / 700), mel[-1], 82)
    filters = np.maximum(0, 1 - abs(mel[:, None] - bins[1:-1]) / (bins[1] - bins[0]))
    features = np.log(np.maximum(power @ filters, 1e-7))
    features -= features.mean(axis=0)
    vector = model.run(["embs"], {"feats": features[None].astype("float32")})[0][0]
    norm = np.linalg.norm(vector)
    if vector.shape != (256,) or not np.isfinite(norm) or norm < 1e-6:
        raise Hold("speaker_feature_invalid")
    return vector / norm


def group(model, audio, blocks):
    profiles = []
    for block in blocks:
        feature = embedding(
            model, audio[int(block["start"] * 16000) : int(block["end"] * 16000)]
        )
        if feature is None:
            yield "unknown"
            continue
        ranked = sorted(
            ((float(feature @ v), i) for i, v in enumerate(profiles)), reverse=True
        )
        if not ranked or ranked[0][0] < 0.45:
            if len(profiles) >= 8:
                yield "unknown"
                continue
            profiles.append(feature)
            yield f"voice-{len(profiles)}"
        elif ranked[0][0] >= 0.65 and (
            len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= 0.12
        ):
            yield f"voice-{ranked[0][1] + 1}"
        else:
            yield "unknown"
