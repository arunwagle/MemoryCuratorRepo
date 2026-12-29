"""Reuse local, pre-editorial observations across products of one exact collection."""

import os
import shutil
from pathlib import Path

from ..common.media import inputs
from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold, private_dir
from ..operations.scratch import temporary
from .contracts import load, write
from .storage import digest

FILES = (
    "timeline.json",
    "selection.json",
    "inventory.json",
    "settings.json",
    "analysis.json",
    "knowledge.json",
    "selected-timeline.json",
    "intelligence.json",
)


def location(root, source, snapshot):
    return root / ("analysis-" + digest(["private-video-v1", str(source), snapshot]))


def seal(folder, root, source, snapshot):
    """Seal only the shared analysis, before importing editorial corrections."""
    dest = location(root, source, snapshot)
    if dest.exists() or (folder / "source-speech.json").exists():
        return
    if not all((folder / k).is_file() for k in FILES):
        return
    report = load(folder / "selection.json")["sources"]
    if set(report) != {str(p.relative_to(source)) for p in inputs(source)}:
        return
    if any(row.get("kind") != "video" for row in report.values()):
        return
    if load(folder / "settings.json")["input"] != str(source):
        raise Hold("source_changed")
    with temporary(root) as (tmp, _):
        stage = Path(tmp) / "analysis"
        stage.mkdir(mode=0o700)
        manifest = {}
        for path in [
            *(folder / k for k in FILES),
            *(folder / "cache" / "vision-v1").glob("*"),
        ]:
            if not path.is_file() or path.resolve() != path:
                raise Hold("unsafe_cache")
            relative = str(path.relative_to(folder))
            target = stage / relative
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, target)
            manifest[relative] = fingerprint(target)
        write(stage / "manifest.json", {"snapshot": snapshot, "files": manifest})
        try:
            stage.rename(dest)
        except OSError:
            if not dest.is_dir():
                raise


def restore(root, source, snapshot, work):
    cached = location(root, source, snapshot)
    if not os.path.lexists(cached):
        return
    manifest = load(private_dir(cached) / "manifest.json")
    if manifest["snapshot"] != snapshot or not set(FILES) <= manifest["files"].keys():
        raise Hold("stale_analysis")
    dest = private_dir(work / "shared-analysis", create=True)
    for entry in dest.rglob("*"):
        key = str(entry.relative_to(dest))
        if entry.is_symlink() or (
            key not in manifest["files"] and key not in {"cache", "cache/vision-v1"}
        ):
            raise Hold("unsafe_cache_entry")
    for name, sha in manifest["files"].items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise Hold("unsafe_cache_entry")
        path = cached / name
        if name not in FILES and not (
            path.parent == cached / "cache/vision-v1"
            and path.suffix in (".jpg", ".json")
        ):
            raise Hold("unsafe_cache_entry")
        if path.resolve() != path or not path.is_file() or fingerprint(path) != sha:
            raise Hold("stale_analysis")
        target = dest / name
        if target.resolve() != target:
            raise Hold("unsafe_cache_entry")
        target.parent.mkdir(exist_ok=True, parents=True)
        if not target.exists():
            shutil.copyfile(path, target)
        if fingerprint(target) != sha:
            raise Hold("stale_analysis")
