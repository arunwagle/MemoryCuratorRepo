"""Compile a launcher from reviewed trust inputs, verifying the offline kit before signing."""

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from build_mac_kit import COMPAT, LOCAL, ROOT, sha
from mac_signing import DeveloperID, signing_options


def build(kit, anchor, out, build_id, release, signer=None):
    if signer is None and build_id != "0" * 40:
        raise ValueError("developer_id_required")
    if out.exists() or out.is_symlink():
        raise ValueError("destination_exists")
    if kit.is_symlink() or anchor.resolve().is_relative_to(kit.resolve()):
        raise ValueError("independent_anchor_required")
    with TemporaryDirectory(dir=out.parent) as directory:
        stage = Path(directory) / "candidate"
        stage.mkdir(mode=0o700)
        copied = stage / "offline-kit"
        copied.mkdir(mode=0o700)
        required = {
            "manifest.json",
            "runtime.zip",
            "timestamp.json",
            "snapshot.json",
            "targets.json",
        }
        for item in kit.iterdir():
            if (
                item.is_symlink()
                or not item.is_file()
                or (
                    item.name not in required
                    and not re.fullmatch(r"[1-9][0-9]*\.root\.json", item.name)
                )
            ):
                raise ValueError("unexpected_kit_entry")
            shutil.copyfile(item, copied / item.name)
            required.discard(item.name)
        if required:
            raise ValueError("incomplete_kit")
        compile_verified(copied, anchor, stage, build_id, release)
        if signer:
            signer.sign(stage / "memory-curator-local")
        stage.rename(out)


def compile_verified(kit, anchor, out, build_id, release):
    manifest = json.loads((kit / "manifest.json").read_bytes())
    lock = sha(LOCAL / "locks/macos-arm64.json")
    if (
        manifest["Requires"] != {**COMPAT, "LockSHA256": lock}
        or manifest["Release"] != release
        or manifest["Build"] != build_id
        or manifest["SBOMDigest"] != lock
        or not 0 < anchor.stat().st_size <= 2**20
    ):
        raise ValueError("unapproved_manifest")
    config = json.dumps(manifest["Requires"], separators=(",", ":"))
    with TemporaryDirectory(dir=out.parent) as d:
        work = Path(d).resolve()
        src = ROOT / "bootstrap/internal/acquisition/release.go"
        overlay = work / "release.go"
        # No URL, CLI flag, environment variable or kit file can change these at runtime.
        overlay.write_text(
            src.read_text().replace(
                "package acquisition", 'package acquisition\nimport "encoding/json"'
            )
            + "\nfunc init(){\npackaged.root=[]byte("
            + json.dumps(anchor.read_text())
            + ")\n"
            + "packaged.build="
            + json.dumps(build_id)
            + "\npackaged.release="
            + str(int(release))
            + "\n"
            + "if json.Unmarshal([]byte("
            + json.dumps(config)
            + '),&packaged.compat)!=nil{panic("invalid distribution")}\n}\n'
        )
        mapping = work / "overlay.json"
        mapping.write_text(json.dumps({"Replace": {str(src): str(overlay)}}))
        args = ["-overlay", str(mapping), "-mod=readonly"]
        env = dict(
            os.environ, GOPROXY="off", GOTOOLCHAIN="local", GOWORK="off", GOFLAGS=""
        )
        binary = work / "memory-curator-local"
        subprocess.run(
            ["go", "build", *args, "-trimpath", "-o", binary, "./cmd/memory-curator"],
            cwd=ROOT / "bootstrap",
            env=env,
            check=True,
            timeout=300,
        )
        subprocess.run(
            ["go", "run", *args, "./cmd/verify-kit", kit.resolve(), work],
            cwd=ROOT / "bootstrap",
            env=env,
            check=True,
            timeout=300,
        )
        shutil.copyfile(binary, out / binary.name)
        (out / binary.name).chmod(0o500)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument(
        "anchor",
        type=Path,
        help="Protected TUF root supplied separately by release engineering",
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("commit")
    parser.add_argument("release", type=int)
    signing_options(parser)
    args = parser.parse_args()
    if args.anchor.resolve().is_relative_to(args.kit.resolve()):
        parser.error("Anchor must be independent of the kit")
    if (
        subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)
        or subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        != args.commit
    ):
        parser.error("Checkout must match the reviewed candidate")
    build(
        args.kit,
        args.anchor,
        args.output,
        args.commit,
        args.release,
        DeveloperID(args.identity, args.team),
    )
