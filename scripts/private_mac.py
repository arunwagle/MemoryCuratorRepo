"""Run a trusted source checkout on a private Apple Silicon Mac."""

import argparse
import fcntl
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_local_bundle import assemble, digest, load_lock, verify

TARGET = "macos-arm64"
ENV = {
    "PATH": "/usr/bin:/bin",
    "LC_ALL": "C",
    "HF_HUB_OFFLINE": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
}
HOSTS = {
    "files.pythonhosted.org",
    "codeload.github.com",
    "github.com",
    "repo.maven.apache.org",
}


def private(path, *, create=True):
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if (
        path.resolve() != path
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or not stat.S_ISDIR(info.st_mode)
    ):
        raise ValueError("unsafe_private_directory")
    return path


def fetch(cache, item):
    url = item["url"]
    relative = Path(item["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("unsafe_dependency_path")
    target = cache / relative
    parent = cache
    for component in relative.parent.parts:
        parent = private(parent / component)
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in HOSTS:
        raise ValueError("unapproved_dependency_host")
    if target.is_file() and not target.is_symlink():
        with target.open("rb") as stream:
            if digest(stream) == item["sha256"]:
                return
    with tempfile.TemporaryDirectory(dir=cache) as d:
        candidate = Path(d) / "artifact"
        subprocess.run(
            [
                "/usr/bin/curl",
                "-q",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--retry",
                "2",
                "--connect-timeout",
                "15",
                "--max-time",
                "600",
                "--max-filesize",
                str(item["bytes"]),
                "-o",
                candidate,
                url,
            ],
            check=True,
            env=ENV,
            timeout=1900,
        )
        with candidate.open("rb") as stream:
            if (
                candidate.stat().st_size != item["bytes"]
                or digest(stream) != item["sha256"]
            ):
                raise ValueError("dependency_mismatch")
        candidate.replace(target)


def encoded(data):
    return json.dumps(data, separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stage(work, archive, destination):
    # Invoked only by the pinned Python after the bootstrap verified its bytes.
    from build_mac_kit import inventory, prepare

    prepare(archive, work)
    files = {}
    for name, source in inventory(work, dependencies_only=True):
        out = destination / name
        out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with source.open("rb") as src, out.open("xb") as dest:
            shutil.copyfileobj(src, dest)
        out.chmod(0o500 if os.access(source, os.X_OK) else 0o400)
        with out.open("rb") as stream:
            files[name] = {
                "SHA256": digest(stream),
                "mode": stat.S_IMODE(out.stat().st_mode),
            }
    return files


def provision(root, raw, items, offline):
    if shutil.disk_usage(root).free < 5 * 1024**3:
        raise ValueError("need_5_gib_free")
    with tempfile.TemporaryDirectory(dir=root) as d:
        temp = Path(d)
        archive = temp / "verified.zip"
        if offline:
            shutil.copyfile(offline, archive)
        else:
            cache = private(root / "dependencies")
            print(
                "Preparing pinned private dependencies (343 MB on a fresh Mac).",
                file=sys.stderr,
            )
            for item in items:
                fetch(cache, item)
            assemble(cache, archive, raw, items)
        verify(archive, raw, items)
        py = next(i for i in items if i["role"] == "python")
        with ZipFile(archive) as bundle:
            bundle.extract(py["path"], temp)
        subprocess.run(
            ["/usr/bin/tar", "-xf", temp / py["path"], "-C", temp],
            env=ENV,
            timeout=90,
            check=True,
        )
        install = private(temp / "installation")
        state = private(install / "state")
        generation = uuid.uuid4().hex
        runtime = private(private(install / "runtimes") / generation)
        build = private(temp / "build")
        # Fixed code, no command interpolation. Source and operator are the trust boundary.
        runner = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from private_mac import stage,encoded
Path(sys.argv[5]).write_bytes(encoded(stage(*map(Path,sys.argv[2:5]))))
"""
        subprocess.run(
            [
                temp / "python/bin/python3.12",
                "-I",
                "-B",
                "-c",
                runner,
                HERE,
                build,
                archive,
                runtime,
                temp / "index",
            ],
            check=True,
            timeout=480,
            env={**ENV, "HOME": d, "TMPDIR": d},
            stdout=sys.stderr,
        )
        files = json.loads((temp / "index").read_bytes())
        identity = uuid.uuid4().hex
        artifact = sha(raw)
        manifest = encoded(
            {
                "profile": "private-source-v1",
                "Release": 1,
                "SHA256": artifact,
                "Requires": {"ApplicationSchema": "0001_probe"},
                "Files": files,
            }
        )
        (state / "manifest.json").write_bytes(manifest)
        (runtime / "generation.json").write_bytes(
            encoded([identity, generation, sha(manifest), artifact])
        )
        (state / "installation.json").write_bytes(
            encoded(
                {
                    "schema_version": 1,
                    "installation_id": identity,
                    "revision": 1,
                    "active_generation": "",
                    "previous_generation": "",
                    "candidate_generation": generation,
                    "phase": "staged",
                    "artifact_sha256": artifact,
                    "manifest_sha256": sha(manifest),
                    "release": 1,
                }
            )
        )
        install.rename(root / "installation")


def validate(base, raw):
    state = private(base / "state", create=False)
    journal = json.loads((state / "installation.json").read_bytes())
    data = (state / "manifest.json").read_bytes()
    manifest = json.loads(data)
    if (
        manifest["profile"] != "private-source-v1"
        or sha(data) != journal["manifest_sha256"]
        or sha(raw) != manifest["SHA256"]
    ):
        raise ValueError("source_runtime_requires_review")
    generation = journal["candidate_generation"]
    if uuid.UUID(generation).hex != generation:
        raise ValueError("invalid_generation")
    runtime = private(
        private(base / "runtimes", create=False) / generation, create=False
    )
    files = manifest["Files"]
    found = set()
    for path in runtime.rglob("*"):
        if path.is_symlink():
            raise ValueError("runtime_link")
        if path.is_dir() or path == runtime / "generation.json":
            continue
        name = path.relative_to(runtime).as_posix()
        info = path.lstat()
        if (
            name not in files
            or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != files[name]["mode"]
        ):
            raise ValueError("unexpected_runtime_entry")
        with path.open("rb") as stream:
            if digest(stream) != files[name]["SHA256"]:
                raise ValueError("runtime_changed")
        found.add(name)
    if found != set(files):
        raise ValueError("incomplete_runtime")
    marker = encoded([journal["installation_id"], generation, sha(data), sha(raw)])
    if (runtime / "generation.json").read_bytes() != marker or journal[
        "artifact_sha256"
    ] != sha(raw):
        raise ValueError("generation_mismatch")
    return runtime / "python/bin/python3.12"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", type=Path, help="Optional offline pinned archive for first setup"
    )
    parser.add_argument(
        "action", choices=["setup", "doctor", "create", "draft", "deliver"]
    )
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument(
        "--only", choices=["albums", "reels", "documentary", "timeline", "capsule"]
    )
    parser.add_argument(
        "--stage",
        choices=["plan", "review", "deliver"],
        help="Run one private create stage",
    )
    args = parser.parse_args()
    if args.stage and args.action != "create":
        parser.error("--stage is only for create")
    if (
        platform.system() != "Darwin"
        or platform.machine() != "arm64"
        or int(platform.mac_ver()[0].split(".")[0]) < 14
    ):
        parser.error(
            "Private source setup currently supports Apple Silicon macOS 14 or newer"
        )
    if (args.action in ("create", "draft", "deliver")) != bool(args.folder) or (
        args.only and not args.folder
    ):
        parser.error("Supply a media folder for create, draft or deliver")
    os.umask(0o077)
    home = Path.home().resolve()
    parent = home / "Library/Application Support"
    root = parent / "MemoryCurator Source"
    base = root / "installation"
    if args.folder:
        args.folder = args.folder.resolve(strict=True)
        if (
            not args.folder.is_dir()
            or args.folder in (Path("/"), home)
            or root.is_relative_to(args.folder)
            or args.folder.is_relative_to(root)
            or args.folder == HERE.parent
        ):
            parser.error("Choose a separate collection directory")
    raw, items = load_lock(TARGET)
    if args.action == "doctor" and not base.exists():
        print('{"profile":"private-source","state":"absent"}')
        return 3
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(root)
    lock = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not os.path.lexists(base):
            if args.action == "deliver":
                raise ValueError("no_private_draft")
            provision(root, raw, items, args.archive)
        python = validate(private(base), raw)
        if not args.folder:
            print(
                json.dumps(
                    {
                        "profile": "private-source",
                        "state": "verified",
                        "services": "on-demand",
                        "release_qualified": False,
                    }
                )
            )
            return 0
        if args.action == "create":
            workspace = private(root / "collections")
            runner = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.cli import main;sys.exit(main())"
            command = [
                python,
                "-I",
                "-B",
                "-c",
                runner,
                HERE.parent,
                "create",
                args.folder,
            ]
            if args.only:
                command += ["--only", args.only]
            if args.stage:
                command += ["--stage", args.stage]
            return subprocess.run(
                [
                    "/usr/bin/sandbox-exec",
                    "-p",
                    "(version 1)(allow default)(deny network*)",
                    *command,
                ],
                cwd=workspace,
                env={
                    **ENV,
                    "HOME": str(home),
                    "OMP_NUM_THREADS": "1",
                    "OPENBLAS_NUM_THREADS": "1",
                },
                check=False,
            ).returncode
        runner = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.studio.private import main;sys.exit(main())"
        return subprocess.run(
            [
                python,
                "-I",
                "-B",
                "-c",
                runner,
                HERE.parent,
                base,
                args.action,
                args.folder,
                args.only or "all",
            ],
            env={**ENV, "HOME": str(home)},
            cwd=base,
            check=False,
        ).returncode
    finally:
        os.close(lock)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BlockingIOError:
        sys.exit("Private studio is busy. Retry after the active run.")
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Private setup stopped ({error}). Existing data was preserved.")
