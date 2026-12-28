"""Offline repository checks. Parse documentation examples without running them."""

import json
import re
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import ZipFile

import yaml
from markdown_it import MarkdownIt
from PIL import Image

from memory_curator_engine.cli import build_parser
from memory_curator_engine.common.phases import PHASES

ROOT = Path(__file__).resolve().parents[1]
DIAGRAM = ROOT / "docs/MemoryCurator_Flow_Diagram.drawio"
PRIVATE = {
    ".hikes",
    "memorycurator output",
    "input_data",
    ".env",
    ".venv",
    "__pycache__",
}
MEDIA = {
    ".mp4",
    ".m4v",
    ".mov",
    ".jpg",
    ".jpeg",
    ".heic",
    ".heif",
    ".wav",
    ".mp3",
    ".zip",
    ".pdf",
    ".pyc",
}


def check_path(name):
    path = Path(name)
    suffix = path.suffix.casefold()
    if (
        PRIVATE.intersection(p.casefold() for p in path.parts)
        or suffix in MEDIA
        or (suffix == ".png" and path.parent.name != "docs")
    ):
        raise ValueError(f"Review private or generated file: {name}")


def check_link(path, link):
    url = urlsplit(link)
    if url.scheme or url.netloc:
        return
    target = (path.parent / unquote(url.path)).resolve() if url.path else path
    if not target.is_relative_to(ROOT) or not target.exists():
        raise ValueError(f"{path}: invalid local link {link}")
    if url.fragment:
        anchors = {
            re.sub(r"[^\w -]", "", line.lstrip("# ").lower()).strip().replace(" ", "-")
            for line in target.read_text(encoding="utf8").splitlines()
            if line.startswith("#")
        }
        if unquote(url.fragment) not in anchors:
            raise ValueError(f"{path}: missing anchor {link}")


def check_commands(code, parser):
    for line in code.replace("\\\n", " ").splitlines():
        match = re.match(
            r"^(?:\S*python3? (?:-B )?-m memory_curator_engine |memory-curator )(.+)",
            line,
        )
        if not match or match[1] == "--help":
            continue
        args = parser.parse_args(shlex.split(match[1]))
        if (
            args.command in {p.command for p in PHASES} - {"inventory"}
            or args.command == "reset"
        ) and not (args.config or getattr(args, "trip", None)):
            raise ValueError(f"Missing config or trip in {line}")


def check_docs(path, md, parser):
    source = path.read_text(encoding="utf8")
    if source.startswith("---\n"):
        _, front, source = source.split("---", 2)
        if not yaml.safe_load(front).get("name"):
            raise ValueError(f"Missing name in {path}")
    for token in md.parse(source):
        for child in token.children or []:
            if child.type in {"link_open", "image"}:
                check_link(path, child.attrGet("href") or child.attrGet("src"))
        if token.type != "fence":
            continue
        if token.info == "json":
            json.loads(token.content)
        if token.info in ("yaml", "yml"):
            yaml.safe_load(token.content)
        if token.info in ("sh", "bash"):
            subprocess.run(["bash", "-n"], input=token.content, text=True, check=True)
            check_commands(token.content, parser)


def check_diagram():
    cells = ElementTree.parse(DIAGRAM).findall(".//mxCell")
    ids = {c.get("id") for c in cells}
    labels = {c.get("value", "").casefold() for c in cells}
    if len(ids) != len(cells) or any(
        c.get(key) not in ids
        for c in cells
        for key in ("parent", "source", "target")
        if c.get(key)
    ):
        raise ValueError("Broken diagram references")
    for phase in PHASES:
        if phase.title.casefold() not in labels:
            raise ValueError(f"Missing diagram phase {phase.title}")


def check_v2_diagrams(files):
    sources = {
        Path(f).stem
        for f in files
        if f.startswith("docs/v2/") and f.endswith(".drawio")
    }
    previews = {
        Path(f).stem[3:]
        for f in files
        if f.startswith("docs/V2_") and f.endswith(".png")
    }
    if not sources or sources != previews:
        raise ValueError(f"Missing V2 diagram source or preview: {sources ^ previews}")
    for name in sources:
        model = ElementTree.parse(ROOT / "docs/v2" / (name + ".drawio")).find(
            ".//mxGraphModel"
        )
        if model is None:
            raise ValueError(f"Missing editable diagram: {name}")
        cells = model.findall(".//mxCell")
        ids = {cell.get("id") for cell in cells}
        if (
            not cells
            or None in ids
            or len(ids) != len(cells)
            or any(
                cell.get(key) not in ids
                for cell in cells
                for key in ("parent", "source", "target")
                if key in cell.attrib
            )
        ):
            raise ValueError(f"Broken V2 diagram references: {name}")
        with Image.open(ROOT / "docs" / f"V2_{name}.png") as image:
            if image.width * int(model.get("pageHeight")) != image.height * int(
                model.get("pageWidth")
            ):
                raise ValueError(f"V2 diagram preview has wrong aspect ratio: {name}")


def check_packages(dist):
    (wheel,) = dist.glob("*.whl")
    (source,) = dist.glob("*.tar.gz")
    with ZipFile(wheel) as archive:
        wheel_files = set(archive.namelist())
    with tarfile.open(source) as archive:
        source_files = {m.name.split("/", 1)[1] for m in archive if m.isfile()}
    for file in wheel_files | source_files:
        check_path(file)
        if file.endswith(".png") and file != "docs/MemoryCurator_Flow_Diagram.png":
            raise ValueError(f"Unexpected artwork in distribution: {file}")
    for file in (
        "observe.swift",
        "models/LICENSE",
        "models/face_detection_yunet_2023mar.onnx",
    ):
        if "memory_curator_engine/vision/" + file not in wheel_files & source_files:
            raise ValueError(f"Missing package asset {file}")
    required = {
        ".agents/skills/memory-curator/SKILL.md",
        ".agents/skills/memory-curator/agents/openai.yaml",
        "scripts/check_r0.py",
        "scripts/smoke_trip.py",
        "tests/contracts/expected/v1.json",
    }
    required.update(
        file.relative_to(ROOT).as_posix()
        for file in (ROOT / "tests/contracts").glob("*.py")
    )
    if missing := required - source_files:
        raise ValueError(f"Missing source assets: {sorted(missing)}")


def main():
    files = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, text=True)
        .strip("\0")
        .split("\0")
    )
    md = MarkdownIt("commonmark").enable("table")
    parser = build_parser()
    for file in files:
        check_path(file)
        path = ROOT / file
        if path.suffix == ".md":
            check_docs(path, md, parser)
        elif path.suffix == ".png":
            with Image.open(path) as image:
                if image.getexif():
                    raise ValueError(f"Review image metadata: {file}")
                image.load()
        elif path.suffix in {".yaml", ".yml"}:
            yaml.safe_load(path.read_text(encoding="utf8"))
    check_diagram()
    check_v2_diagrams(files)
    if len(sys.argv) > 1:
        check_packages(Path(sys.argv[1]))
    print("Repository checks passed.")


if __name__ == "__main__":
    main()
