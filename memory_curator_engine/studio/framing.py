"""Compare full-frame crops using the visual samples of the selected moments."""

import math
import re
import sys
from pathlib import Path

from ..operations.postgres_identity import Hold


def samples(folder, moment, source):
    """Use in-shot samples, including the closest frame on either side if sparse."""
    import numpy as np
    from PIL import Image

    root = folder / "cache/vision-v1"
    start, end = moment["start"], moment["end"]
    frames = source.get("frames", [])
    selected = [f for f in frames if start <= f["time"] <= end]
    if len(selected) < 2:
        selected = sorted(frames, key=lambda f: abs(f["time"] - (start + end) / 2))[:3]
    images = []
    for f in sorted(selected, key=lambda f: f["time"]):
        name = f.get("image")
        if not name:
            continue
        path = root / name
        if Path(name).name != name or path.resolve() != path:
            raise Hold("invalid_scenario_recipe")
        if path.is_file():
            with Image.open(path) as im:
                images.append(
                    np.asarray(im.convert("L").resize((160, 160)), dtype=float)
                )
    return images


def crop_score(images, fraction, vertical, anchor=None):
    """Score motion, scenic detail, and retained area along the cropped axis."""
    import numpy as np

    if fraction >= 0.999:
        return 1.0, 0.5
    if not images:
        return fraction, 0.5 if anchor is None else anchor
    a = np.stack(images)
    # Cache thumbnails are normalized. Measure positions as fractions of the original.
    axis = 2 if vertical else 1
    detail = sum(abs(g) for g in np.gradient(a, axis=(1, 2))).mean(axis=(0, axis))
    # Suppress texture and small camera shifts before scoring moving subjects.
    from PIL import Image, ImageFilter

    reference = a[len(a) // 2]
    ref = np.fft.fft2(reference)
    aligned = []
    for im in a:
        cross = ref * np.conj(np.fft.fft2(im))
        correlation = np.fft.fftshift(
            np.fft.ifft2(cross / np.maximum(abs(cross), 1)).real
        )
        peak = np.unravel_index(correlation.argmax(), correlation.shape)
        dy, dx = np.array(peak) - np.array(im.shape) // 2
        if correlation[peak] > 0.05 and max(abs(dx), abs(dy)) <= 20:
            # Clamp at the borders so camera movement cannot wrap around.
            rows = np.clip(np.arange(im.shape[0]) - dy, 0, im.shape[0] - 1)
            cols = np.clip(np.arange(im.shape[1]) - dx, 0, im.shape[1] - 1)
            im = im[np.ix_(rows, cols)]
        aligned.append(
            np.asarray(
                Image.fromarray(im.astype("uint8")).filter(ImageFilter.GaussianBlur(2)),
                dtype=float,
            )
        )
    smooth = np.stack(aligned)
    change = np.ptp(smooth, axis=0)
    motion = np.maximum(change - max(15, np.percentile(change, 90)), 0).mean(
        axis=axis - 1
    )
    n = len(detail)
    size = max(1, round(n * fraction))

    def retained(signal):
        if signal.sum() < 1:
            return np.full(n - size + 1, fraction)
        return np.convolve(signal, np.ones(size), mode="valid") / signal.sum()

    centers = (np.arange(n - size + 1) + size / 2) / n
    values = 0.45 * retained(motion) + 0.3 * retained(detail) + 0.25 * fraction
    if anchor is None:
        pos = int(np.argmax(values - 0.35 * abs(centers - 0.5)))
    else:
        pos = int(np.argmin(abs(centers - anchor)))
    return float(values[pos]), float(centers[pos])


def face_boxes(frame, detector):
    """Return normalized boxes in display coordinates, including side-on action."""
    import cv2

    h, w = frame.shape[:2]
    scale = min(1, 1920 / max(w, h))
    if scale < 1:
        frame = cv2.resize(frame, (round(w * scale), round(h * scale)))
    boxes = []
    for rotation in (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
        view = frame if rotation is None else cv2.rotate(frame, rotation)
        h, w = view.shape[:2]
        detector.setInputSize((w, h))
        faces = detector.detect(view)[1]
        if faces is None:
            continue
        for face in faces:
            x, y, bw, bh = map(float, face[:4])
            left, top, right, bottom = x / w, y / h, (x + bw) / w, (y + bh) / h
            if rotation == cv2.ROTATE_90_CLOCKWISE:
                left, top, right, bottom = top, 1 - right, bottom, 1 - left
            elif rotation == cv2.ROTATE_90_COUNTERCLOCKWISE:
                left, top, right, bottom = 1 - bottom, left, 1 - top, right
            boxes.append((left, top, right, bottom))
    return boxes


def detector():
    import cv2

    from ..common.paths import BUNDLED_YUNET

    return cv2.FaceDetectorYN_create(
        str(BUNDLED_YUNET), "", (320, 320), 0.72, 0.3, 5000
    )


def shot_faces(folder, moment):
    """Sample the selected interval locally. Never store face crops or identities."""
    import cv2

    from ..discovery.index import read

    root = read(folder / "settings.json", {}).get("input")
    if not root:
        return []
    root = Path(root).resolve()
    path = root / moment["file"]
    if path.resolve() != path or not path.is_relative_to(root):
        raise Hold("unsafe_reference")
    if not path.is_file():
        return []
    capture = cv2.VideoCapture(str(path))
    boxes = []
    try:
        model = detector()
        for fraction in (0.05, 0.35, 0.72, 0.94):
            at = moment["start"] + fraction * (moment["end"] - moment["start"])
            capture.set(cv2.CAP_PROP_POS_MSEC, at * 1000)
            ok, frame = capture.read()
            if ok:
                boxes.extend(face_boxes(frame, model))
    finally:
        capture.release()
    return boxes


def protect_faces(center, fraction, vertical, boxes):
    """Prefer whole faces, then breathing room, then the existing composition."""
    if not boxes or fraction >= 0.999:
        return center, 1.0
    half = fraction / 2
    axis = int(vertical)
    intervals = [(max(0, b[axis]), min(1, b[axis + 2])) for b in boxes]

    def clamp(x):
        return max(half, min(1 - half, x))

    windows = []
    candidates = {clamp(center)}
    for a, b in intervals:
        margin = min(fraction * 0.16, (b - a) * 1.45)
        lo = max(0, a - margin)
        hi = min(1, b + margin)
        windows.append((lo, hi))
        for x in (b - half, a + half, hi - half, lo + half, (a + b) / 2):
            candidates.add(clamp(x))

    def rank(x):
        def count(spans):
            return sum(x - half <= a + 1e-8 and b <= x + half + 1e-8 for a, b in spans)

        visible = sum(max(0, min(b, x + half) - max(a, x - half)) for a, b in intervals)
        return count(intervals), count(windows), round(visible, 7), -abs(x - center), -x

    best = max(candidates, key=rank)
    return best, rank(best)[0] / len(intervals)


def compare(folder, edit, data, sources):
    scores = {"portrait": 0.0, "landscape": 0.0}
    positions = {}
    total = 0
    for mid, shot in edit["shots"].items():
        moment = data["moments"][mid]
        source = sources.get(moment["file"], data["sources"][moment["file"]])
        width, height = source.get("width"), source.get("height")
        if not width or not height:
            continue
        images = samples(folder, moment, data["sources"][moment["file"]])
        seconds = moment["end"] - moment["start"]
        total += seconds
        values, anchors = score_shot(
            images, width, height, shot, boxes=shot_faces(folder, moment)
        )
        for mode, value in values.items():
            scores[mode] += seconds * value
            if mode in anchors:
                positions[mode, mid] = anchors[mode]
                if (mode, "end") in anchors:
                    positions[mode, mid, "end"] = anchors[mode, "end"]
    return {
        mode: round(value / total, 5) if total else 0 for mode, value in scores.items()
    }, positions


def has_black_border(gray):
    """Find a flat near-black strip touching any edge, ignoring full-frame fades."""
    import numpy as np

    h, w = gray.shape
    if gray[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].mean() < 30:
        return False
    for image in (gray, gray.T):
        rows = max(2, math.ceil(len(image) * 0.012))
        for edge in (image[:rows], image[-rows:]):
            if edge.mean() < 9 and edge.std() < 4 and np.mean(edge < 16) > 0.99:
                return True
    return False


def output_name(recipe, title):
    safe = re.sub(r"[^\w .-]+", " ", title).strip()[:90]
    return f"{recipe.parent.name} - {safe}.mp4"


def choose_landscape(request, edit, scores):
    """Use the requested format, then an editor override, then visual coverage."""
    if "orientation" in request:
        if request["orientation"] not in ("portrait", "landscape"):
            raise Hold("invalid_scenario_recipe")
        return request["orientation"] == "landscape"
    if "landscape" in edit:
        if type(edit["landscape"]) is not bool:
            raise Hold("invalid_scenario_recipe")
        return edit["landscape"]
    return scores["landscape"] > scores["portrait"]


def resolve(folder, edit, data, sources, beats, request=None):
    """Resolve a single cut from its playback order, independently of other recipes."""
    options = edit["shots"]
    selected = {mid: options.setdefault(mid, {}) for mid in beats}
    # Include reviewed speech extensions, ignoring unused options and alternate takes.
    moments = {}
    for mid, shot in selected.items():
        moment = data["moments"][mid]
        if "speech_window" in shot:
            start, end = shot["speech_window"]
            moment = dict(moment, start=start, end=end)
        moments[mid] = moment
    scores, positions = compare(
        folder, {"shots": selected}, {**data, "moments": moments}, sources
    )
    layout = any(shot.get("panels") for shot in selected.values())
    if layout:
        # Existing stacked panels require a portrait canvas.
        edit.setdefault("landscape", False)
    landscape = choose_landscape(request or {}, edit, scores)
    mode = "landscape" if landscape else "portrait"
    edit["landscape"] = landscape
    for mid, shot in selected.items():
        if shot.get("panels"):
            continue
        if (mode, mid) in positions:
            key, center = positions[mode, mid]
            shot[key] = center
            if (
                key == "center"
                and "end_center" in shot
                and (mode, mid, "end") in positions
            ):
                shot["end_center"] = positions[mode, mid, "end"]
        shot.pop("vista", None)
        shot["full_frame"] = True
    return {"orientation": mode, "crop_scores": scores}


def score_shot(images, width, height, shot, aspect=16 / 9, *, boxes=()):
    scores, positions = {}, {}
    ratio = width / height
    for mode, target in (("portrait", 1 / aspect), ("landscape", aspect)):
        vertical = target > ratio
        key = "center_y" if vertical else "center"
        anchor = shot.get(key)
        if anchor is not None and (
            not isinstance(anchor, (int, float)) or not 0 <= anchor <= 1
        ):
            raise Hold("invalid_scenario_recipe")
        fraction = min(target / ratio, ratio / target)
        score, center = crop_score(images, fraction, vertical, anchor)
        center, coverage = protect_faces(center, fraction, vertical, boxes)
        if boxes and fraction < 0.999:
            score, _ = crop_score(images, fraction, vertical, center)
            if not vertical and "end_center" in shot:
                end = shot["end_center"]
                if not isinstance(end, (int, float)) or not 0 <= end <= 1:
                    raise Hold("invalid_scenario_recipe")
                positions[mode, "end"] = protect_faces(end, fraction, vertical, boxes)[
                    0
                ]
        scores[mode] = score * coverage
        if fraction < 0.999:
            positions[mode] = (key, center)
    return scores, positions


def check_frame(frame):
    width, height = (270, 480) if frame.height > frame.width else (480, 270)
    if has_black_border(
        frame.reformat(width=width, height=height, format="gray").to_ndarray()
    ):
        raise Hold("black_border_detected")


def check_movie(path):
    """Direct renders have no Studio assessment stage."""
    if sys.platform == "darwin":
        # OpenCV already runs in the renderer. Keep PyAV's FFmpeg in its worker.
        from ..discovery.av_worker import session

        with session() as request:
            request("check_movie", str(Path(path).resolve()))
    else:
        scan_movie(path)


def scan_movie(path):
    """Decode every frame and fail closed on a partial scan."""
    import av

    with av.open(str(path)) as movie:
        count = 0
        for frame in movie.decode(video=0):
            check_frame(frame)
            count += 1
        if not count or movie.streams.video[0].frames not in (0, count):
            raise Hold("incomplete_visual_scan")
