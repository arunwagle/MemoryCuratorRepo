"""C02 build-host feasibility harness. No runtime installer or production keys."""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

LOCAL = Path(__file__).resolve().parents[1] / "deploy/local"
TARGETS = json.loads((LOCAL / "targets.json").read_text())


def digest(stream):
    # The Apple command line tools may ship Python 3.9.
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
    return h.hexdigest()


def load_lock(target):
    raw = (LOCAL / TARGETS[target]["lock"]).read_bytes()
    data = json.loads(raw)
    if data["target"] != target or data["format"] != 1:
        raise ValueError("Wrong target or format")
    roles = [item["role"] for item in data["artifacts"]]
    if (
        any(
            roles.count(role) != 1
            for role in ("postgres", "vector", "temporal", "python", "schemas")
        )
        or "wheel" not in roles
    ):
        raise ValueError("Incomplete dependency lock")
    paths = {"lock.json"}
    for item in data["artifacts"]:
        p = Path(item["path"])
        if (
            p.is_absolute()
            or ".." in p.parts
            or str(p) in paths
            or str(p) != item["path"]
        ):
            raise ValueError("Unsafe or duplicate path")
        paths.add(str(p))
    return raw, data["artifacts"]


def run(*args, **kwargs):
    subprocess.run(args, check=True, timeout=180, **kwargs)


def assemble(cache, archive, raw, items):
    with ZipFile(archive, "x") as out:
        out.writestr(ZipInfo("lock.json"), raw)
        for item in items:
            path = cache / item["path"]
            if (
                not path.resolve().is_relative_to(cache.resolve())
                or path.stat().st_size != item["bytes"]
            ):
                raise ValueError(f"Invalid input: {path.name}")
            with path.open("rb") as source:
                if digest(source) != item["sha256"]:
                    raise ValueError(f"Digest mismatch: {path.name}")
                source.seek(0)
                with out.open(ZipInfo(item["path"]), "w") as dest:
                    shutil.copyfileobj(source, dest)


def verify(archive, raw, items):
    # Trust the reviewed checkout lock, never a manifest supplied by the archive.
    with ZipFile(archive) as bundle:
        if (
            bundle.namelist() != ["lock.json", *[a["path"] for a in items]]
            or bundle.read("lock.json") != raw
        ):
            raise ValueError("Unexpected archive inventory")
        for item in items:
            with bundle.open(item["path"]) as source:
                if digest(source) != item["sha256"]:
                    raise ValueError("Artifact digest mismatch")


def check_header(header, target):
    """Read CPU identifiers without executing a cross-target binary."""
    if target == "linux-x86_64":
        valid = header[:6] == bytes.fromhex("7f454c460201") and header[
            18:20
        ] == bytes.fromhex("3e00")
    else:
        valid = header.startswith(bytes.fromhex("cffaedfe0c000001"))
        if header.startswith(bytes.fromhex("cafebabe")):
            count = int.from_bytes(header[4:8], "big")
            valid = any(
                header[i : i + 4] == bytes.fromhex("0100000c")
                for i in range(8, min(8 + count * 20, len(header)), 20)
            )
    if not valid:
        raise ValueError(f"Unexpected native architecture for {target}")


def inspect_native(cache, items, target):
    paths = {item["role"]: cache / item["path"] for item in items}
    for role, names in [
        ("python", ["python/bin/python3.12"]),
        ("temporal", ["temporal-server", "temporal-sql-tool"]),
    ]:
        with tarfile.open(paths[role]) as archive:
            for name in names:
                check_header(archive.extractfile(name).read(256), target)
    suffix = "so" if target == "linux-x86_64" else "dylib"
    with ZipFile(paths["vector"]) as wheel:
        check_header(
            wheel.read("pgserver/pginstall/lib/postgresql/vector." + suffix)[:256],
            target,
        )
    with ZipFile(paths["postgres"]) as jar:
        (txz,) = [n for n in jar.namelist() if n.endswith(".txz")]
        required = {
            "bin/initdb",
            "bin/postgres",
            "bin/pg_ctl",
            "lib/postgresql/btree_gin." + suffix,
        }
        with jar.open(txz) as src, tarfile.open(fileobj=src, mode="r|xz") as pg:
            for member in pg:
                if member.name in required:
                    check_header(pg.extractfile(member).read(256), target)
                    required.remove(member.name)
        if required:
            raise ValueError(f"Missing PostgreSQL components: {sorted(required)}")


