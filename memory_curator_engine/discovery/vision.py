"""Offline zero-shot scene suggestions for review, not verified descriptions."""

import math
import sys

from memory_curator_engine.reels.report import frame_metrics

MODEL = "Xenova/clip-vit-base-patch32"
REVISION = "6b7c523703ae26e39be4b03774966f8571c7f523"
LABELS = [
    "friends posing for a group selfie",
    "hikers cheering at the summit",
    "people laughing",
    "a hiker talking to the camera",
    "people resting beside the trail",
    "hikers eating a meal",
    "hikers climbing a steep rocky trail",
    "walking on a forest path",
    "a hiker crossing a footbridge",
    "a waterfall",
    "a river through a valley",
    "a mountain lake",
    "an ocean beach",
    "a panoramic mountain view",
    "a glacier",
    "ice climbing",
    "a snow covered trail",
    "a sunrise or sunset",
    "a field of wildflowers",
    "wildlife",
    "a desert canyon",
    "a trail sign",
    "a mountain hut",
    "a campsite",
    "a boat",
    "a road or vehicle",
    "a closeup of boots on the ground",
    "a blurry or obstructed camera",
]


def model_file(name, download=False):
    from huggingface_hub import hf_hub_download

    return hf_hub_download(
        MODEL, name, revision=REVISION, local_files_only=not download
    )


def prepare(model):
    if sys.platform == "darwin":
        from .av_worker import session

        with session() as request:
            return request("prepare", model)
    return prepare_local(model)


def prepare_local(model):
    from faster_whisper.utils import download_model

    download_model(model)
    for name in [
        "tokenizer.json",
        "onnx/text_model_quantized.onnx",
        "onnx/vision_model_quantized.onnx",
    ]:
        model_file(name, download=True)


def vision():
    import cv2
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    options = ort.SessionOptions()
    options.intra_op_num_threads = 3

    def session(kind):
        return ort.InferenceSession(
            model_file(f"onnx/{kind}_model_quantized.onnx"), options
        )

    def unit(values):
        return values / np.maximum(1e-9, np.linalg.norm(values, axis=1, keepdims=True))

    tokenizer = Tokenizer.from_file(model_file("tokenizer.json"))
    tokenizer.enable_padding(pad_id=49407, pad_token="<|endoftext|>")
    tokens = tokenizer.encode_batch(["a photo of " + label for label in LABELS])
    text = unit(
        session("text").run(
            None, {"input_ids": np.array([t.ids for t in tokens], dtype=np.int64)}
        )[0]
    )
    model = session("vision")

    def process(path, dest):
        video = cv2.VideoCapture(str(path))
        frames = []
        try:
            fps = video.get(cv2.CAP_PROP_FPS)
            count = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
            if not fps or count < 1:
                raise ValueError(f"Unreadable video: {path}")
            duration = count / fps
            samples = min(count, max(3, math.ceil(duration / 10)))
            last_index = -1
            for i in range(samples):
                index = int((i + 0.5) * count / samples)
                video.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, frame = video.read()
                # Some containers report a few extra frames after the final decodable image.
                earliest = max(last_index + 1, index - 5)
                while not ok and index > earliest:
                    index -= 1
                    video.set(cv2.CAP_PROP_POS_FRAMES, index)
                    ok, frame = video.read()
                if not ok:
                    continue
                last_index = index
                h, w = frame.shape[:2]
                side = min(h, w)
                y, x = (h - side) // 2, (w - side) // 2
                crop = cv2.resize(
                    frame[y : y + side, x : x + side],
                    (224, 224),
                    interpolation=cv2.INTER_AREA,
                )
                pixels = (
                    crop[:, :, ::-1] / 255 - [0.48145466, 0.4578275, 0.40821073]
                ) / [0.26862954, 0.26130258, 0.27577711]
                scores = (
                    unit(
                        model.run(
                            None,
                            {
                                "pixel_values": pixels.transpose(2, 0, 1)[None].astype(
                                    "float32"
                                )
                            },
                        )[0]
                    )[0]
                    @ text.T
                )
                thumb = cv2.resize(
                    frame,
                    (round(w * 400 / max(h, w)), round(h * 400 / max(h, w))),
                    interpolation=cv2.INTER_AREA,
                )
                image = dest.with_name(f"{dest.stem}-{i}.jpg")
                if not cv2.imwrite(str(image), thumb):
                    raise OSError(image)
                metrics = frame_metrics(cv2, np, thumb)
                sharp = cv2.Laplacian(
                    cv2.cvtColor(thumb, cv2.COLOR_BGR2GRAY), cv2.CV_64F
                ).var()
                quality = (1 - metrics["dark_ratio"]) * 0.5 + min(sharp / 350, 1) * 0.5
                frames.append(
                    {
                        "time": round(index / fps, 3),
                        "image": image.name,
                        "quality": round(quality, 3),
                        "labels": {
                            LABELS[j]: round(float(scores[j]), 4)
                            for j in scores.argsort()[:-4:-1]
                        },
                    }
                )
        finally:
            video.release()
        if not frames:
            raise ValueError(f"No frames decoded: {path}")
        return {"duration": duration, "frames": frames, "requested": samples}

    return process
