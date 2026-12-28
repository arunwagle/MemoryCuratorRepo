"""Reconcile one local numbered edition with immutable per-product receipts."""

import fcntl
import os
import shutil
import tempfile
from pathlib import Path

from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from .storage import digest


def verify(directory, expected):
    if directory.resolve() != directory or not directory.is_dir():
        raise Hold("unsafe_edition")
    found = {}
    for file in directory.iterdir():
        if file.is_symlink() or not file.is_file() or file.stat().st_nlink != 1:
            raise Hold("unsafe_edition")
        found[file.name] = fingerprint(file)
    if found != expected:
        raise Hold("edition_conflict")


def publish_private(studio, key, report):
    selected = {
        name: item for name, item in report.items() if item["state"] == "delivered"
    }
    if not selected:
        return
    files = {}
    expected = {}
    for product, item in selected.items():
        row = studio.store.latest(key, product)
        if (
            row["stage"] != "delivered"
            or row["payload"]["revision"] != item["revision"]
        ):
            raise Hold("missing_receipt")
        for name, checksum in row["payload"]["files"].items():
            if name in files or Path(name).name != name:
                raise Hold("ambiguous_output")
            src = studio.root / "editions" / (key.hex + "-" + product) / name
            if src.resolve() != src or not src.is_file():
                raise Hold("unsafe_delivery")
            files[name] = src
            expected[name] = checksum
    delivery = studio.source / "MemoryCurator Output"
    delivery.mkdir(mode=0o700, exist_ok=True)
    if delivery.resolve() != delivery:
        raise Hold("unsafe_destination")
    lock = os.open(delivery, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        scope = "edition-" + digest(sorted(selected))
        receipt = studio.store.latest(key, scope)
        if receipt:
            number = receipt["payload"]["number"]
            if (
                receipt["payload"]["files"] != expected
                or type(number) is not int
                or not 0 < number < 10000
            ):
                raise Hold("edition_conflict")
        else:
            number = next(
                (
                    i
                    for i in range(1, 10000)
                    if not os.path.lexists(delivery / f"Edition {i:02}")
                ),
                None,
            )
            if number is None:
                raise Hold("edition_limit")
            studio.store.append(
                key, scope, 1, "reserved", {"number": number, "files": expected}
            )
        dest = delivery / f"Edition {number:02}"
        if not os.path.lexists(dest):
            if receipt and receipt["stage"] == "exported":
                raise Hold("edition_missing")
            with tempfile.TemporaryDirectory(dir=delivery) as tmp:
                stage = Path(tmp) / "edition"
                stage.mkdir(mode=0o700)
                for name, path in files.items():
                    shutil.copyfile(path, stage / name)
                    with (stage / name).open("rb") as copied:
                        os.fsync(copied.fileno())
                verify(stage, expected)
                if os.path.lexists(dest):
                    raise Hold("edition_conflict")
                stage.rename(dest)
        verify(dest, expected)
        os.fsync(lock)
        studio.store.append(
            key, scope, 2, "exported", {"number": number, "files": expected}
        )
        for item in selected.values():
            item["files"] = {name: str(dest / name) for name in item["files"]}
    finally:
        os.close(lock)
