"""Independent evidence comparison. Recommendations cannot confer approval."""

from collections import Counter, defaultdict
from itertools import groupby
from statistics import median

from .storage import Hold, digest


def progression(data, signals):
    """Build a chronology independent of proposal order and rendered duration."""
    from ..selected_timeline.trip import capture_order

    moments = data["moments"]
    positions = capture_order(data) if data.get("sources") else {}
    by_day = defaultdict(list)
    for key in sorted(signals):
        if key not in moments:
            raise Hold("ungrounded_story")
        m = moments[key]
        if m.get("file") in positions:
            by_day[m["day"]].append(key)
    for pool in by_day.values():
        pool.sort(key=lambda k: (positions[moments[k]["file"]], moments[k]["start"], k))
    return by_day


def arc_review(pool, keys, moments, signals):
    """Find omitted parts of the capture sequence and cite unused competing shots."""
    used = set(keys)
    scenes = {signals[k].get("scene") for k in keys if k in signals}
    covered = []
    gaps = []
    if len(pool) < 6:
        return covered, gaps
    for i, phase in enumerate(("departure", "progression", "arrival")):
        group = pool[i * len(pool) // 3 : (i + 1) * len(pool) // 3]
        if any(k in used for k in group):
            covered.append(phase)
            continue
        candidates = [k for k in group if signals[k].get("scene") not in scenes]
        if not candidates:
            continue

        def priority(k, phase=phase):
            evidence = signals[k]
            human = bool(evidence.get("people") or moments[k].get("speech"))
            return (
                bool(evidence.get("vista")) if phase == "arrival" else human,
                moments[k].get("documentary_rank", 0),
                evidence.get("change") or 0,
            )

        best = max(candidates, key=priority)
        gaps.append(
            {"reason": "consider_" + phase, "day": moments[best]["day"], "beat": best}
        )
    return covered, gaps


def compare(data, options, signals, preferences=None):
    """Assess coverage, pacing, repetition and human context without trusting pitch prose."""
    moments = data["moments"]
    preferences = preferences or {}
    if not 1 <= len(options) <= 3:
        raise Hold("invalid_alternatives")
    # Compare against eligible evidence, including material outside the pitch.
    available = defaultdict(dict)
    for k, signal in sorted(signals.items()):
        if k not in moments:
            raise Hold("ungrounded_story")
        moment = moments[k]
        for role, present in (
            ("people", signal.get("people")),
            ("speech", moment.get("speech")),
            ("landscape", signal.get("vista")),
        ):
            if present:
                available[moment["day"]].setdefault(role, k)
    chronology = progression(data, signals)
    results = []
    for option in options:
        ids = option["beats"]
        if (
            not isinstance(ids, list)
            or not ids
            or not all(isinstance(k, str) and k in moments for k in ids)
        ):
            raise Hold("ungrounded_story")
        if len(ids) != len(set(ids)):
            raise Hold("duplicate_footage")
        groups = defaultdict(list)
        for key in ids:
            groups[moments[key]["day"]].append(key)
        findings = [
            {"reason": "missing_day", "day": day, "beat": pool[0]}
            for day, pool in chronology.items()
            if day not in groups
        ]
        evidence = []
        for day, keys in groups.items():

            def strongest(field, keys=keys):
                return next((k for k in keys if signals.get(k, {}).get(field)), None)

            # Account for the actual order, not the editor's description.
            hook = next(
                (
                    k
                    for k in keys[:3]
                    if moments[k].get("speech")
                    or signals.get(k, {}).get("people")
                    or signals.get(k, {}).get("vista")
                ),
                None,
            )
            payoff = next(
                (
                    k
                    for k in reversed(keys[-max(1, len(keys) // 3) :])
                    if signals.get(k, {}).get("vista")
                    or signals.get(k, {}).get("people")
                ),
                None,
            )
            if len(keys) >= 5 and not hook:
                findings.append({"reason": "weak_opening", "beat": keys[0]})
            if len(keys) >= 5 and not payoff:
                findings.append({"reason": "check_resolution", "beat": keys[-1]})
            speaker = next((k for k in keys if moments[k].get("speech")), None)
            vista = strongest("vista")
            person = strongest("people")
            evidence.append(
                {
                    "day": day,
                    "opening": keys[0],
                    "hook": hook,
                    "payoff": payoff,
                    "speech": speaker,
                    "people": person,
                    "landscape": vista,
                    "closing": keys[-1],
                }
            )
            phases, gaps = arc_review(chronology.get(day, []), keys, moments, signals)
            evidence[-1]["capture_thirds"] = phases
            findings.extend(gaps)
            for role, candidate in available[day].items():
                if not evidence[-1][role]:
                    findings.append(
                        {"reason": "consider_" + role, "beat": candidate, "day": day}
                    )
            if (
                len(keys) > 2
                and signals.get(keys[0], {}).get("scene") is not None
                and signals[keys[0]]["scene"] == signals.get(keys[-1], {}).get("scene")
            ):
                findings.append(
                    {"reason": "repeated_opening_and_close", "beat": keys[-1]}
                )
            if len(keys) > 3 and not (person or speaker):
                findings.append({"reason": "check_human_context", "beat": keys[0]})
            if len(keys) > 3 and not vista:
                findings.append({"reason": "check_establishing_view", "beat": keys[-1]})
        scenes = [signals.get(k, {}).get("scene", moments[k]["key"]) for k in ids]
        for _, group in groupby(zip(ids, scenes), key=lambda x: x[1]):
            run = list(group)
            if len(run) >= 3:
                findings.append({"reason": "sustained_scene", "beat": run[0][0]})
        counts = Counter(scenes)
        durations = [moments[k]["end"] - moments[k]["start"] for k in ids]
        if min(durations) <= 0:
            raise Hold("invalid_moment")
        results.append(
            {
                "identity": digest(ids),
                "days": len(groups),
                "beats": len(ids),
                "unique_scenes": len(counts),
                "capture_coverage": sum(len(e["capture_thirds"]) for e in evidence),
                "median_source_seconds": round(median(durations), 3),
                "evidence": evidence,
                "findings": findings,
                "preference_fit": sum(
                    preferences.get(field, 0)
                    for row in evidence
                    for field in ("landscape", "people", "dialogue")
                    if row.get("speech" if field == "dialogue" else field)
                ),
            }
        )
    best = max(
        range(len(results)),
        key=lambda i: (
            results[i]["days"],
            results[i]["capture_coverage"],
            results[i]["preference_fit"],
            -len(results[i]["findings"]),
            results[i]["unique_scenes"],
        ),
    )
    return {
        "version": "story-critic-3",
        "decision_order": [
            "days",
            "capture_coverage",
            "preference_fit",
            "fewest_findings",
            "unique_scenes",
        ],
        "alternatives": results,
        "recommended": best,
        "review_required": True,
    }


def check_quotes(folder, data, product, audience="private"):
    """Captions in directed edits must be grounded in the reviewed source window."""
    import unicodedata

    from .critics import sequences
    from .listening import screen

    def words(s):
        normalized = unicodedata.normalize("NFKC", s).casefold()
        return " ".join(
            "".join(
                c if unicodedata.category(c)[0] in "LMN" else " " for c in normalized
            ).split()
        )

    count = 0
    for shots, _ in sequences(folder, product, data):
        captions = []
        for shot in shots:
            name, start, _ = shot["layers"][0]
            for a, b, line in shot.get("subs", []):
                if shot.get("silent") or not 0 <= a < b <= shot["frames"] / 30 + 0.02:
                    raise Hold("ungrounded_caption")
                text = words(line)
                segments = data["sources"][name].get("segments", [])
                if not text or not any(
                    x - 0.025 <= start + a
                    and start + b <= y + 0.025
                    and " " + text + " " in " " + words(t) + " "
                    for x, y, t in segments
                ):
                    raise Hold("ungrounded_caption")
                captions.append(
                    {
                        "start": shot.get("at", 0) + a,
                        "end": shot.get("at", 0) + b,
                        "text": line,
                    }
                )
                count += 1
        for report in screen(sorted(captions, key=lambda item: item["start"])):
            flags = set(report["flags"])
            if flags & {"personal", "sensitive"} or (
                audience == "family" and "profanity" in flags
            ):
                raise Hold("sensitive_caption")
    return count
