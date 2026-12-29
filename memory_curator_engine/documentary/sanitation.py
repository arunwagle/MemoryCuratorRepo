"""Look for brief lens obstructions between the usual midpoint checks."""

import subprocess
from pathlib import Path

import numpy as np

from ..discovery.index import save
from ..discovery.pilot import FPS

WIDTH, HEIGHT = 160, 90
STRIDE = WIDTH * HEIGHT * 3


def features(frame):
    import cv2

    y, red, blue = cv2.split(cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb))
    # Broad, soft, warm patches entering at the border can be a finger.
    # Thresholds deliberately favour recall. A jacket or rock can also trigger review.
    detail = cv2.absdiff(y, cv2.GaussianBlur(y, (5, 5), 1.1))
    smooth = cv2.blur(detail, (9, 9)) < 4
    warm = (red > 140) & (blue < 130) & (y > 20) & smooth
    border = warm.copy()
    border[16:-16, 26:-26] = False
    return [
        warm.mean(),
        border.mean(),
        (y < 19).mean(),
        y.std(),
        detail.mean(),
        (y > 246).mean(),
    ]


def decode(movie):
    import imageio_ffmpeg

    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        "-threads",
        "6",
        "-filter_threads",
        "1",
        "-i",
        str(movie),
        "-an",
        "-vf",
        f"scale={WIDTH}:{HEIGHT}:flags=fast_bilinear",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while raw := proc.stdout.read(STRIDE):
            yield np.frombuffer(raw, dtype=np.uint8).reshape(HEIGHT, WIDTH, 3)
        if proc.wait():
            raise RuntimeError("Failed to decode film for visual review")


def reasons(row):
    warm, edge, black, spread, detail, white = row
    issues = []
    if warm > 0.065 and edge > 0.02:
        issues.append("possible lens obstruction")
    if black > 0.48 or white > 0.62 or spread < 8:
        issues.append("exposure")
    if detail < 0.9:
        issues.append("low detail")
    return issues


