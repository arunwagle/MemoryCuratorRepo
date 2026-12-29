"""Explicit GoPro speech evidence collection, outside media and Temporal workers."""

import getpass
import hashlib
import http.client
import io
import json
import os
import re
import subprocess
import sys
import time
import uuid
import wave
from pathlib import Path

from ..operations.costs import Offer, PriceCard, Units, Work, estimate
from .run_budget import CENT
from .run_budget import budget as run_budget

MODEL = "gpt-transcribe"
RATE = 75000  # nano-USD per second
CARD = PriceCard(
    "openai",
    "speech-20261228",
    1798416000,
    1801094400,
    (Offer("speech", MODEL, 100, (("seconds", RATE),)),),
)
BPS = 32000
CHUNK = 600 * BPS


def clips(folder):
    return sorted(
        p
        for p in folder.iterdir()
        if re.fullmatch(r"G[XH][0-9]{6}\.mp4", p.name, re.IGNORECASE)
        and p.is_file()
        and not p.is_symlink()
    )


def chunks(path):
    import av

    pcm = bytearray()
    with av.open(str(path), format="mov", options={"enable_drefs": "0"}) as src:
        if not src.streams.audio:
            return
        if len(src.streams.audio) != 1:
            raise ValueError("expected_single_audio")
        resample = av.AudioResampler(format="s16", layout="mono", rate=16000)

        def frames():
            yield from src.decode(audio=0)
            yield None

        for frame in frames():
            for part in resample.resample(frame):
                pcm.extend(part.to_ndarray().tobytes())
                if len(pcm) >= CHUNK:
                    yield bytes(pcm[:CHUNK])
                    del pcm[:CHUNK]
    if pcm:
        yield bytes(pcm)


def manifest(paths):
    rows = []
    for path in paths:
        for i, pcm in enumerate(chunks(path)):
            rows.append((path.name, i, hashlib.sha256(pcm).hexdigest(), len(pcm)))

    return rows


