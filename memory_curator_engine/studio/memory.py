"""Experience-scoped evidence indexing. No media, filenames or speech enter SQL."""

from uuid import uuid5

from .storage import digest

VERSION = "native-visual-statistics-v1"


def index_catalog(store, experience, operation, product, catalog):
    events = {}
    for entry in catalog["assets"].values():
        if entry["status"] != "candidate" or not entry["sha256"]:
            continue
        asset = uuid5(store.tenant, entry["sha256"])
        day = (entry.get("time") or "undated")[:10]
        event = uuid5(experience, day)
        scores = entry.get("scores") or {}
        vector = [
            float(scores.get(k, 0)) / 100
            for k in ("sharpness", "exposure", "stability")
        ]
        snapshot = digest([catalog["source"], asset.hex, event.hex, VERSION, vector])
        store.remember(
            experience, asset, "experiential", VERSION, snapshot, entry["kind"], vector
        )
        events.setdefault(event.hex, []).append(asset.hex)
    store.append(
        operation,
        "evidence-" + product,
        1,
        "indexed",
        {
            "experience": experience.hex,
            "snapshot": catalog["source"],
            "catalog": catalog["revision"],
            "model": VERSION,
            "events": {k: sorted(set(v)) for k, v in events.items()},
        },
    )