def unpack(root, archive, items):
    with ZipFile(archive) as bundle:
        for item in items:
            bundle.extract(item["path"], root)
    by_role = {i["role"]: root / i["path"] for i in items}
    with tarfile.open(by_role["python"]) as py:
        py.extractall(root, filter="data")
    with ZipFile(by_role["postgres"]) as jar:
        (txz,) = [n for n in jar.namelist() if n.endswith(".txz")]
        with jar.open(txz) as src, tarfile.open(fileobj=src, mode="r|xz") as pg:
            pg.extractall(root / "pg", filter="data")
    # Only the PG16 vector module and extension SQL come from pgserver.
    with ZipFile(by_role["vector"]) as wheel:
        for path in wheel.namelist():
            relative = path.removeprefix("pgserver/pginstall/")
            if relative.startswith(
                ("lib/postgresql/vector.", "share/postgresql/extension/vector")
            ):
                if ".." in Path(relative).parts:
                    raise ValueError("Invalid extension path")
                destination = root / "pg" / relative
                with wheel.open(path) as src, destination.open("xb") as out:
                    shutil.copyfileobj(src, out)
    with tarfile.open(by_role["temporal"]) as server:
        for name in [
            "temporal-server",
            "temporal-sql-tool",
            "config/development-postgres12.yaml",
        ]:
            server.extract(name, root, filter="data")
    with tarfile.open(by_role["schemas"]) as source:
        prefix = (
            "temporal-"
            + next(i["version"] for i in items if i["role"] == "schemas")
            + "/schema/postgresql/v12/"
        )
        source.extractall(
            root,
            members=(m for m in source if m.name.startswith(prefix)),
            filter="data",
        )
        (root / prefix).rename(root / "schemas")
    wheels = [root / i["path"] for i in items if i["role"] == "wheel"]
    python = root / "python/bin/python3.12"
    pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    run(
        *pip,
        "install",
        "--quiet",
        "--no-index",
        "--no-cache-dir",
        "--no-deps",
        "--no-compile",
        *wheels,
        cwd=root,
    )
    run(*pip, "check", cwd=root)
    return python


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    host = TARGETS[args.target]
    if args.probe and (platform.system(), platform.machine()) != (
        host["system"],
        host["machine"],
    ):
        parser.error("Refusing cross-target execution")
    if sys.version_info < (3, 12):
        parser.error("Build with Python 3.12 or later")
    raw, items = load_lock(args.target)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    archive = out / "probe.zip"
    public = out / "test-public.pem"
    signature = out / "probe.sig"
    with tempfile.TemporaryDirectory() as tmp:
        key = Path(tmp) / "test.pem"
        assemble(args.cache, archive, raw, items)
        inspect_native(args.cache, items, args.target)
        run(
            "openssl",
            "genpkey",
            "-algorithm",
            "EC",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-out",
            key,
        )
        run("openssl", "pkey", "-in", key, "-pubout", "-out", public)
        run("openssl", "dgst", "-sha256", "-sign", key, "-out", signature, archive)
    run(
        "openssl",
        "dgst",
        "-sha256",
        "-verify",
        public,
        "-signature",
        signature,
        archive,
    )
    verify(archive, raw, items)
    with archive.open("rb") as fp:
        result = {
            "target": args.target,
            "sha256": digest(fp),
            "bytes": archive.stat().st_size,
            "test_signature": "verified",
            "native_headers": "verified",
            "lock_sha256": hashlib.sha256(raw).hexdigest(),
            "execution": "UNVERIFIED",
        }
    if args.probe:
        with tempfile.TemporaryDirectory(prefix="mc-probe-") as tmp:
            root = Path(tmp).resolve()
            python = unpack(root, archive, items)
            run(
                python,
                "-I",
                Path(__file__).resolve().with_name("probe_local_bundle.py"),
                cwd=root,
                env={
                    "PATH": "/usr/bin:/bin",
                    "HOME": str(root),
                    "LANG": "C",
                    "TMPDIR": str(root),
                },
            )
            result.update(execution="PROBE_PASS", host=platform.platform())
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