def has_black_borders(frame):
    """Detect paired, flat black bands around visible content, excluding fades."""
    import cv2

    y = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    h, w = y.shape
    x, z = max(1, w // 40), max(1, h // 40)
    if y[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].mean() < 30:
        return False

    def black(band):
        return band.mean() < 12 and band.std() < 4

    return (black(y[:, :x]) and black(y[:, -x:])) or (black(y[:z]) and black(y[-z:]))


def scan(frames, plan, dest):
    import cv2

    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    findings = []
    overview = []
    rows = []
    count = 0
    frames = iter(frames)
    for number, shot in enumerate(plan["shots"], 1):
        worst = {}
        ranges = {}
        start = count
        # Keep both edges and the interior even when no detector fires.
        samples = [round((shot["frames"] - 1) * i / 4) for i in range(5)]
        strip = []
        run = 0
        streak = {}
        longest = {}
        for _ in range(shot["frames"]):
            frame = next(frames, None)
            if frame is None:
                raise ValueError("Film ends before the planned shot list")
            while len(strip) < len(samples) and count - start == samples[len(strip)]:
                strip.append(frame.copy())
            row = features(frame)
            run = run + 1 if has_black_borders(frame) else 0
            if run >= 6:
                issue = "black borders"
                ranges.setdefault(issue, [count - start - run + 1, 0])[1] = (
                    count - start
                )
                if issue not in worst or run > worst[issue][0]:
                    worst[issue] = (run, count, frame.copy())
            issues = reasons(row)
            for reason in set(streak) | set(issues):
                streak[reason] = streak.get(reason, 0) + 1 if reason in issues else 0
                longest[reason] = max(streak[reason], longest.get(reason, 0))
            for issue in issues:
                score = {
                    "possible lens obstruction": row[0] + row[1],
                    "exposure": max(row[2], row[5], 1 - row[3] / 8),
                    "low detail": 1 - row[4],
                }[issue]
                ranges.setdefault(issue, [count - start, count - start])[1] = (
                    count - start
                )
                if issue not in worst or score > worst[issue][0]:
                    worst[issue] = (score, count, frame.copy())
            count += 1
        page = f"shots-{(number - 1) // 10 + 1:03}.jpg"
        overview.append(
            {
                "sheet": page,
                "row": len(rows) + 1,
                "id": shot["id"],
                "output_frames": [start + i for i in samples],
                "layers": shot["layers"],
                "edge_hold": shot.get("edge_hold"),
                "keep_frames": shot.get("keep_frames"),
            }
        )
        rows.append(np.hstack(strip))
        if len(rows) == 10 or number == len(plan["shots"]):
            if not cv2.imwrite(str(dest / page), np.vstack(rows)):
                raise OSError("Cannot write shot overview")
            rows.clear()
        for issue, (score, index, frame) in worst.items():
            name = f"{index}.jpg"
            cv2.imwrite(str(dest / name), frame)
            findings.append(
                {
                    "first": ranges[issue][0],
                    "last": ranges[issue][1],
                    "id": shot["id"],
                    "file": shot["layers"][0][0],
                    "time": round(index / FPS, 3),
                    "frame": index,
                    "reason": issue,
                    "consecutive_frames": longest.get(issue, int(score)),
                    "score": round(float(score), 4),
                    "preview": name,
                }
            )
    # Credit fades are intentional. Keep the middle of each contact sheet for inspection.
    pages = []
    for i, frame in enumerate(frames):
        if i % (6 * FPS) == 3 * FPS:
            name = f"page-{len(pages) + 1}.jpg"
            cv2.imwrite(str(dest / name), frame)
            pages.append(name)
        count += 1
    expected = (
        sum(x["frames"] for x in plan["shots"])
        + ((len(plan.get("stills", [])) + 7) // 8) * 6 * FPS
    )
    if count != expected:
        raise ValueError(f"Expected {expected} frames but decoded {count}")
    priority = sum(
        1
        for item in findings
        if item["reason"] == "black borders"
        or (
            item["reason"] == "possible lens obstruction"
            and (
                item["score"] > 0.55
                or (item["score"] >= 0.32 and item["consecutive_frames"] >= FPS // 2)
            )
        )
        or (
            item["reason"] in {"low detail", "exposure"}
            and item["consecutive_frames"] >= FPS
            and item["score"] > 0.90
        )
    )
    report = {
        "priority": priority,
        "frames": count,
        "findings": findings,
        "credits": pages,
        "overview": overview,
    }
    save(dest / "scan.json", report)
    return report


def validate_ranges(shot):
    """Validate half-open source-frame ranges for a reviewed cutaway."""
    if "keep_frames" not in shot:
        return
    if shot.get("subs") or shot.get("heading"):
        raise ValueError("Use a different take for a titled or speaking shot")
    last = total = 0
    for a, b in shot["keep_frames"]:
        if (
            type(a) is not int
            or type(b) is not int
            or not last <= a < b <= shot["frames"]
        ):
            raise ValueError("Use ordered, non-overlapping ranges within the shot")
        last = b
        total += b - a
    if total < shot["frames"] / 2:
        raise ValueError("Replace the take when more than half the picture is blocked")


def clean_picture(source, dest, shot):
    """Keep the scene clock and location audio fixed while removing blocked frames."""
    from ..discovery.pilot import ff

    validate_ranges(shot)
    spans = shot["keep_frames"]
    count = sum(b - a for a, b in spans)
    select = "+".join(f"between(n,{a},{b - 1})" for a, b in spans)
    filters = (
        f"select='{select}',setpts=N*{shot['frames']}/{count}/({FPS}*TB),"
        f"fps={FPS},tpad=stop_mode=clone:stop_duration=0.15"
    )
    ff(
        "-i",
        source,
        "-vf",
        filters,
        "-frames:v",
        shot["frames"],
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        17,
        "-pix_fmt",
        "yuv420p",
        "-threads",
        5,
        dest,
    )


def review_page(report, dest, movie):
    from html import escape

    target = escape(movie.resolve().as_uri(), quote=True)
    cards = []
    for item in report["findings"]:
        start = max(0, item["time"] - 1.25)
        stamp = f"{int(item['time'] // 60):02}:{item['time'] % 60:05.2f}"
        cards.append(f"""<a href="{target}#t={start}" target="_blank" rel="noopener">
        <img src="{item["preview"]}" alt="Review frame"><b>{stamp} · {escape(item["reason"])}</b>
        {escape(item["file"])} · {escape(item["id"])}<br>Shot frames {item["first"]}–{item["last"]}</a>""")
    sheets = "".join(
        f'<img src="{src}" alt="Closing sheet">' for src in report["credits"]
    )
    overview = "".join(
        f'<a href="{target}#t={row["output_frames"][0] / FPS:.3f}">'
        f'<img loading="lazy" src="{row["sheet"]}" alt="Shots from {i + 1}"></a>'
        for i, row in enumerate(report.get("overview", []))
        if row["row"] == 1
    )
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>MemoryCurator · Film review</title>
    <style>body{{margin:4vw;background:#0c1e21;color:#eee;font:16px/1.6 system-ui}}main{{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(270px,1fr))}}
    a{{text-decoration:none;color:#eee;background:#193337;padding:15px}}a:hover{{outline:2px solid #eec27f}}img{{display:block;width:100%}}b{{color:#ffda95;display:block}}</style>
    <h1>Film review</h1><p>{report["frames"]:,} frames checked · {len(cards)} flags · {report["priority"]} high priority</p>
    <p>Open a frame to review the surrounding footage. Frame ranges are zero-based and relative to each shot. Check for false alarms such as jackets or shadows before editing.</p>
    <main>{"".join(cards)}</main><h2>All shots in playback order</h2>
    <p>Each row shows five samples from one shot. Open a sheet to play from its first shot. See scan.json for source layers and frame positions.</p>
    {overview}<h2>Closing sheets</h2><main>{sheets}</main></html>"""
    (dest / "review.html").write_text(html, encoding="utf8")


def check(movie, plan, dest):
    report = scan(decode(movie), plan, dest)
    review_page(report, dest, movie)
    print(
        f"Visual review: {len(report['findings'])} flags, {report['priority']} high priority. See {dest / 'review.html'}"
    )
    return report
