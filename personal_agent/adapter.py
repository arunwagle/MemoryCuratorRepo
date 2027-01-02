"""Trusted Personal Agent Runtime integration for the private studio."""

import hashlib
import json
import os
import random
import re
import runpy
import signal
import subprocess
import tempfile
from pathlib import Path

REPO = "https://github.com/arunwagle/MemoryCuratorRepo.git"
ALBUMS = {"short": "Highlights.pdf", "complete": "Complete.pdf"}
TITLES = {
    "albums": "Album bundle",
    "short": "Highlights",
    "complete": "Complete album",
    "slideshows": "Slideshow",
    "capsule": "Time capsule",
    "documentary": "Documentary",
    "timeline": "Timeline",
    "reels": "Reels",
    "all": "All products",
    "usage": "Cost history",
}
# The rebuilt pgvector 0.6.2 module is scoped to a separate studio.
PORTABLE_VECTOR = "e154c7254ade82281dc672bf438c311dbd0b22ff20e0c7e67a8f600c3f441570"


def studio_home(root):
    home = root / "portable-home"
    if not os.path.lexists(home):
        return Path.home()
    if (
        home.resolve() != home
        or home.stat().st_uid != os.getuid()
        or home.stat().st_mode & 0o077
    ):
        raise RuntimeError("Unsafe portable studio home.")
    base = home / ".local/share/memory-curator/installation"
    modules = list(base.glob("runtimes/*/postgres/lib/postgresql/vector.so"))
    if (
        len(modules) != 1
        or modules[0].resolve() != modules[0]
        or not modules[0].is_file()
        or hashlib.sha256(modules[0].read_bytes()).hexdigest() != PORTABLE_VECTOR
    ):
        raise RuntimeError("Missing or unexpected portable pgvector build.")
    return home


def check_cpu(cpuinfo, allowed):
    # The pinned Linux pgvector binary uses AVX2 during CREATE EXTENSION.
    supported = set()
    for block in cpuinfo.split("\n\n"):
        fields = {}
        for line in block.splitlines():
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
        if "avx2" in fields.get("flags", "").split():
            supported.add(fields.get("processor"))
    if not all(str(cpu) in supported for cpu in allowed):
        raise RuntimeError(
            "The pinned MemoryCurator PostgreSQL extension requires AVX2 on all available CPUs."
        )


def create_sample(collections: Path):
    target = collections / "Sample trip"
    if target.exists() or target.is_symlink():
        return
    from PIL import Image, ImageDraw

    with tempfile.TemporaryDirectory(dir=collections) as tmp:
        # Publish the folder only after every example has been written.
        album = Path(tmp) / "sample"
        album.mkdir(mode=0o700)
        rng = random.Random(418)
        for n in range(8):
            im = Image.new("RGB", (1200, 800), (128 + n * 14, 189, 220 - n * 12))
            pen = ImageDraw.Draw(im)
            x = 170 + n * 119
            pen.ellipse((x - 84, 85, x + 84, 253), fill="#ffecad")
            for layer in range(3):
                y = 300 + 130 * layer
                pts = [(i, rng.randint(y - 150, y + 40)) for i in range(0, 1201, 80)]
                pen.polygon(
                    pts + [(1200, 800), (0, 800)],
                    fill=(85 - 30 * layer, 148 - 22 * layer, 157 - 24 * layer),
                )
            pen.rectangle((0, 558, 1200, 800), fill=(40, 125 + n * 6, 155))
            for _ in range(750):
                x, y = rng.randrange(1200), rng.randrange(560, 800)
                pen.line((x, y, x + rng.randrange(4, 40), y), fill=(120, 185, 193))
            # Distinct texture for local sharpness and duplicate checks.
            noise = Image.effect_noise(im.size, 70).convert("RGB")
            Image.blend(im, noise, 0.33).save(
                album / f"2026010{n // 4 + 1}_12{n:02}00.jpg", quality=96
            )
        album.rename(target)


