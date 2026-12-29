"""Private speech review. Provider and local hypotheses never authorize a quote."""

import hashlib
import itertools
import json
import math
import re
from pathlib import Path

from ..common.media import inputs
from ..discovery.index import fingerprint
from ..operations.postgres_identity import Hold
from .contracts import load, write
from .storage import digest
from .transcription import BPS, CHUNK, chunks

FILE = "source-speech.json"


def suspect(text):
    """Flag obvious artifacts without claiming that other text is correct."""
    words = re.findall(r"\w+", text.casefold())
    return not any(c.isalpha() for c in text) or (
        len(words) >= 6 and len(set(words)) * 2 < len(words)
    )


def collect(source, cache):
    """Rebind cached responses to exact decoded samples, even after a rename."""
    index = load(cache / "index.json")
    if (
        index["schema"] != 1
        or index["scope"] != cache.name
        or index["chunk_seconds"] != CHUNK // BPS
    ):
        raise Hold("invalid_speech_index")
    expected = {(sha, size) for _, _, sha, size in index["sources"]}
    rows = {}
    for path in inputs(source):
        if path.suffix.lower() not in (".mov", ".m4v", ".mp4"):
            continue
        before = fingerprint(path)
        for i, pcm in enumerate(chunks(path)):
            sha = hashlib.sha256(pcm).hexdigest()
            if (sha, len(pcm)) not in expected:
                continue
            response = load(cache / (sha + ".json"))
            alternate = cache / "offline-review" / (sha + ".json")
            local = (
                load(alternate)
                if alternate.exists()
                else {"pcm_sha256": sha, "turns": []}
            )
            if response["pcm_sha256"] != sha or local["pcm_sha256"] != sha:
                raise Hold("speech_cache_mismatch")
            hypotheses = []
            for turn in local["turns"]:
                a, b = turn["start"], turn["end"]
                if not 0 <= a < b <= len(pcm) / BPS + 0.05:
                    raise Hold("invalid_speech_time")
                hypotheses.append({**turn, "suspect": suspect(turn["text"])})
            row = {
                "file": str(path.relative_to(source)),
                "source": before,
                "pcm": sha,
                "offset": i * CHUNK // BPS,
                "duration": len(pcm) / BPS,
                "provider": response["result"],
                "local_model": local.get("model"),
                **(
                    {"speaker_model": local["speaker_model"]}
                    if "speaker_model" in local
                    else {}
                ),
                "suggestions": hypotheses,
            }
            if "listening_windows" in local:
                row["listening_windows"] = local["listening_windows"]
            rows[digest(row)] = row
        if fingerprint(path) != before:
            raise Hold("source_changed")
    if not rows:
        raise Hold("no_matching_speech")
    return {"schema": 1, "scope": cache.name, "rows": rows}


def compile_review(evidence, decisions):
    if (
        evidence.get("schema") != 1
        or decisions.get("schema") != 1
        or decisions.get("evidence") != digest(evidence)
        or not decisions.get("reviewer", "").strip()
    ):
        raise Hold("stale_speech_review")
    assets = {}
    for key, entries in decisions["excerpts"].items():
        row = evidence["rows"].get(key)
        if not row or key != digest(row):
            raise Hold("unknown_speech_evidence")
        for span in entries:
            if not isinstance(span, list) or len(span) not in (4, 5):
                raise Hold("invalid_speech_excerpt")
            a, b, text, language = span[:4]
            speaker = span[4] if len(span) == 5 else "unknown"
            if (
                not isinstance(speaker, str)
                or not re.fullmatch(r"unknown|speaker-[1-9][0-9]?", speaker)
                or not isinstance(text, str)
                or not isinstance(language, str)
                or any(type(x) not in (int, float) for x in (a, b))
            ):
                raise Hold("invalid_speech_excerpt")
            if (
                not 0 <= a < b <= row["duration"]
                or not text.strip()
                or len(text) > 1000
                or suspect(text)
                or not re.fullmatch("[a-z]{2,3}", language)
            ):
                raise Hold("invalid_speech_excerpt")
            assets.setdefault(row["source"], []).append(
                {
                    "start": row["offset"] + a,
                    "end": row["offset"] + b,
                    "language": language,
                    "text": text,
                    **({"speaker": speaker} if speaker != "unknown" else {}),
                    "pcm": row["pcm"],
                    "evidence": key,
                }
            )
    for spans in assets.values():
        spans.sort(key=lambda x: x["start"])
        if any(a["end"] > b["start"] for a, b in itertools.pairwise(spans)):
            raise Hold("overlapping_speech_review")
    return {
        "schema": 1,
        "reviewer": decisions["reviewer"],
        "evidence": digest(evidence),
        "revision": digest(decisions),
        "assets": assets,
    }


