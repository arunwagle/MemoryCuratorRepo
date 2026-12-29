"""Assemble the C04 offline targets from the pinned Mac archive on an isolated build host."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_local_bundle import LOCAL, load_lock, unpack, verify
from mac_signing import DeveloperID, native, signing_options

ROOT = LOCAL.parents[1]
TARGET = "macos-arm64"
SITE = "python/lib/python3.12/site-packages/memory_curator_engine"
COMPAT = {
    "Target": TARGET,
    "LockSHA256": "",
    "MinOS": "14",
    "Launcher": "0.1.0",
    "Python": "3.12.16",
    "PostgreSQL": "16.16",
    "Extensions": "vector-0.6.2",
    "Temporal": "1.33.0",
    "SDK": "1.38.0",
    "ApplicationSchema": "0001_probe",
    "TemporalSchema": "1.19",
    "VisibilitySchema": "1.15",
    "Worker": "mc_probe_v1",
    "Workflow": "1",
    "PayloadReader": "1",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root, *, dependencies_only=False, target=TARGET):
    tracked = (
        set()
        if dependencies_only
        else set(
            subprocess.check_output(
                ["git", "ls-files", "-z", "--", "memory_curator_engine"],
                cwd=ROOT,
                text=True,
            ).split("\0")
        )
    )
    for folder, prefix in [
        (root / "python", "python"),
        (root / "pg", "postgres"),
        (root / "schemas", "temporal/schemas"),
        (ROOT / "memory_curator_engine", SITE),
    ]:
        if dependencies_only and prefix == SITE:
            continue
        for path in sorted(folder.rglob("*")):
            rel = path.relative_to(folder)
            if path.is_symlink() and target == "linux-x86_64" and path.is_file():
                path = path.resolve(strict=True)
                path.relative_to(folder.resolve())
            if path.is_symlink() or not path.is_file():
                continue
            if "__pycache__" in rel.parts or path.suffix in (".pyc", ".a", ".pyo"):
                continue
            if prefix == "python" and (
                set(rel.parts)
                & {
                    "tests",
                    "test",
                    "include",
                    "pip",
                    "ensurepip",
                    "idlelib",
                    "turtledemo",
                }
                or rel.parts[0] == "bin"
                and rel.name != "python3.12"
            ):
                continue
            if (
                prefix == SITE
                and path.suffix != ".py"
                and rel.as_posix()
                not in {
                    "vision/observe.swift",
                    "vision/models/LICENSE",
                    "vision/models/face_detection_yunet_2023mar.onnx",
                }
            ):
                continue
            if prefix == SITE and path.relative_to(ROOT).as_posix() not in tracked:
                raise ValueError("unreviewed_application_file")
            yield prefix + "/" + rel.as_posix(), path
    for name in (
        "temporal-server",
        "temporal-sql-tool",
        "config/development-postgres12.yaml",
        "identity.cnf",
    ):
        yield "temporal/" + name, root / name
    for name in ("loopback.cnf", "pg_hba.conf"):
        yield "postgres/" + name, LOCAL / "postgres" / name
    for name in ("env.py", "versions/0001_probe.py"):
        yield (
            "migrations/" + name,
            ROOT / "memory_curator_engine/persistence/migrations" / name,
        )
    yield "sbom.json", LOCAL / f"locks/{target}.json"


def assemble(root, out, build, release, signer=None):
    if signer is None and build != "0" * 40:
        raise ValueError("developer_id_required")
    if not re.fullmatch("[0-9a-f]{40}", build) or release < 1:
        raise ValueError("invalid_release")
    files = {}
    seen = set()
    archive = out / "runtime.zip"
    entries = sorted(inventory(root))
    replacements = {}
    if signer:
        for name, path in entries:
            if not native(path):
                continue
            if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
                raise ValueError("native_file_outside_staging")
            before = sha(path)
            signer.sign(path)
            if name in ("temporal/temporal-server", "temporal/temporal-sql-tool"):
                replacements[before.encode()] = sha(path).encode()
        if len(replacements) != 2:
            raise ValueError("missing_temporal_binaries")
    with ZipFile(
        archive, "x", compression=ZIP_DEFLATED, allowZip64=False, compresslevel=1
    ) as z:
        for name, path in entries:
            if (
                name.lower() in seen
                or len(name) > 512
                or not re.fullmatch(r"[a-zA-Z0-9_+.@/-]+", name)
            ):
                raise ValueError(f"Invalid target name {name}")
            seen.add(name.lower())
            mode = "0755" if os.access(path, os.X_OK) else "0644"
            item = ZipInfo(name)
            item.external_attr = (0o100000 | int(mode, 8)) << 16
            item.compress_type = ZIP_DEFLATED
            data = path.read_bytes()
            # The input lock binds upstream bytes. Runtime checks must bind signed bytes.
            if name == SITE + "/operations/temporal.py":
                for original, signed in replacements.items():
                    if data.count(original) != 1:
                        raise ValueError("temporal_input_pin")
                    data = data.replace(original, signed)
                replacements.clear()
            z.writestr(item, data, compresslevel=1)
            files[name] = {
                "Mode": mode,
                "Size": len(data),
                "SHA256": hashlib.sha256(data).hexdigest(),
            }
    if replacements:
        raise ValueError("missing_temporal_module")
    lock = files["sbom.json"]["SHA256"]
    manifest = {
        "Schema": 2,
        "Release": release,
        "MinimumSafe": release,
        "Build": build,
        "Artifact": "runtime.zip",
        "SHA256": sha(archive),
        "SBOMDigest": lock,
        "Bytes": archive.stat().st_size,
        "Expanded": sum(f["Size"] for f in files.values()),
        "Requires": {**COMPAT, "LockSHA256": lock},
        "Files": files,
    }
    raw = json.dumps(manifest, separators=(",", ":")).encode()
    if (
        len(raw) > 2**20
        or len(files) > 10000
        or manifest["Bytes"] > 2**31
        or manifest["Expanded"] > 6 * 2**30
    ):
        raise ValueError("target_limits")
    (out / "manifest.json").write_bytes(raw)
    print(f"Prepared {len(files)} files for signing. Manifest bytes {len(raw)}")


def prepare(archive, root, *, target=TARGET):
    raw, items = load_lock(target)
    copy = root / "probe.zip"
    shutil.copyfile(archive, copy)
    verify(copy, raw, items)
    python = unpack(root, copy, items)
    pg = root / "pg"
    wheel = next(i for i in items if i["role"] == "vector")
    with ZipFile(root / wheel["path"]) as source:
        tool = pg / "bin/pg_controldata"
        with tool.open("xb") as stream:
            stream.write(source.read("pgserver/pginstall/bin/pg_controldata"))
        tool.chmod(0o700)
    if target == TARGET:
        subprocess.run(
            [
                "/usr/bin/swiftc",
                "-warnings-as-errors",
                "-module-cache-path",
                root / "swift-cache",
                LOCAL / "postgres/Keychain.swift",
                "-o",
                pg / "bin/keychain-helper",
            ],
            check=True,
            timeout=120,
        )
    shutil.copy(LOCAL / "temporal/identity.cnf", root / "identity.cnf")
    return python


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--release", type=int, required=True)
    signing_options(parser)
    args = parser.parse_args()
    signer = DeveloperID(args.identity, args.team)
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("Requires Apple Silicon")
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        parser.error("Build from a clean checkout")
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp).resolve()
        prepare(args.archive, work)
        if args.output.exists() or args.output.is_symlink():
            parser.error("Output already exists")
        with tempfile.TemporaryDirectory(dir=args.output.parent) as staging:
            kit = Path(staging) / "kit"
            kit.mkdir(mode=0o700)
            assemble(work, kit, commit, args.release, signer)
            kit.rename(args.output)
