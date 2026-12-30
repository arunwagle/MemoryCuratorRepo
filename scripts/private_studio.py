"""Run a trusted source checkout on a supported private workstation."""

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_local_bundle import assemble, digest, load_lock, verify

sys.path.insert(0, str(HERE.parent))
from memory_curator_engine.operations import host, scratch
from memory_curator_engine.operations.isolation import isolated

TARGET = host.target()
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
    with scratch.temporary(cache) as (d, lease):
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
            pass_fds=(lease,),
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

    prepare(archive, work, target=TARGET)
    files = {}
    for name, source in inventory(work, dependencies_only=True, target=TARGET):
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
    with scratch.temporary(root) as (temp, lease):
        archive = temp / "verified.zip"
        if offline:
            shutil.copyfile(offline, archive)
        else:
            cache = private(root / "dependencies")
            print(
                "Preparing pinned private dependencies.",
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
            pass_fds=(lease,),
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
from private_studio import stage,encoded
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
            env={**ENV, "HOME": str(temp), "TMPDIR": str(temp)},
            pass_fds=(lease,),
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


def review_cost(args, route, model, samples):
    from memory_curator_engine.studio.forecast import decision, forecast, summary
    from memory_curator_engine.studio.run_budget import DEFAULT_RUN_CENTS

    try:
        report = forecast(
            args.folder,
            product=args.only,
            request=route,
            reel=args.reel,
            model=args.pricing_model,
            host_model=model,
            samples=samples,
            rerender=args.rerender,
            review_model=args.review_model,
            budget_cents=DEFAULT_RUN_CENTS
            if args.budget_cents is None
            else args.budget_cents,
            other_api_cents=args.other_api_cents or 0,
            revisions=args.extra_edits or 0,
        )
        status = decision(report, args.approve_quote)
    except (ValueError, OSError, OverflowError) as exc:
        print(
            json.dumps(
                {
                    "state": "held",
                    "reason": str(exc)
                    if isinstance(exc, ValueError)
                    else "inventory_unavailable",
                    "decision": "cost_unknown",
                    "paid_execution_enabled": False,
                }
            )
        )
        return 3
    print(summary(report, status), file=sys.stderr, flush=True)
    if args.quote_only or status == "approve_increase_or_abort":
        print(json.dumps(report))
        return 0 if args.quote_only else 3
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", type=Path, help="Optional offline pinned archive for first setup"
    )
    parser.add_argument(
        "action",
        choices=[
            "setup",
            "doctor",
            "cleanup",
            "estimate",
            "usage",
            "audio-preview",
            "speech-review",
            "footage-review",
            "preferences",
            "transcribe",
            "create",
            "draft",
            "deliver",
        ],
    )
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument(
        "--only",
        choices=["albums", "reels", "documentary", "timeline", "capsule", "slideshows"],
    )
    parser.add_argument(
        "--stage",
        choices=["plan", "review", "deliver"],
        help="Run one private create stage",
    )
    parser.add_argument(
        "--approve-scope", help="Authorize this exact GoPro audio quote"
    )
    parser.add_argument("--max-cents", type=int)
    parser.add_argument(
        "--approve-increase",
        action="store_true",
        help="Confirm a higher total for this run ID and approved audio scope",
    )
    parser.add_argument(
        "--run-id", help="Reuse the first transcription preview's run ID"
    )
    parser.add_argument(
        "--run-budget-cents",
        type=int,
        help="Total cap across approved scopes in this run",
    )
    parser.add_argument(
        "--request", help="One product or a themed reel, in natural language"
    )
    parser.add_argument("--reel", type=int)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Remove abandoned studio scratch with cleanup",
    )
    from memory_curator_engine.studio.forecast import add_options, has_options

    parser.add_argument(
        "--question", help="Usage report for a run ID, last run, daily or monthly costs"
    )
    parser.add_argument(
        "--backfill",
        action="store_true",
        help="Match prior Codex deliveries from this checkout",
    )
    add_options(parser)
    args = parser.parse_args()
    if (args.question is not None or args.backfill) and args.action != "usage":
        parser.error("--question and --backfill require usage")
    if has_options(args) and args.action not in ("create", "draft", "deliver"):
        parser.error("Production estimates require create, draft or deliver")
    if args.quote_only and args.approve_quote is not None:
        parser.error("Quote previews cannot approve an increase")
    if args.action == "estimate":
        from memory_curator_engine.studio.token_cost import main as estimate

        if len(sys.argv) != 2:
            parser.error("estimate accepts a JSON report on stdin only")
        return estimate()
    if args.apply and args.action != "cleanup":
        parser.error("--apply requires cleanup")
    if args.action == "cleanup" and (args.archive or args.only):
        parser.error("cleanup accepts only --apply")
    intent = None
    route = None
    if args.request is not None:
        from memory_curator_engine.intent import resolve

        if args.action != "create" or args.only or args.reel is not None:
            parser.error("Use --request alone with create")
        try:
            route = resolve(args.request)
        except ValueError as exc:
            parser.error(str(exc))
        args.only = route["product"]
        args.reel = route.get("reel")
        if "topic" in route or "edition" in route:
            intent = "intent=" + json.dumps(route)
        if "topic" in route and not args.stage:
            args.stage = "plan"
    if args.reel is not None and (
        args.action != "create" or args.only != "reels" or args.reel < 1
    ):
        parser.error("--reel requires create --only reels and a positive recipe number")
    if args.action in ("footage-review", "preferences") and args.only:
        parser.error("This action covers the entire collection")
    if args.approve_increase and not (
        args.action == "transcribe"
        and args.approve_scope
        and args.run_id
        and args.run_budget_cents is not None
    ):
        parser.error(
            "--approve-increase requires an approved scope, run ID and new run budget"
        )
    if args.action != "transcribe" and (
        args.run_id is not None or args.run_budget_cents is not None
    ):
        parser.error("Run budgets apply to transcribe only")
    if args.action == "transcribe":
        if args.only or bool(args.approve_scope) != (args.max_cents is not None):
            parser.error(
                "Paid transcription requires both --approve-scope and --max-cents"
            )
    elif args.approve_scope or args.max_cents is not None:
        parser.error("Audio approval only applies to transcribe")
    if args.stage and args.action != "create":
        parser.error("--stage is only for create")
    if not host.supported() or (TARGET == host.LINUX and os.geteuid() == 0):
        parser.error(
            "Use Apple Silicon macOS 14+ or non-root Linux x86-64 with glibc 2.35+"
        )
    if (
        args.action
        in (
            "audio-preview",
            "speech-review",
            "footage-review",
            "preferences",
            "transcribe",
            "create",
            "draft",
            "deliver",
        )
    ) != bool(args.folder) or (args.only and not args.folder):
        parser.error(f"Supply a folder for {args.action}")
    home = Path.home().resolve()
    root = host.studio_home(home)
    additions = []
    if args.action in ("create", "draft", "deliver", "usage"):
        from memory_curator_engine.studio.usage_history import history

        model, samples, additions = history(root, backfill=args.backfill)
    if args.action in ("create", "draft", "deliver"):
        result = review_cost(args, route, model, samples)
        if result is not None:
            return result
    os.umask(0o077)
    parent = root.parent
    if args.action == "cleanup" and not os.path.lexists(root):
        print(json.dumps(scratch.sweep(root, apply=args.apply)))
        return 0
    if TARGET == host.LINUX:
        for path in (home, home / ".local", parent):
            if path.is_symlink() or (
                path.exists()
                and (path.stat().st_uid != os.geteuid() or path.stat().st_mode & 0o022)
            ):
                raise ValueError("unsafe_studio_parent")
        # Detect missing kernel isolation before acquiring dependencies or
        # opening a collection. Never retry the worker without confinement.
        try:
            subprocess.run(
                isolated([sys.executable, "-IB", "-c", "pass"], []),
                env=ENV,
                cwd="/",
                timeout=10,
                check=True,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError):
            raise ValueError(
                "Linux worker isolation unavailable. Check Landlock ABI 3 and libseccomp2."
            ) from None
    base = root / "installation"
    if args.action == "audio-preview":
        args.folder = args.folder.resolve(strict=True)
        if not args.folder.is_relative_to(base / "studio") or args.only:
            parser.error("Choose a private plan workspace returned by the plan stage")
        parts = args.folder.relative_to(base / "studio").parts
        if (
            len(parts) != 5
            or parts[2] not in ("reels", "timeline", "documentary")
            or parts[3] != ".hikes"
            or not parts[4].startswith("auto-")
        ):
            parser.error("Expected a narrative plan workspace")
    elif args.folder:
        args.folder = args.folder.resolve(strict=True)
        if (
            not args.folder.is_dir()
            or args.folder in (Path("/"), home)
            or root.is_relative_to(args.folder)
            or args.folder.is_relative_to(root)
            or args.folder == HERE.parent
        ):
            parser.error("Choose a separate collection directory")
    if args.action in ("doctor", "usage") and not base.exists():
        print('{"profile":"private-source","state":"absent"}')
        return 3
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(root, create=args.action != "cleanup")
    lock = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "cleanup":
            print(json.dumps(scratch.sweep(root, apply=args.apply)))
            return 0
        if args.action not in ("doctor", "usage"):
            report = scratch.sweep(root, apply=True)
            if report["removed"] or report["skipped"]:
                print("Scratch cleanup:", json.dumps(report), file=sys.stderr)
        raw, items = load_lock(TARGET)
        if not os.path.lexists(base):
            if args.action == "deliver":
                raise ValueError("no_private_draft")
            provision(root, raw, items, args.archive)
        python = validate(private(base), raw)
        if additions or args.action == "usage":
            runner = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.studio.usage_db import main;sys.exit(main())"
            with scratch.temporary(root) as (directory, lease):
                answer = subprocess.run(
                    [python, "-I", "-B", "-c", runner, HERE.parent, base],
                    cwd=base,
                    env={**ENV, "HOME": str(home), "TMPDIR": str(directory)},
                    input=json.dumps(
                        {
                            "samples": additions,
                            "question": (args.question or "last")
                            if args.action == "usage"
                            else None,
                        }
                    ).encode(),
                    pass_fds=(lock, lease),
                    check=False,
                )
            if not answer.returncode:
                from memory_curator_engine.studio.usage_history import retire

                retire(root)
            if answer.returncode or args.action == "usage":
                return answer.returncode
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

        # Keep the lease alive if the launcher exits before its child.
        def run_child(command, *, env, cwd, check, capture=False):
            parent = cwd if args.action == "audio-preview" else root
            with scratch.temporary(parent) as (directory, lease):
                return subprocess.run(
                    command,
                    env={**env, "TMPDIR": str(directory)},
                    cwd=cwd,
                    check=check,
                    stdout=subprocess.PIPE if capture else None,
                    pass_fds=(lock, lease),
                )

        action = args.action
        if action == "audio-preview":
            destination = private(root / "auditions")
            folder = private(
                destination / hashlib.sha256(str(args.folder).encode()).hexdigest()
            )
            runner = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.studio.audio_preview import main;sys.exit(main())"
            return run_child(
                isolated(
                    [
                        python,
                        "-I",
                        "-B",
                        "-c",
                        runner,
                        HERE.parent,
                        args.folder,
                        folder,
                    ],
                    [HERE.parent / "memory_curator_engine", args.folder],
                    folder,
                ),
                env={**ENV, "HOME": str(folder)},
                cwd=folder,
                check=False,
            ).returncode
        if action == "speech-review" and args.only:
            parser.error("Speech review uses the complete collection")
        if action == "speech-review":
            # Optional offline model runs in the existing isolated discovery environment.
            local = HERE.parent / ".venv/bin/python"
            key = hashlib.sha256(
                json.dumps(str(args.folder), ensure_ascii=True).encode()
            ).hexdigest()
            existing = root / ("speech-" + key) / "speech-decisions.json"
            if local.is_file() and not existing.exists():
                names = {
                    p.name for p in args.folder.rglob("*") if p.suffix.lower() == ".mp4"
                }
                caches = [
                    p.parent
                    for p in root.glob("*/index.json")
                    if len(p.parent.name) == 64
                    and p.resolve() == p
                    and {row[0] for row in json.loads(p.read_bytes())["sources"]}
                    <= names
                ]
                if len(caches) == 1:
                    tool = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.studio.offline_review import main;sys.exit(main())"
                    result = subprocess.run(
                        isolated(
                            [
                                local,
                                "-I",
                                "-B",
                                "-c",
                                tool,
                                HERE.parent,
                                args.folder,
                                caches[0],
                            ],
                            [
                                HERE.parent / "memory_curator_engine",
                                args.folder,
                                home / ".cache/huggingface",
                            ],
                            caches[0],
                        ),
                        env={**ENV, "HOME": str(home)},
                        cwd=base,
                        check=False,
                    )
                    if result.returncode:
                        return 3
            runner = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.studio.speech_review import main;sys.exit(main())"
            return run_child(
                [python, "-I", "-B", "-c", runner, HERE.parent, root, args.folder],
                env={**ENV, "HOME": str(home)},
                cwd=base,
                check=False,
            ).returncode
        if action == "transcribe":
            bus = {
                k: os.environ[k]
                for k in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")
                if TARGET == host.LINUX and k in os.environ
            }
            runner = "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.studio.transcription import main;sys.exit(main())"
            return run_child(
                [
                    python,
                    "-I",
                    "-B",
                    "-c",
                    runner,
                    HERE.parent,
                    root,
                    args.folder,
                    args.approve_scope or "",
                    str(args.max_cents if args.max_cents is not None else 0),
                    args.run_id if args.run_id is not None else uuid.uuid4().hex,
                    str(args.run_budget_cents)
                    if args.run_budget_cents is not None
                    else "",
                    *(["--approve-increase"] if args.approve_increase else []),
                ],
                env={**ENV, **bus, "HOME": str(home)},
                cwd=base,
                check=False,
            ).returncode
        if action == "create" and args.stage:
            action = "finish" if args.stage == "deliver" else args.stage
        # Temporal's native shutdown diagnostics write to descriptor 1 directly.
        # Keep the report channel private to Python in this one-shot child.
        runner = """import os, sys
report = os.dup(1)
os.dup2(2, 1)
sys.stdout = os.fdopen(report, "w", encoding="utf-8")
sys.path.insert(0,sys.argv.pop(1))
from memory_curator_engine.studio.private import main
sys.exit(main())
"""
        result = run_child(
            [
                python,
                "-I",
                "-B",
                "-c",
                runner,
                HERE.parent,
                base,
                action,
                args.folder,
                args.only or "all",
                *([str(args.reel)] if args.reel else []),
                *([intent] if intent else []),
            ],
            env={**ENV, "HOME": str(home)},
            cwd=base,
            check=False,
            capture=True,
        )
        if result.stdout:
            if result.returncode == 0 and action in (
                "plan",
                "review",
                "draft",
                "create",
                "finish",
                "deliver",
            ):
                from memory_curator_engine.studio.usage_history import register

                try:
                    register(root, result.stdout, single=action == "create")
                except (ValueError, OSError, KeyError, TypeError):
                    print(
                        "Usage link unavailable. Delivery status is unchanged.",
                        file=sys.stderr,
                    )
            sys.stdout.write(result.stdout.decode("utf8"))
        return result.returncode
    finally:
        os.close(lock)


def entrypoint():
    try:
        sys.exit(main())
    except BlockingIOError:
        sys.exit("Private studio is busy. Retry after the active run.")
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Private setup stopped ({error}). Existing data was preserved.")


if __name__ == "__main__":
    entrypoint()