def bound(size):
    return max(10, (size + BPS - 1) // BPS + 1)


def quote(rows):
    if not rows:
        raise ValueError("empty_scope")
    scope = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
    seconds = sum(r[-1] for r in rows) // BPS
    maximum = sum(bound(r[-1]) for r in rows)
    return estimate(
        scope=scope,
        work=(
            Work(
                "transcribe",
                "speech",
                100,
                (Units("seconds", seconds, seconds + 1, maximum),),
            ),
        ),
        card=CARD,
        provider="openai",
        permitted=frozenset([MODEL]),
        expected_stages=frozenset(["transcribe"]),
        now=int(time.time()),
    )


def breakdown(rows):
    """Explain the full-scope quote without disclosing filenames or rounding each clip to cents."""
    clips = {}
    for name, _, _, size in rows:
        item = clips.setdefault(
            name, {"requests": 0, "pcm_bytes": 0, "bounded_seconds": 0}
        )
        item["requests"] += 1
        item["pcm_bytes"] += size
        item["bounded_seconds"] += bound(size)
    return [
        {
            "clip": number,
            "requests": item["requests"],
            "audio_seconds": item["pcm_bytes"] / BPS,
            "bounded_seconds": item["bounded_seconds"],
            "bounded_nano_usd": item["bounded_seconds"] * RATE,
        }
        for number, item in enumerate(clips.values(), 1)
    ]


def keychain():
    print(
        "Waiting for credential store access to MemoryCurator.OpenAI",
        file=sys.stderr,
        flush=True,
    )
    result = subprocess.run(
        [
            "/usr/bin/secret-tool",
            "lookup",
            "service",
            "MemoryCurator.OpenAI",
            "account",
            getpass.getuser(),
        ]
        if sys.platform == "linux"
        else [
            "/usr/bin/security",
            "find-generic-password",
            "-a",
            getpass.getuser(),
            "-s",
            "MemoryCurator.OpenAI",
            "-w",
        ],
        check=False,
        capture_output=True,
        timeout=240,
    )
    key = result.stdout.decode().strip()
    if result.returncode or not re.fullmatch(r"sk-[A-Za-z0-9_-]+", key):
        raise ValueError("keychain_unavailable")
    return key


def send(pcm, key):
    data = io.BytesIO()
    with wave.open(data, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        out.writeframes(pcm)
    token = uuid.uuid4().hex
    body = (
        (
            f'--{token}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{MODEL}\r\n'
            f'--{token}\r\nContent-Disposition: form-data; name="file"; filename="audio.wav"\r\nContent-Type: audio/wav\r\n\r\n'
        ).encode()
        + data.getvalue()
        + f"\r\n--{token}--\r\n".encode()
    )
    conn = http.client.HTTPSConnection("api.openai.com", timeout=180)
    try:
        conn.request(
            "POST",
            "/v1/audio/transcriptions",
            body,
            {
                "Authorization": "Bearer " + key,
                "Content-Type": "multipart/form-data; boundary=" + token,
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("provider_status_" + str(response.status))
        doc = json.loads(response.read(1000001))
        if not isinstance(doc.get("text"), str):
            raise TypeError("invalid_response")
        return json.dumps(
            {"model": MODEL, "text": doc["text"], "languages": doc.get("languages", [])}
        )
    finally:
        conn.close()


def save(path, data):
    with path.open("xb") as f:
        f.write(json.dumps(data).encode())
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def execute(folder, root, rows, approval, cents, *, run_id=None, run_cap=None):
    preview = quote(rows)
    from .policy import VERSION, Limits

    if type(cents) is not int:
        raise ValueError("approval_or_budget")
    ceiling = cents * CENT
    if (
        not 0 < cents <= 100
        or preview.maximum > ceiling
        or approval != preview.scope_sha256
    ):
        raise ValueError("approval_or_budget")
    budget = Limits(nano_usd=ceiling).restrict(
        nano_usd=preview.maximum, workers=1, revisions=0
    )
    grant = {
        "policy": VERSION,
        "capability": "transcribe",
        "provider": preview.provider,
        "model": MODEL,
        "pricing": preview.pricing_version,
        "expires": preview.expires,
        "ceiling_nano_usd": ceiling,
        "operation_maximum": budget.nano_usd,
    }
    if run_id is None:
        # Existing one-scope callers still reserve the full approved operation.
        run_id = approval[:32]
        if run_cap is None:
            run_cap = cents
    run_budget(root, preview, run_id, run_cap, reserve=True)
    cache = root / approval
    cache.mkdir(mode=0o700, exist_ok=True)
    if cache.resolve() != cache or cache.stat().st_mode & 0o077:
        raise ValueError("unsafe_cache")
    authorization = cache / "authorization.json"
    record = {"scope": approval, "grant": grant}
    if authorization.resolve() != authorization:
        raise ValueError("unsafe_cache")
    if authorization.exists():
        if json.loads(authorization.read_bytes()) != record:
            raise ValueError("approval_changed")
    else:
        save(authorization, record)
    key = None
    consumed = 0
    expected = iter(rows)
    for path in clips(folder):
        for i, pcm in enumerate(chunks(path)):
            sha = hashlib.sha256(pcm).hexdigest()
            row = (path.name, i, sha, len(pcm))
            if next(expected, None) != row:
                raise ValueError("changed_audio")
            consumed += bound(len(pcm)) * RATE
            if (
                consumed > budget.nano_usd
                or not CARD.valid_from <= time.time() < preview.expires
            ):
                raise ValueError("expired_or_overbudget")
            receipt = cache / (sha + ".reserved")
            evidence = cache / (sha + ".json")
            if (
                receipt.resolve() != receipt
                or evidence.resolve() != evidence
                or (evidence.exists() and not receipt.exists())
            ):
                raise ValueError("reconcile_before_retry")
            if receipt.exists():
                saved = json.loads(receipt.read_bytes())
                if (
                    not evidence.exists()
                    or saved.get("scope") != approval
                    or saved.get("grant") != grant
                    or saved.get("maximum_nano_usd") != bound(len(pcm)) * RATE
                    or type(saved.get("reserved_through_nano_usd")) is not int
                    or not saved["maximum_nano_usd"]
                    <= saved["reserved_through_nano_usd"]
                    <= consumed
                    or json.loads(evidence.read_bytes())["pcm_sha256"] != sha
                ):
                    raise ValueError("reconcile_before_retry")
                continue
            key = key or keychain()
            if not CARD.valid_from <= time.time() < preview.expires:
                raise ValueError("expired_or_overbudget")
            save(
                receipt,
                {
                    "scope": approval,
                    "grant": grant,
                    "reserved_through_nano_usd": consumed,
                    "maximum_nano_usd": bound(len(pcm)) * RATE,
                    "time": int(time.time()),
                },
            )
            result = send(pcm, key)
            save(evidence, {"pcm_sha256": sha, "result": json.loads(result)})
    if next(expected, None) is not None:
        raise ValueError("missing_audio")
    if not (cache / "index.json").exists():
        save(
            cache / "index.json",
            {"schema": 1, "scope": approval, "chunk_seconds": 600, "sources": rows},
        )


def main():
    root, source, approval, limit, run_id, proposed = sys.argv[1:]
    folder = Path(source)
    try:
        paths = clips(folder)
        rows = manifest(paths)
        preview = quote(rows)
        run_cap = int(proposed) if proposed else None
        summary = run_budget(Path(root), preview, run_id, run_cap)
        # Preserve a one-scope CLI approval. Existing runs never raise their cap implicitly.
        if approval and run_cap is None and not summary["approved_cents"]:
            run_cap = int(limit)
            summary = run_budget(Path(root), preview, run_id, run_cap)
        print(
            json.dumps(
                dict(
                    preview.review(
                        (
                            int(limit)
                            if approval
                            else min(100, summary["proposed_cents"])
                        )
                        * CENT
                    ),
                    run_budget=summary,
                    clips=len(paths),
                    with_audio=len({r[0] for r in rows}),
                    requests=len(rows),
                    nano_usd_per_second=RATE,
                    audio_seconds=sum(row[-1] for row in rows) / BPS,
                    clip_breakdown=breakdown(rows),
                )
            ),
            flush=True,
        )
        if approval:
            execute(
                folder,
                Path(root),
                rows,
                approval,
                int(limit),
                run_id=run_id,
                run_cap=run_cap,
            )
            print('{"state":"speech_evidence_only"}')
        return 0
    except subprocess.TimeoutExpired:
        print('{"state":"held","reason":"keychain_timeout"}')
        return 3
    except Exception as exc:  # noqa: BLE001 - never log provider payloads
        reason = (
            str(exc)
            if type(exc) is ValueError and re.fullmatch("[a-z_0-9]{1,50}", str(exc))
            else "transcription_stopped"
        )
        print(json.dumps({"state": "held", "reason": reason}))
        return 3
