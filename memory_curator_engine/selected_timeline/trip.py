"""Choose independent, chronological, wide shots with their original audio."""

import re
from collections import defaultdict
from pathlib import Path

from ..discovery import pilot
from ..discovery.index import read, save


def capture_order(data):
    # Export metadata can be reversed. Use complete, explicit day labels and
    # continuous GoPro clip numbers when the entire set supports that ordering.
    names = list(data["sources"])
    days = [
        re.fullmatch(r"Day (\d+)(?: .*?)?", data["sources"][n].get("day", ""))
        for n in names
    ]
    if names and all(days):
        camera = [
            re.fullmatch(r"G[XH](\d{2})(\d{4})", Path(n).stem, re.IGNORECASE)
            for n in names
        ]
        numbers = [(int(m[2]), int(m[1])) for m in camera if m]
        use_numbers = (
            len(numbers) == len(names) == len(set(numbers))
            and max(numbers)[0] - min(numbers)[0] < 5000
        )
        order = sorted(
            range(len(names)),
            key=lambda i: (int(days[i][1]), numbers[i] if use_numbers else i),
        )
        names = [names[i] for i in order]
    return {name: i for i, name in enumerate(names)}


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
    order = capture_order(data)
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
    order = capture_order(data)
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
