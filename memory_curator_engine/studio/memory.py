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


SCENE_TAGS = frozenset(
    [
        "mountain",
        "landscape",
        "nature",
        "water",
        "lake",
        "sky",
        "snow",
        "glacier",
        "coast",
        "forest",
        "ocean",
        "beach",
        "river",
        "desert",
        "waterfall",
        "city",
        "architecture",
        "building",
        "park",
        "food",
        "table",
        "stage",
        "sport",
        "celebration",
        "sunset",
        "animal",
        "vehicle",
    ]
)


def projections(tenant, catalog, intelligence, reviewed):
    """Versioned presence features. Never copy free text, identities or locations."""
    result = {}
    for name, asset in catalog["assets"].items():
        if asset["status"] != "candidate" or not asset["sha256"]:
            continue
        observation = intelligence.get(name, {})
        labels = SCENE_TAGS.intersection(observation.get("tags", []))
        human = bool(
            observation.get("max_faces")
            or observation.get("max_people")
            or "people" in observation.get("tags", [])
        )
        dialogue = bool(reviewed.get(asset["sha256"]))
        facts = sorted(labels)
        if human:
            facts.append("people")
        if dialogue:
            facts.append("dialogue")
        vector = [float(bool(labels)), float(human), float(dialogue)]
        key = uuid5(tenant, asset["sha256"])
        # Only the projected facts participate. A review correction must not
        # invalidate another asset, and text-only changes need no re-embedding.
        result[key] = (digest([key.hex, facts, vector]), " ".join(facts), vector)
    return result


def recommendations(store, experience, product, catalog, rows, preferences):
    """Use only this collection's evidence for opted-in editorial suggestions."""
    tags = {"landscape": SCENE_TAGS, "people": {"people"}, "dialogue": {"dialogue"}}
    wanted = [key for key in tags if preferences.get(key, 0) > 0]
    if not wanted:
        return []
    query = " OR ".join(sorted(set.union(*(set(tags[k]) for k in wanted))))
    target = [int(k in wanted) for k in tags]
    matches = store.search(
        experience, "experiential", "scene-presence-v1/" + product, query, target
    )
    assets = {
        uuid5(store.tenant, v["sha256"]): v["sha256"]
        for v in catalog["assets"].values()
        if v["status"] == "candidate" and v["sha256"]
    }
    result = []
    for match in matches:
        if match.asset not in rows or rows[match.asset][0] != match.snapshot:
            continue
        roles = [key for key in wanted if tags[key].intersection(match.content.split())]
        if roles:
            result.append({"source_sha256": assets[match.asset], "roles": roles})
    return result