def apply_review(data, review):
    if review.get("schema") != 1 or not review.get("reviewer"):
        raise Hold("invalid_speech_review")
    # Only use the intersection with this product's eligible sources.
    for src in data["sources"].values():
        spans = review["assets"].get(src["key"], [])
        segments = []
        for item in spans:
            a, b = item["start"], item["end"]
            if not 0 <= a < b <= src["duration"] + 0.05 or not math.isfinite(b):
                raise Hold("invalid_speech_time")
            segments.append([a, min(b, src["duration"]), item["text"]])
        src["segments"] = segments
        src["reviewed_speakers"] = [item.get("speaker", "unknown") for item in spans]
    for moment in data["moments"].values():
        moment["speech"] = " ".join(
            t
            for a, b, t in data["sources"][moment["file"]]["segments"]
            if a < moment["end"] and b > moment["start"]
        )
    return data


def prepare(source, cache, destination):
    evidence = collect(source, cache)
    write(destination / "speech-candidates.json", evidence)
    from .listening import VERSION, gaps, screen

    # Separate from immutable source references so existing corrections remain valid.
    findings = {}
    for key, row in evidence["rows"].items():
        suggestions = row["suggestions"]
        provider = row["provider"].get("text", "")
        findings[key] = {
            "local": screen(suggestions),
            "unmatched_windows": list(
                gaps(row.get("listening_windows", []), suggestions)
            ),
            "provider": screen([{"text": provider}]) if provider else [],
        }
    write(
        destination / "listening-flags.json",
        {"version": VERSION, "catalog": digest(evidence), "rows": findings},
    )
    return {"revision": digest(evidence), "chunks": len(evidence["rows"])}


def location(root, source):
    return root / ("speech-" + digest(str(source)))


def published(root, source):
    parent = location(root, source)
    decisions = parent / "speech-decisions.json"
    if not decisions.exists():
        return None
    return compile_review(load(parent / "speech-candidates.json"), load(decisions))


def main():
    import sys

    from ..operations.postgres_identity import private_dir

    root, source = map(Path, sys.argv[1:])
    dest = private_dir(location(root, source), create=True)
    try:
        if (dest / "speech-decisions.json").exists():
            result = published(root, source)
            print(
                json.dumps(
                    {
                        "workspace": str(dest),
                        "review": result["revision"],
                        "assets": len(result["assets"]),
                    }
                )
            )
            return 0
        names = {p.name for p in inputs(source)}
        options = [
            p.parent
            for p in root.glob("*/index.json")
            if re.fullmatch("[a-f0-9]{64}", p.parent.name)
            and {row[0] for row in load(p)["sources"]} <= names
        ]
        if len(options) != 1:
            raise Hold("ambiguous_or_missing_speech_scope")
        print(json.dumps({"workspace": str(dest), **prepare(source, options[0], dest)}))
        return 0
    except (Hold, ValueError, KeyError, TypeError, OSError):
        print('{"state":"held","reason":"check_speech_evidence"}')
        return 3
