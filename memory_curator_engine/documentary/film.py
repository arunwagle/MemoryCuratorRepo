"""Finishing tools for a single long-form hike film."""

import hashlib
import json
import math

from ..discovery import pilot


def token(shot, edit=None):
    """Key the picture independently of the chapter clock and soundtrack."""
    fields = (
        "heading",
        "label",
        "hold",
        "subs",
        "frames",
        "layers",
        "key",
        "clean",
        "keep_frames",
        "edge_hold",
        "chapter_in",
        "chapter_out",
    )
    values = {k: shot[k] for k in fields if k in shot}
    if edit and (shot.get("heading") or shot.get("subs")):
        values["design"] = {k: edit[k] for k in ("font", "serif", "label")}
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def title_image(path, shot, edit):
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGBA", (1920, 1080))
    pen = ImageDraw.Draw(canvas)
    for y in range(1080):
        alpha = int(183 * max(0, 1 - abs(y - 575) / 575) ** 1.4)
        pen.line((0, y, 1920, y), fill=(5, 14, 18, alpha))

    def line(text, y, font, size, color):
        for n in range(size, 15, -2):
            face = ImageFont.truetype(font, n)
            if pen.textlength(text, font=face) < 1630:
                break
        pen.text(
            (960, y),
            text,
            anchor="mm",
            font=face,
            fill=color,
            stroke_width=1,
            stroke_fill=(0, 0, 0, 105),
        )

    line(shot.get("label", edit["label"]), 456, edit["font"], 32, "#ffde9e")
    pen.line((916, 505, 1004, 505), fill="#ffde9e", width=3)
    line(
        " ".join(shot["heading"]), 591, edit.get("serif") or edit["font"], 100, "white"
    )
    canvas.save(path)


def picture(root, work, shot, edit, part):
    if shot.get("keep_frames"):
        from .sanitation import clean_picture

        source = work / "uncut.mp4"
        pilot.video(root, work, shot, edit, source)
        clean_picture(source, part, shot)
        return
    if not shot.get("heading"):
        pilot.video(root, work, shot, edit, part)
        return
    path = work / "title.png"
    title_image(path, shot, edit)
    pilot.video(root, work, shot, edit, part, title_card=path)


