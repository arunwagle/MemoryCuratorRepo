"""Choose independent, chronological, wide shots with their original audio."""

from collections import defaultdict

from ..discovery import pilot
from ..discovery.index import read, save


def propose(data):
    buckets = defaultdict(list)
    for mid, moment in data["moments"].items():
        if not moment.get("alternate_for"):
            buckets[moment["file"], int(moment["start"] // 60)].append(mid)
    moments = data["moments"]
    chosen = []
    for group in buckets.values():

        def score(mid):
            m = moments[mid]
            return m["documentary_rank"] + 0.08 * bool(m.get("speech"))

        chosen.append(max(group, key=score))
    order = {name: i for i, name in enumerate(data["sources"])}
    chosen.sort(key=lambda mid: (order[moments[mid]["file"]], moments[mid]["start"]))
    timeline, options, ends = [], {}, {}
    for mid in chosen:
        m = moments[mid]
        name = m["file"]
        if m["start"] < ends.get(name, 0):
            continue
        ends[name] = m["start"] + round((m["end"] - m["start"]) * pilot.FPS) / pilot.FPS
        timeline.append({"id": mid, "direction": m["text"]})
        options[mid] = {
            "clean": True,
            "silent": data["sources"][name].get("silent", False),
            "level": -21 if m.get("speech") else -25,
        }
    return {
        "title": "Selected timeline",
        "landscape": True,
        "timeline": timeline,
        "shots": options,
    }


def validate(folder, data):
    edit = read(folder / "timeline/edit.json")
    if (
        not edit
        or not edit.get("landscape")
        or not edit.get("timeline")
        or edit.get("music")
    ):
        raise ValueError("Timeline needs wide shots and original sound")
    subset, story = pilot.sequence(data, {}, edit)
    shots = pilot.plan(subset, story, edit)
    order = {name: i for i, name in enumerate(data["sources"])}
    positions, days = [], set()
    for shot in shots:
        if len(shot["layers"]) != 1:
            raise ValueError("Timeline requires single-camera shots")
        name, start, _ = shot["layers"][0]
        positions.append((order[name], start))
        days.add(data["sources"][name]["day"])
    if positions != sorted(positions):
        raise ValueError("Timeline shots are out of capture order")
    if {m["day"] for m in data["moments"].values()} - days:
        raise ValueError("Timeline omits a day with usable footage")
    save(folder / "timeline/selection.json", [s["id"] for s in shots])
