"""Local triage only. Unverified hypotheses are never published or used as identity."""

import itertools
import re
import unicodedata

from ..operations.postgres_identity import Hold

VERSION = "local-listening-3"
PROFANITY = re.compile(
    r"(?<!\w)(?:fuck(?:ing)?|shit|bullshit|mierda|joder|carajo|puta|madarchod|bhenchod|बहनचोद|मादरचोद)(?!\w)"
)
SENSITIVE = re.compile(
    r"\b(?:password|passcode|pin code|credit card|social security|home address|contraseña|domicilio|tarjeta de crédito|pasword|mera pata)\b|पासवर्ड|पिन कोड|घर का पता|क्रेडिट कार्ड"
)
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|(?:\d[ .()\-+]*){7,}")
LEXICONS = {
    "en": {"day", "here", "we", "the", "my", "is", "this", "you", "please", "hello"},
    "hi": {"hai", "mera", "bahut", "haan", "kya", "chalo"},
    "es": {"hola", "está", "este", "vamos", "aquí", "qué", "gracias", "día"},
}


def normal(text):
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKC", text).casefold()
            if unicodedata.category(c) != "Cf"
        ).split()
    )


DIGITS = {
    word: str(i)
    for names in (
        "zero one two three four five six seven eight nine",
        "cero uno dos tres cuatro cinco seis siete ocho nueve",
        "शून्य एक दो तीन चार पाँच छह सात आठ नौ",
        "shunya ek do teen chaar paanch chhe saat aath nau",
    )
    for i, word in enumerate(names.split())
}


def number_runs(turns):
    """Map spoken or written contact numbers back to every contributing turn."""
    run = []
    size = 0
    for i, turn in enumerate(turns):
        if i and turn["start"] - turns[i - 1]["end"] > 1.5:
            run = []
            size = 0
        for word in re.findall(r"[^\W\d_][\w\u0900-\u097f]*|\d+", normal(turn["text"])):
            digits = DIGITS.get(word, word if word.isdecimal() else "")
            if not digits:
                run = []
                size = 0
                continue
            if size < 7:
                run.append(i)
                size += len(digits)
                if size >= 7:
                    yield from run
            else:
                yield i


def labels(text):
    text = normal(text)
    flags = set()
    if CONTACT.search(text):
        flags.add("personal")
    if re.search(
        r"\b(?:otp|verification code|account number|bank details|código de acceso|mi dirección|cuenta bancaria|número de teléfono|mera number|aadhaar)\b|फ़ोन नंबर|मोबाइल नंबर|खाता संख्या|ओटीपी",
        text,
    ):
        flags.add("sensitive")
    if re.search(
        r"\b(?:cvv|security code|one.time (?:code|password)|bank account|passport number|tax id|número de pasaporte|clave bancaria|código de seguridad|mi correo|meine adresse|mon adresse|numéro de téléphone|mot de passe|minha senha|meu endereço)\b|आधार नंबर|पासपोर्ट नंबर",
        text,
    ):
        flags.add("sensitive")
    if SENSITIVE.search(text):
        flags.add("sensitive")
    if PROFANITY.search(text):
        flags.add("profanity")
    if re.search(
        r"(?<!\w)(?:idiota|cabron|cabrón|chingada|asshole|bitch|chutiya|saala|चूतिया|साला)(?!\w)",
        text,
    ):
        flags.add("profanity")
    return flags


def languages(text):
    text = normal(text)
    tokens = set(re.findall(r"\w+", text))
    found = {code for code, words in LEXICONS.items() if tokens & words}
    if re.search("[\u0900-\u097f]", text):
        found.add("hi")
    return sorted(found)


def screen(turns):
    """Catch code switches and sensitive phrases split between adjacent turns."""
    result = []
    numbers = set(number_runs(turns))
    for i, turn in enumerate(turns):
        codes = languages(turn["text"])
        flags = labels(turn["text"])
        if i in numbers:
            flags.add("personal")
        for j in (i - 1, i + 1):
            if not 0 <= j < len(turns):
                continue
            left, right = turns[min(i, j)], turns[max(i, j)]
            if right["start"] - left["end"] <= 1.5:
                if right["start"] < left["end"]:
                    flags.add("overlap")
                flags.update(
                    (
                        labels(left["text"] + " " + right["text"])
                        - labels(left["text"])
                        - labels(right["text"])
                    )
                    & {"personal", "sensitive"}
                )
        # Match minimal boundary-spanning phrases without copying a risk from
        # an already flagged neighbor to unrelated speech.
        for first in range(max(0, i - 3), i + 1):
            for last in range(max(i, first + 2), min(first + 4, len(turns))):
                group = turns[first : last + 1]
                if any(
                    b["start"] - a["end"] > 1.5 for a, b in itertools.pairwise(group)
                ):
                    continue
                parts = [row["text"] for row in group]
                flags.update(
                    (
                        labels(" ".join(parts))
                        - labels(" ".join(parts[1:]))
                        - labels(" ".join(parts[:-1]))
                    )
                    & {"personal", "sensitive"}
                )
        result.append(
            {"languages": codes, "code_switch": len(codes) > 1, "flags": sorted(flags)}
        )
    return result