def credits(root, work, plan):
    """Turn very short recordings into a closing sequence of contact sheets."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    stills = plan.get("stills", []) + plan.get("callbacks", [])
    pages = math.ceil(len(stills) / 8)
    for i in range(pages):
        canvas = Image.new("RGB", (1920, 1080), "#08171c")
        pen = ImageDraw.Draw(canvas)
        face = ImageFont.truetype(plan["edit"]["font"], 30)
        heading = ImageFont.truetype(
            plan["edit"].get("serif") or plan["edit"]["font"], 66
        )
        pen.text((960, 152), plan["title"], anchor="mm", font=heading, fill="white")
        pen.text(
            (960, 241),
            plan.get("credit") or "OUTTAKES",
            anchor="mm",
            font=face,
            fill="#ffde9e",
        )
        page = stills[i * 8 : i * 8 + 8]
        for j, item in enumerate(page):
            frame = work / "still.png"
            frame.unlink(missing_ok=True)
            pilot.ff(
                "-ss",
                item.get("start", 0),
                "-i",
                root / item["file"],
                "-frames:v",
                1,
                "-vf",
                "scale=800:-2",
                frame,
            )
            with Image.open(frame) as source:
                tile = ImageOps.fit(source, (420, 236))
                if item.get("brighten"):
                    from PIL import ImageEnhance

                    tile = ImageEnhance.Brightness(tile).enhance(item["brighten"])
            row, col = divmod(j, 4)
            count = min(4, len(page) - row * 4)
            x = 960 - (count * 438 - 18) // 2 + 438 * col
            y = (322 if len(page) > 4 else 452) + row * 258
            canvas.paste(tile, (x, y))
        pen.text(
            (960, 925),
            f"{i + 1:02}    /    {pages:02}",
            anchor="mm",
            font=face,
            fill="#b3c8c9",
        )
        canvas.save(work / "sheet.png")
        part = work / f"credits{i}.mp4"
        pilot.ff(
            "-loop",
            1,
            "-framerate",
            30,
            "-i",
            work / "sheet.png",
            "-vf",
            "fade=in:d=0.45,fade=out:st=5.4:d=0.6",
            "-frames:v",
            180,
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            20,
            "-pix_fmt",
            "yuv420p",
            "-threads",
            4,
            part,
        )
        yield part


def soundtrack(root, folder, work, plan, sections):
    import numpy as np

    rate = pilot.RATE
    mix = plan.get("mix", {})
    previous = None
    with (work / "audio.raw").open("wb") as output:
        for c, shots in sections(plan):
            length = sum(s["frames"] for s in shots) * (rate // pilot.FPS)
            bed = np.zeros((length, 2), np.float32)
            for cue in c["cues"]:
                start = round(cue["at"] * rate)
                count = round(cue["seconds"] * rate)
                music = pilot.pcm(
                    folder / cue["file"],
                    cue.get("start", 0),
                    count / rate,
                    mix.get("music_db", -19),
                    35,
                )
                fade = min(3 * rate, count // 2)
                if fade:
                    ramp = np.linspace(0, 1, fade)[:, None]
                    music[:fade] *= ramp
                    music[-fade:] *= ramp[::-1]
                bed[start : start + count] += music
            offset = 0
            prev = 0
            for s in shots:
                n = s["frames"] * (rate // pilot.FPS)
                name, start, _ = s["layers"][0]
                if s.get("ambience"):
                    name, start = s["ambience"]
                if s.get("carry_audio"):
                    name, start = previous
                previous = (name, start + n / rate)
                if s.get("silent"):
                    audio = np.zeros((n, 2), np.float32)
                else:
                    audio = pilot.pcm(
                        root / name,
                        start,
                        n / rate,
                        s.get("level", -22),
                        s.get("highpass", 140),
                        optional_ambience=s.get("dialogue") is False,
                    )
                gain = 10 ** (s.get("music", -10 if s.get("subs") else -2) / 20)
                if mix:
                    # Keep music behind voices, including unsubtitled conversations.
                    if s.get("subs") or s.get("level", -22) >= -19:
                        gain = 10 ** (mix.get("speech_duck_db", -12) / 20)
                    elif s.get("level", -22) >= -24:
                        gain = 10 ** (mix.get("ambience_duck_db", -4) / 20)
                    else:
                        gain = 1.0
                ramp = (
                    min(n, int(rate * (0.12 if gain < prev else 1.2)))
                    if mix
                    else min(n, rate // 3)
                )
                cue = bed[offset : offset + n]
                cue[:ramp] *= np.linspace(prev, gain, ramp)[:, None]
                cue[ramp:] *= gain
                prev = gain
                pilot.chapter_envelope(audio, s)
                audio += cue
                if s is shots[-1]:
                    fade = min(n, rate)
                    audio[-fade:] *= np.linspace(1, 0, fade)[:, None]
                audio.tofile(output)
                offset += n
        seconds = 6 * math.ceil(len(plan.get("stills", [])) / 8)
        if seconds:
            if plan.get("outro"):
                cue = plan["outro"]
                track = pilot.pcm(
                    folder / cue["file"], cue.get("start", 0), seconds, -21, 35
                )
                track[:rate] *= np.linspace(0, 1, rate)[:, None]
                track[-3 * rate :] *= np.linspace(1, 0, 3 * rate)[:, None]
            else:
                track = np.zeros((seconds * rate, 2), np.float32)
            track.tofile(output)


def audio_key(folder, plan):
    """Invalidate a partial mix when a score or a sound edit changes."""
    from ..discovery.index import fingerprint

    tracks = {cue["file"] for c in plan["chapters"] for cue in c["cues"]}
    if plan.get("outro"):
        tracks.add(plan["outro"]["file"])
    state = {
        "mix_version": 2,
        # A held picture edge never changes the source audio interval.
        "plan": {
            **{k: v for k, v in plan.items() if k != "edit"},
            "shots": [
                {k: v for k, v in shot.items() if k != "edge_hold"}
                for shot in plan["shots"]
            ],
        },
        "tracks": {name: fingerprint(folder / name) for name in tracks},
    }
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def audit(movie, shots):
    """Check the whole feature without holding the decoded soundtrack in RAM."""
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(movie))
    try:
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if (
            frames != sum(x["frames"] for x in shots)
            or abs(fps - pilot.FPS) > 0.01
            or (width, height) != (1920, 1080)
        ):
            raise ValueError(
                f"Unexpected picture format: {frames} frames at {fps} fps, {width}x{height}"
            )
        # Fade-ins start on black. Check their midpoint separately before
        # excluding the intentionally dark first frame from the keyframe count.
        offset = 0
        for shot in shots:
            if shot.get("chapter_in"):
                cap.set(cv2.CAP_PROP_POS_FRAMES, offset + shot["frames"] // 2)
                ok, frame = cap.read()
                if not ok or frame.std() <= 5:
                    raise ValueError("Missing picture following chapter fade")
            offset += shot["frames"]
    finally:
        cap.release()
    # Every independently encoded shot starts on a key frame. Credit pages fade up from black.
    raw = pilot.ff(
        "-skip_frame",
        "nokey",
        "-i",
        movie,
        "-vf",
        "scale=160:90",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "-",
    )
    sampled = np.frombuffer(raw, dtype="uint8").reshape(-1, 90, 160)
    if len(sampled) < len(shots) or sum(sampled.std(axis=(1, 2)) > 5) < sum(
        not s.get("credits") and not s.get("chapter_in") for s in shots
    ):
        raise ValueError("Check dark or missing shots")
    peak = total = 0.0
    size = 0
    for start in range(0, math.ceil(frames / fps), 60):
        samples = np.frombuffer(
            pilot.ff(
                "-ss",
                start,
                "-i",
                movie,
                "-t",
                60,
                "-vn",
                "-ac",
                2,
                "-ar",
                pilot.RATE,
                "-f",
                "f32le",
                "-",
            ),
            dtype="<f4",
        )
        size += len(samples)
        peak = max(peak, float(np.abs(samples).max(initial=0)))
        total += float(np.sum(samples**2, dtype="float64"))
    seconds = size / (2 * pilot.RATE)
    rms = math.sqrt(total / max(1, size))
    if (
        abs(seconds - frames / pilot.FPS) > 0.05
        or (
            not 0.005 < rms < 0.5
            and not (rms == 0 and all(s.get("silent") for s in shots))
        )
        or peak > 1
    ):
        raise ValueError(f"Check audio: {seconds}s, RMS {rms}, peak {peak}")
    return {
        "frames": frames,
        "fps": fps,
        "width": width,
        "height": height,
        "keyframes": len(sampled),
        "audio_seconds": seconds,
        "rms": rms,
        "peak": peak,
    }