class App:
    def __init__(self, root, meta):
        self.root, self.meta = root, meta
        self.engine = root / ("studio-" + meta["revision"])
        self.media = root / "collections"

    def install(self):
        allowed = os.sched_getaffinity(0)
        if len(allowed) < 4:
            raise RuntimeError("MemoryCurator requires four available CPUs.")
        if studio_home(self.root) == Path.home():
            check_cpu(Path("/proc/cpuinfo").read_text(), allowed)
        rev = self.meta["revision"]
        if not re.fullmatch("[0-9a-f]{40}", rev):
            raise ValueError("Invalid studio revision")
        if not os.path.lexists(self.engine):
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                repo = Path(tmp) / "repo"
                subprocess.run(["git", "init", "-q", repo], check=True)
                subprocess.run(
                    ["git", "fetch", "--depth=1", REPO, rev], cwd=repo, check=True
                )
                subprocess.run(
                    ["git", "checkout", "-q", "--detach", rev], cwd=repo, check=True
                )
                repo.rename(self.engine)
        if (
            self.engine.resolve() != self.engine
            or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.engine)
            .decode()
            .strip()
            != rev
            or subprocess.check_output(
                ["git", "status", "--porcelain", "--ignored"], cwd=self.engine
            )
        ):
            raise RuntimeError("Unexpected or modified studio checkout.")
        for action in ("setup", "doctor"):
            if self.invoke([action], None).get("state") != "verified":
                raise RuntimeError("Studio verification failed.")

    def start(self):
        if self.media.resolve() != self.media:
            raise RuntimeError("Unsafe collections folder")
        self.media.mkdir(mode=0o700, exist_ok=True)
        create_sample(self.media)
        self.resolve = runpy.run_path(
            str(self.engine / "memory_curator_engine/intent.py")
        )["resolve"]

    def state(self):
        return {
            "collections": sorted(
                p.name
                for p in self.media.iterdir()
                if p.is_dir()
                and p.resolve() == p
                and not p.name.startswith(".")
                and p.name.isprintable()
            )
        }

    def legacy(self, row):
        name = ALBUMS[row["kind"]]
        files = [{"name": name, "mime": "application/pdf", "path": row["id"] + ".pdf"}]
        return {
            "collection": row["collection"],
            "title": TITLES[row["kind"]],
            "product": "albums",
            "edition": row["kind"],
            "request": "a complete photo album"
            if row["kind"] == "complete"
            else "a photo album",
        }, (files if row["status"] == "completed" else [])

    def prepare(self, data):
        text = data.get("request")
        if (
            not isinstance(text, str)
            or not 0 < len(text.strip()) <= 512
            or not text.isprintable()
        ):
            raise ValueError("Enter a request of up to 512 characters.")
        text = " ".join(text.split())
        preview = bool(
            re.search(
                r"\b(quote|estimate|forecast|how much (?:will|would|to)|price of)\b",
                text,
                re.IGNORECASE,
            )
        )
        if not preview and re.search(
            r"\b(costs?|usage|spent|spend|tokens?|billing|price|how much)\b",
            text,
            re.IGNORECASE,
        ):
            if re.search(
                r"\b(album|slideshow|documentary|timeline|reel|capsule)s?\b",
                text,
                re.IGNORECASE,
            ):
                raise ValueError(
                    "Specify a run or period for history, or ask for an estimate."
                )
            return {"product": "usage", "title": TITLES["usage"], "request": text}
        normalized = re.sub(
            r"^(?:estimate|quote|forecast)(?: the cost of| for)? +",
            "",
            text,
            flags=re.IGNORECASE,
        )
        rerender = bool(re.match(r"^re-?render ", normalized, re.IGNORECASE))
        if rerender:
            normalized = re.sub(
                r"^re-?render ", "create ", normalized, flags=re.IGNORECASE
            )
        if re.search(
            r"\b(?:plan|review|deliver|delete|modify|edit|revise|trim|remove|replace|discard|forget|cancel|reject)\b",
            normalized,
            re.IGNORECASE,
        ):
            raise ValueError("Use the host studio for editorial changes or review.")
        collection = data.get("collection")
        if collection not in self.state()["collections"]:
            raise ValueError("Choose an available collection.")
        if re.search(
            r"[;&|<>\x60]|\b(delete|upload|email|publish|send|transcribe|ignore|approve|pay)\b",
            text,
            re.IGNORECASE,
        ):
            raise ValueError("Use a local production request.")
        limit = data.get("budget")
        if limit is not None and (type(limit) is not int or not 0 <= limit <= 1000):
            raise ValueError("Choose a budget between $0 and $10.")
        if re.search(r"\$|\b(dollars?|budget|cents?)\b", text, re.IGNORECASE):
            raise ValueError(
                "Set the limit in the budget field and remove the amount from your request."
            )
        if re.fullmatch(
            r"(?:create |make )?(?:all products|everything|the full collection)[.!]?",
            normalized,
            re.IGNORECASE,
        ):
            route = {"product": "all"}
        elif re.fullmatch(
            r"(?:create |make )?(?:the |an )?album bundle[.!]?",
            normalized,
            re.IGNORECASE,
        ):
            route = {"product": "albums"}
        else:
            try:
                route = self.resolve(normalized)
            except ValueError as exc:
                raise ValueError(
                    str(exc).replace("_", " ").capitalize() + "."
                ) from None
        kind = route.get("edition", route["product"])
        return dict(
            route,
            request=text,
            scope=normalized,
            collection=collection,
            title=("Estimate · " if preview else "") + TITLES[kind],
            budget=limit,
            preview=preview,
            rerender=rerender,
        )

    def args(self, payload):
        source = self.media / payload["collection"]
        if (
            source.parent != self.media
            or source.resolve() != source
            or not source.is_dir()
            or any(p.is_symlink() for p in source.rglob("*"))
        ):
            raise ValueError(
                "Check the collection for missing folders or symbolic links."
            )
        args = ["create", str(source)]
        if payload["product"] == "albums" and "edition" not in payload:
            args.extend(["--only", "albums"])
        elif payload["product"] != "all":
            args.append("--request=" + payload.get("scope", payload["request"]))
        if payload.get("rerender"):
            args.append("--rerender")
        if payload.get("budget") is not None:
            args.append("--budget-cents=" + str(payload["budget"]))
        return args

    def invoke(self, args, log):
        child = subprocess.Popen(
            ["/usr/bin/python3", "-IB", "scripts/private_studio.py", *args],
            cwd=self.engine,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=log,
            start_new_session=True,
            env={"HOME": str(studio_home(self.root)), "PATH": "/usr/bin:/bin"},
        )
        try:
            stdout, _ = child.communicate(timeout=3600)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            raise TimeoutError()
        if child.returncode not in (0, 3):
            raise RuntimeError("Studio failed")
        report = json.loads(stdout)
        if child.returncode and report.get("decision") == "approve_increase_or_abort":
            raise ValueError("The estimate increased. Submit again to review it.")
        if report.get("state") == "held":
            raise ValueError(self.reason(report))
        return report

    @staticmethod
    def reason(item):
        reason = item.get("reason")
        if not isinstance(reason, str) or not re.fullmatch("[a-z_]{1,80}", reason):
            reason = "review_required"
        return "MemoryCurator needs review — " + reason.replace("_", " ") + "."

    def quote(self, payload, log):
        if payload["product"] == "usage":
            return None
        report = self.invoke(self.args(payload) + ["--quote-only"], log)
        if (
            report.get("decision")
            not in ("within_estimate", "approve_increase_or_abort")
            or report.get("paid_execution_enabled") is not False
            or not re.fullmatch("[a-f0-9]{64}", report.get("quote_id", ""))
        ):
            raise ValueError("Could not verify the whole-run estimate.")
        upper = report["planning_upper"]["minimum_total_cents"]
        cap = report["budget_cents"]
        approval = report["decision"] == "approve_increase_or_abort"
        if (
            cap > (1000 if payload.get("budget") is None else payload["budget"])
            or approval != (upper > cap)
            or report["approval_cents"] != max(upper, cap)
        ):
            raise ValueError("Inconsistent budget estimate.")
        return {
            "id": report["quote_id"],
            "requires_approval": approval and not payload.get("preview"),
            "total": report["expected"]["minimum_total_cents"],
            "upper": upper,
            "cap": cap,
            "models": report["models"],
            "basis": report["model_basis"],
            "stages": report["stage_estimates_usd"],
            "calibration": report["calibration"],
        }

    def run(self, payload, approval, log):
        product = payload["product"]
        if product == "usage":
            report = self.invoke(["usage", "--question=" + payload["request"]], log)
            return {
                "status": "completed",
                "message": "Usage history",
                "details": report,
            }
        if payload.get("preview"):
            return {
                "status": "completed",
                "message": "Estimate only. Production has not started.",
            }
        args = self.args(payload)
        if approval:
            args.extend(["--approve-quote", approval])
        report = self.invoke(args, log)
        products = list(report) if product == "all" else [product]
        files, holds = [], []
        for key in products:
            if key not in TITLES or not isinstance(report.get(key), dict):
                raise ValueError("No matching product receipt.")
            item = report[key]
            if item.get("state") != "delivered":
                holds.append(
                    TITLES[key]
                    + " — "
                    + (
                        "plan ready for editorial review."
                        if item.get("state") == "planned"
                        else self.reason(item)
                    )
                )
                continue
            entries = item.get("files", {})
            if not entries or (
                "edition" in payload and set(entries) != {ALBUMS[payload["edition"]]}
            ):
                raise ValueError("Missing or mismatched edition.")
            for name, path in entries.items():
                path = Path(path)
                if (
                    path.name != name
                    or path.parent.parent
                    != self.media / payload["collection"] / "MemoryCurator Output"
                    or not re.fullmatch(r"Edition [0-9]{2,4}", path.parent.name)
                    or path.resolve() != path
                    or not path.is_file()
                    or path.stat().st_nlink != 1
                ):
                    raise ValueError("No matching verified edition.")
                files.append(path)
        if holds:
            return {"status": "held", "message": " ".join(holds)}
        if not files:
            raise ValueError("No verified output.")
        runs = sorted(
            {
                item["operation"]
                for item in report.values()
                if re.fullmatch("[0-9a-f]{32}", item.get("operation", ""))
            }
        )
        return {
            "status": "completed",
            "message": "Private edition ready.",
            "files": files,
            "details": {"runs": runs},
        }

    @staticmethod
    def validate(name, path):
        suffix = Path(name).suffix.lower()
        with path.open("rb") as stream:
            header = stream.read(12)
            stream.seek(max(0, path.stat().st_size - 1024))
            if not header:
                raise ValueError("Empty output.")
            if suffix == ".pdf" and (
                not header.startswith(b"%PDF-")
                or not stream.read().rstrip().endswith(b"%%EOF")
            ):
                raise ValueError("Invalid PDF. Review the host output.")
            if suffix == ".mp4" and header[4:8] != b"ftyp":
                raise ValueError("Invalid video output.")
        return {
            ".pdf": "application/pdf",
            ".mp4": "video/mp4",
            ".jpg": "image/jpeg",
            ".png": "image/png",
        }.get(suffix, "application/octet-stream")