def speaker_hints(audio, turns, rate=16000):
    """Cluster spectral envelopes within one recording. No biometric identifiers persist."""
    import numpy as np

    clusters = []
    for turn in turns:
        start, end = turn["start"], turn["end"]
        if not 0 <= start < end <= len(audio) / rate + 0.05:
            raise Hold("speech_alignment")
        x = audio[int(start * rate) : int(min(end, start + 8) * rate)]
        if len(x) < rate * 0.65 or not np.isfinite(x).all():
            yield "unknown"
            continue
        frames = x[: len(x) // 400 * 400].reshape(-1, 400)
        power = np.mean(frames**2, axis=1)
        frames = frames[power > max(1e-6, float(np.median(power)) * 0.5)]
        if len(frames) < 12:
            yield "unknown"
            continue
        spectrum = np.abs(np.fft.rfft(frames * np.hanning(400), axis=1))[:, 3:163]
        bands = np.log1p(spectrum.reshape(len(frames), 20, 8).mean(axis=2))
        feature = np.median(bands, axis=0)
        feature -= feature.mean()
        size = np.linalg.norm(feature)
        if size < 1e-4:
            yield "unknown"
            continue
        feature /= size
        scores = [float(feature @ v) for v in clusters]
        if scores and max(scores) > 0.94:
            yield f"voice-{scores.index(max(scores)) + 1}"
        elif len(clusters) < 8 and (not scores or max(scores) < 0.76):
            clusters.append(feature)
            yield f"voice-{len(clusters)}"
        else:
            yield "unknown"


def dialogue_checks(folder, product, reviews):
    """Verify declared speech covers retained, reviewed source dialogue."""
    from .audio import output_names
    from .contracts import load
    from .critics import sequences

    data = load(folder / "knowledge.json")
    checked = 0
    for name, (shots, _) in zip(
        output_names(folder, product), sequences(folder, product, data), strict=True
    ):
        if name not in reviews:
            continue
        spans = []
        cursor = 0
        for row in reviews[name]["spans"]:
            end = row["end_ms"] / 1000
            spans.append((cursor, end, row["kind"], row.get("speaker", "unknown")))
            cursor = end
        retained = []
        for shot in shots:
            if shot.get("silent"):
                continue
            file, start, _ = shot["layers"][0]
            stop = start + shot.get("camera_end", shot["frames"] / 30)
            src = data["sources"][file]
            segments = src.get("segments", [])
            speakers = src.get("reviewed_speakers", ["unknown"] * len(segments))
            if len(speakers) != len(segments):
                raise Hold("speaker_mismatch")
            for (a, b, text), speaker in zip(segments, speakers, strict=True):
                left, right = max(a, start), min(b, stop)
                if right - left < 0.04:
                    continue
                if a < start - 0.025 or b > stop + 0.025:
                    raise Hold("interrupted_dialogue")
                begin = shot["at"] + left - start
                end = shot["at"] + right - start
                matched = [
                    (kind, voice)
                    for x, y, kind, voice in spans
                    if min(end, y) - max(begin, x) > 0.0001
                ]
                kinds = {kind for kind, _ in matched}
                if speaker != "unknown" and any(
                    voice != speaker and kind not in ("sensitive", "mask-overlap")
                    for kind, voice in matched
                ):
                    raise Hold("speaker_mismatch")
                if end > cursor + 0.001:
                    raise Hold("dialogue_not_reviewed")
                retained.append(
                    {"start": begin, "end": end, "text": text, "kinds": kinds}
                )
        retained.sort(key=lambda row: row["start"])
        for row, report in zip(retained, screen(retained), strict=True):
            risks = set(report["flags"])
            kinds = row["kinds"]
            if "overlap" in risks and kinds - {"mask-overlap", "sensitive"}:
                raise Hold("overlapping_dialogue")
            if not kinds or "ambience" in kinds:
                raise Hold("dialogue_not_reviewed")
            if risks & {"personal", "sensitive"} and kinds - {
                "sensitive",
                "mask-overlap",
            }:
                raise Hold("sensitive_dialogue")
            if "profanity" in risks and "clear" in kinds:
                raise Hold("unclassified_profanity")
            checked += 1
    return checked


def voice_regions(audio, windows, rate=16000, *, model=None):
    """Provisional diarization inside activity windows, without retaining voiceprints."""
    blocks = []
    for start, end in windows:
        if not 0 <= start < end <= len(audio) / rate + 0.05:
            raise Hold("speech_alignment")
        if blocks and start < blocks[-1]["end"]:
            raise Hold("speech_alignment")
        # Learned speaker embeddings need longer phonetic context than the
        # spectral fallback. Preserve activity gaps as hard boundaries.
        count = max(1, round((end - start) / (3.0 if model is not None else 1.5)))
        for i in range(count):
            blocks.append(
                {
                    "start": start + (end - start) * i / count,
                    "end": end
                    if i + 1 == count
                    else start + (end - start) * (i + 1) / count,
                }
            )
    result = []
    if model is not None:
        from .voices import group

        if rate != 16000:
            raise Hold("speech_alignment")
        hints = group(model, audio, blocks)
    else:
        hints = speaker_hints(audio, blocks, rate)
    for block, voice in zip(blocks, hints, strict=True):
        if (
            result
            and result[-1]["end"] == block["start"]
            and voice == result[-1]["voice"]
        ):
            result[-1]["end"] = block["end"]
        else:
            result.append({**block, "voice": voice})
    return result


def gaps(windows, turns):
    """Keep untranscribed portions of partially recognized speech windows."""
    covered = sorted((turn["start"], turn["end"]) for turn in turns)
    for start, end in windows:
        cursor = start
        for left, right in covered:
            if left >= end:
                break
            if right <= cursor:
                continue
            if left - cursor >= 0.35:
                yield [cursor, left]
            cursor = max(cursor, right)
        if end - cursor >= 0.35:
            yield [cursor, end]
