"""Audition the same local AAC mix before encoding pictures. Final bytes are rechecked."""

import re
from math import ceil
from pathlib import Path

from ..discovery import pilot
from ..operations.scratch import temporary
from .audio import inspect_mix
from .contracts import load, write


def preview(folder, product, output):
    from .exclusions import Exclusions

    exclusions = folder / "footage-exclusions.json"
    if exclusions.exists():
        Exclusions(load(exclusions)).check(folder, product)
    data = load(folder / "knowledge.json")
    root = Path(load(folder / "settings.json")["input"])
    if product == "timeline":
        recipes = [folder / "timeline/edit.json"]
        ranked = {}
    else:
        ranked = {s["title"]: s for s in load(folder / "stories.json")["ranked"]}
        recipes = (
            sorted(folder.glob("reels/*/edit.json"))
            if product == "reels"
            else [folder / "documentaries.json"]
        )
    rows = {}
    for number, recipe in enumerate(recipes):
        edit = load(recipe)
        stem = f"{product}-{number}"
        with temporary(output) as (tmp, _):
            work = Path(tmp)
            raw = work / "audio.raw"
            if product == "documentary":
                from ..documentary import film, hike

                name = "Documentary.mp4"
                story = next(
                    s for s in edit["stories"] if s["title"] == edit["selected"]
                )
                plan = hike.compile_story(edit, story, data, ranked)
                film.soundtrack(root, folder, work, plan, hike.sections)
                shots = plan["shots"]
            else:
                name = "Timeline.mp4"
                if product == "reels":
                    title = re.sub(r"[^\w .-]+", " ", edit["title"]).strip()[:90]
                    name = f"{recipe.parent.name} - {title}.mp4"
                subset, story = pilot.sequence(
                    data, ranked.get(edit["title"], {}), edit
                )
                shots = pilot.plan(subset, story, edit)
                pilot.mix(
                    root,
                    shots,
                    recipe.parent / edit["music"] if edit.get("music") else None,
                    raw,
                    score=edit.get("score", ()),
                    folder=folder,
                )
            dest = output / (stem + ".m4a")
            pilot.ff(
                "-f",
                "f32le",
                "-ar",
                pilot.RATE,
                "-ac",
                2,
                "-i",
                raw,
                "-af",
                pilot.master_filter(raw),
                "-ar",
                pilot.RATE,
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                work / "mix.m4a",
            )
            (work / "mix.m4a").replace(dest)
            checksum, seconds, audible = inspect_mix(dest)
            rows[name] = {
                "stem": stem,
                "mix": checksum,
                "end_ms": ceil(seconds * 1000),
                "audible": audible,
                "shots": [[s["at"], s["layers"][0][0]] for s in shots],
            }
    write(output / (product + "-mixes.json"), rows)
    return rows


def main():
    import json
    import subprocess
    import sys

    from ..operations.postgres_identity import Hold

    folder, output = map(Path, sys.argv[1:])
    try:
        product = folder.parent.parent.name
        if load(folder / "brief.json")["scope"] != product:
            raise Hold("wrong_scope")
        rows = preview(folder, product, output)
        print(json.dumps({"workspace": str(output), "mixes": len(rows)}))
        return 0
    except (ValueError, KeyError, OSError, Hold, subprocess.SubprocessError):
        print('{"state":"held","reason":"invalid_preview"}')
        return 3
