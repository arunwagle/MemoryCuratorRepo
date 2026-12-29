"""Bounded read-only CLIP critique. No model downloads or automatic approvals."""

import hashlib
import json
import re
from pathlib import Path

REVISION = "6b7c523703ae26e39be4b03774966f8571c7f523"
PINS = {
    "onnx/vision_model_quantized.onnx": "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
    "onnx/text_model_quantized.onnx": "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a",
    "tokenizer.json": "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd",
}
THEMES = (
    "a wide landscape",
    "a group of people",
    "a close up detail",
    "a person in motion",
    "a building",
    "food on a table",
    "an animal",
    "a crowd at an event",
)


def unit(x):
    import numpy as np

    norm = np.linalg.norm(x, axis=-1, keepdims=True)
    if not np.isfinite(norm).all() or (norm < 1e-7).any():
        raise ValueError("invalid_embedding")
    return x / norm


def encoder(themes=THEMES):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    root = (
        Path.home()
        / ".cache/huggingface/hub/models--Xenova--clip-vit-base-patch32/snapshots"
        / REVISION
    )
    for name, pin in PINS.items():
        with (root / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != pin:
                raise ValueError("unverified_model")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2

    def session(kind):
        return ort.InferenceSession(
            str(root / f"onnx/{kind}_model_quantized.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )

    tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
    tokenizer.enable_padding(pad_id=49407, pad_token="<|endoftext|>")
    tokens = tokenizer.encode_batch(["a photo of " + s for s in themes])
    text = unit(
        session("text").run(
            None, {"input_ids": np.array([t.ids for t in tokens], dtype=np.int64)}
        )[0]
    )
    model = session("vision")

    def encode(image):
        x = np.asarray(image, dtype=np.float32) / 255
        x = (x - [0.48145466, 0.4578275, 0.40821073]) / [
            0.26862954,
            0.26130258,
            0.27577711,
        ]
        return unit(
            model.run(
                None, {"pixel_values": x.transpose(2, 0, 1)[None].astype("float32")}
            )[0]
        )[0]

    return encode, text


def allocate(options, eligible):
    """Bound inference while retaining opening shots and real neighboring pairs."""
    if not 1 <= len(options) <= 12:
        raise ValueError("scope")
    sequences = [a["beats"] for a in options]
    if any(not 1 <= len(b) <= 4096 or not set(b) <= eligible for b in sequences):
        raise ValueError("missing_evidence")
    partial = len(set().union(*sequences)) > 256
    quota = 224 // len(options)
    samples = []
    for beats in sequences:
        if partial and len(beats) > quota:
            pairs = quota // 2
            positions = [
                i * (len(beats) - 2) // (pairs - 1) + offset
                for i in range(pairs)
                for offset in (0, 1)
            ]
        else:
            positions = list(range(len(beats)))
        samples.append(([beats[i] for i in positions], positions))
    used = sorted({key for seq, _ in samples for key in seq})
    unused = sorted(eligible - set(used))
    n = min(len(unused), 256 - len(used))
    return used + [unused[i * len(unused) // n] for i in range(n)], samples


def critique(ids, vectors, beats, labels, *, positions=None, full=None):
    import numpy as np

    if not beats or not set(beats) <= set(ids):
        raise ValueError("missing_evidence")
    indices = [ids.index(key) for key in beats]
    selected = vectors[indices]
    nearest = (vectors @ selected.T).max(axis=1)
    distance = np.clip(1 - nearest, 0, 2)
    repeats = [
        beats[i]
        for i in range(1, len(beats))
        if (positions is None or positions[i] == positions[i - 1] + 1)
        and selected[i] @ selected[i - 1] >= 0.94
    ]
    candidates = [
        {"beat": ids[i], "theme_hint": labels[i]}
        for i in np.argsort(-distance, kind="stable")
        if ids[i] not in (full or beats) and distance[i] > 0.18
    ]
    return {
        "adjacent_repeats": repeats[:8],
        "repeat_count": len(repeats),
        "mean_nearest_cosine": round(float(nearest.mean()), 4),
        "consider": candidates[:5],
    }


def rank_scenario(ids, vectors, query, total):
    """Rank verified frame references. Even the top score is only a suggestion."""
    import numpy as np

    scores = vectors @ query
    return {
        "advisory": True,
        "model": REVISION,
        "sampled": len(ids),
        "eligible": total,
        "candidates": [
            {"id": ids[i], "similarity": round(float(scores[i]), 5)}
            for i in np.argsort(-scores, kind="stable")
        ],
    }


def review(folder, *, include_vectors=False):
    import numpy as np
    from PIL import Image, ImageOps

    def digest(data):
        return hashlib.sha256(
            json.dumps(
                data, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
        ).hexdigest()

    folder = Path(folder)
    if folder.resolve() != folder:
        raise ValueError("unsafe_workspace")

    def read(name):
        path = folder / name
        if (
            path.resolve() != path
            or not path.is_file()
            or path.stat().st_size > 32 * 1024**2
        ):
            raise ValueError("unsafe_contract")
        return json.loads(path.read_bytes())

    proposal = read("story-proposal.json")
    catalog = read("evidence-catalog.json")
    if (
        digest({k: v for k, v in catalog.items() if k != "revision"})
        != catalog["revision"]
    ):
        raise ValueError("invalid_catalog")
    moments = read("knowledge.json")["moments"]
    if proposal["catalog"] != catalog["revision"]:
        raise ValueError("stale_catalog")
    if (folder / "chapter-review.json").exists():
        from .chapters import relabel

        catalog = relabel(catalog, read("chapter-review.json"))
    topic = (
        read("request.json").get("topic")
        if (folder / "request.json").exists()
        else None
    )
    if topic:
        # Sample across the entire collection, independent of the daily story shortlist.
        eligible = list(moments)
        if not eligible or set(eligible) != set(catalog["moments"]):
            raise ValueError("invalid_scenario_evidence")
        ids = (
            [eligible[round(i * (len(eligible) - 1) / 511)] for i in range(512)]
            if len(eligible) > 512
            else eligible
        )
        encode, text = encoder((topic,))
    else:
        ids, samples = allocate(proposal["alternatives"], set(catalog["moments"]))
        encode, text = encoder()
    vectors = []
    hashes = {}
    for key in ids:
        m = moments[key]
        item = catalog["moments"][key]
        name = m["frame"]["image"]
        if (
            any(m[k] != item[k] for k in ("key", "day", "start", "end"))
            or not re.fullmatch(r"[a-f0-9]{64}-[0-9]+\.jpg", name)
            or not name.startswith(m["key"] + "-")
        ):
            raise ValueError("frame_mismatch")
        path = folder / "cache/vision-v1" / name
        if (
            path.resolve() != path
            or not path.is_file()
            or path.stat().st_size > 4 * 1024**2
        ):
            raise ValueError("unsafe_frame")
        import io

        raw = path.read_bytes()
        hashes[key] = hashlib.sha256(raw).hexdigest()
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as image:
            if image.width * image.height > 4000000:
                raise ValueError("large_frame")
            vectors.append(
                encode(
                    ImageOps.fit(
                        image.convert("RGB"),
                        (224, 224),
                        method=Image.Resampling.BICUBIC,
                    )
                )
            )
    vectors = np.stack(vectors)
    if topic:
        return rank_scenario(ids, vectors, text[0], len(eligible))
    labels = [THEMES[i] for i in (vectors @ text.T).argmax(axis=1)]
    return {
        **(
            {
                "vectors": {
                    key: [hashes[key], vectors[i].tolist()] for i, key in enumerate(ids)
                },
                "anchor": proposal["alternatives"][proposal["selected"]]["beats"][0],
            }
            if include_vectors
            else {}
        ),
        "version": 1,
        "advisory": True,
        "model": REVISION,
        "proposal": digest(proposal),
        "evidence": digest(hashes),
        "sampled": len(ids),
        "eligible": len(catalog["moments"]),
        "options": [
            {
                "sampled_beats": len(seq),
                "total_beats": len(a["beats"]),
                **critique(
                    ids, vectors, seq, labels, positions=pos, full=set(a["beats"])
                ),
            }
            for a, (seq, pos) in zip(proposal["alternatives"], samples, strict=True)
        ],
    }


if __name__ == "__main__":
    import sys

    print(
        json.dumps(
            review(
                Path(sys.argv[1]), include_vectors=sys.argv[2:] == ["--private-index"]
            ),
            allow_nan=False,
        )
    )
