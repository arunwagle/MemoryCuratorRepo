"""Check that the actual exported sound contains the selected source, independently of words."""

from .storage import Hold


def similarity(original, mix, rate=8000):
    """Peak normalized waveform correlation within 40 ms of the planned position."""
    import numpy as np

    length = min(len(original), len(mix))
    if length < rate // 4:
        raise Hold("dialogue_too_short")
    a, b = (np.asarray(x[:length], dtype=float) for x in (original, mix))
    a = a - a.mean()
    b = b - b.mean()
    norm = float(np.sqrt((a @ a) * (b @ b)))
    if not np.isfinite(norm) or norm < 1e-8:
        return 0.0
    size = 1 << (2 * length - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(a, size) * np.fft.rfft(b, size).conj(), size)
    radius = rate // 25
    return round(float(max(corr[: radius + 1].max(), corr[-radius:].max()) / norm), 4)


def sample(path, start, seconds):
    import subprocess

    import imageio_ffmpeg
    import numpy as np

    if (
        path.resolve() != path
        or not path.is_file()
        or not 0 <= start
        or not 0.25 <= seconds <= 14
    ):
        raise Hold("invalid_dialogue_sample")
    try:
        raw = subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-ss",
                str(start),
                "-i",
                str(path),
                "-vn",
                "-t",
                str(seconds),
                "-af",
                "highpass=f=300,lowpass=f=3400",
                "-ac",
                "1",
                "-ar",
                "8000",
                "-f",
                "f32le",
                "-",
            ],
            capture_output=True,
            check=True,
            timeout=25,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        raise Hold("dialogue_decode") from None
    if len(raw) < 4 * 8000 * (seconds - 0.05):
        raise Hold("interrupted_dialogue")
    return np.frombuffer(raw, "<f4")


def audit(folder, product, source, outputs, decisions):
    from .audio import output_names
    from .contracts import load
    from .critics import sequences

    data = load(folder / "knowledge.json")
    scores = []
    for name, (shots, _) in zip(
        output_names(folder, product), sequences(folder, product, data), strict=True
    ):
        path = outputs[name]
        masks = decisions[name].get("windows", [])
        for shot in shots:
            if shot.get("silent"):
                continue
            file, start, _ = shot["layers"][0]
            original = source / file
            if not original.resolve().is_relative_to(source):
                raise Hold("unsafe_reference")
            end = start + shot.get("camera_end", shot["frames"] / 30)
            for a, b, _ in data["sources"][file].get("segments", []):
                left, right = max(start, a), min(end, b)
                if right - left < 0.25:
                    continue
                pos = shot["at"] + left - start
                length = right - left
                if any(x < pos + length and y > pos for x, y in masks):
                    continue
                scores.append(
                    similarity(
                        sample(original, left, length), sample(path, pos, length)
                    )
                )
    return {
        "verified_intervals": len(scores),
        "minimum_similarity": min(scores, default=None),
    }
