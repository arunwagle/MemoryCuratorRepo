"""Standalone story discovery phase, deliberately outside automatic rendering."""

import json
import re
import subprocess
from contextlib import ExitStack
from pathlib import Path

from .editor import BRIEF, packet, shortlist, workshop
from .index import analyze, inventory, knowledge, read, save, speech
from .review import board
from .vision import prepare, vision


def configure(commands):
    parser = commands.add_parser(
        "discover-stories",
        help="Index a hike locally and rank evidence-backed stories.",
    )
    parser.add_argument(
        "--trip", required=True, help="Private workspace name under .hikes"
    )
    parser.add_argument("--input", type=Path, help="Video folder, saved on first use")
    parser.add_argument("--pattern", help="Recursive source glob, e.g. 'GX*.mp4'")
    parser.add_argument(
        "--model", choices=["tiny", "base", "small"], help="Multilingual Whisper model"
    )
    parser.add_argument(
        "--prepare", action="store_true", help="Download missing model weights first"
    )
    parser.add_argument(
        "--writer",
        type=Path,
        help="Trusted executable reading JSON on stdin and writing pitches on stdout",
    )
    parser.add_argument(
        "--reserve",
        type=int,
        help="Reserve a previously ranked story by number and rerank",
    )
    parser.add_argument("--limit", type=int, default=8)


def run(args, project):
    if not re.fullmatch(r"[\w][\w .-]*", args.trip) or args.limit < 1:
        raise ValueError("Use a simple trip name and a positive limit")
    out = project / ".hikes" / args.trip
    settings = read(out / "settings.json", {})
    for field in ("pattern", "model", "input"):
        value = getattr(args, field)
        if value:
            settings[field] = str(value.resolve() if field == "input" else value)
    if "input" not in settings:
        raise ValueError("Supply --input for a new hike")
    root = Path(settings["input"]).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(root)
    model = settings.setdefault("model", "tiny")
    if model not in ("tiny", "base", "small"):
        raise ValueError("Invalid speech model")
    history = read(out / "history.json", [])
    if args.reserve is not None:
        previous = read(out / "stories.json", {}).get("ranked", [])
        if not 1 <= args.reserve <= len(previous):
            raise ValueError("Choose an existing rank from the last board")
        selected = previous[args.reserve - 1]
        old = read(out / "knowledge.json")["moments"]
        clips = [
            {k: old[mid][k] for k in ("key", "file", "start", "end")}
            for mid, _ in selected["beats"]
        ]
        history.append({"title": selected["title"], "clips": clips, "story": selected})

    files = inventory(root, out, settings.get("pattern", "*"))
    save(out / "settings.json", settings)
    if args.prepare:
        prepare(model)
    analyze(root, out, files, "vision-v1", vision)
    with ExitStack() as resources:
        analyze(root, out, files, "speech-" + model, lambda: speech(model, resources))
    data = knowledge(out, files, settings, read(out / "notes.json", {}))
    moments = data["moments"]
    evidence = packet(moments, history)
    save(
        out / "agent.json",
        {
            "brief": BRIEF,
            "columns": ["day", "file", "start", "checked", "scene", "speech"],
            "evidence": evidence,
            "avoid": [h["title"] for h in history],
        },
    )
    if args.writer:

        def writer(request):
            response = subprocess.run(
                [str(args.writer.resolve())],
                input=json.dumps(request),
                text=True,
                check=False,
                capture_output=True,
                timeout=600,
            )
            if response.returncode:
                raise ValueError("Writer failed: " + response.stderr[-500:])
            return json.loads(response.stdout)

        generated, rounds = workshop(writer, evidence, moments, history)
        save(out / "rounds.json", rounds)
        save(out / "generated.json", generated)
    candidates = [("Editorial", p) for p in read(out / "pitches.json", [])]
    candidates.extend(("Writer", p) for p in read(out / "generated.json", []))
    result = shortlist(candidates, moments, history, args.limit)
    html = board(
        args.trip, root, data, result, settings.get("account", "MemoryCurator")
    )
    save(out / "knowledge.json", data)
    save(out / "stories.json", result)
    save(out / "history.json", history)
    (out / "review.html").write_text(html, encoding="utf8")
    print(
        f"{len(data['sources'])} unique videos, {len(moments)} moments, {len(result['ranked'])} pitches"
    )
    print(out / "review.html")
    return 0
