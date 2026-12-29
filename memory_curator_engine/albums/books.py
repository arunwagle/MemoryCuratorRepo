"""Two photo books from one inspectable, trip-local selection."""

import json
import tempfile
import textwrap
from itertools import groupby
from pathlib import Path

from ..common.media import PHOTO_EXTENSIONS
from .report import decode_album_image, draw_image


class NoUsablePhotos(ValueError):
    """No photo passed the automatic selection checks."""


def photo(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in PHOTO_EXTENSIONS:
        raise ValueError(f"Invalid photo path {name}")
    image = decode_album_image(path)
    if image is None:
        raise ValueError(f"Cannot decode {path}")
    return image


def propose(root, title, paths=None, clock=None, *, sources=None, observations=None):
    import imagehash
    from PIL import ImageFilter, ImageStat
    from pillow_heif import register_heif_opener

    register_heif_opener()
    records = []
    for p in sorted(root.rglob("*") if paths is None else paths):
        if not p.is_file() or p.suffix.lower() not in PHOTO_EXTENSIONS:
            continue
        name = p.relative_to(root).as_posix()
        im = photo(root, name)
        if clock is not None:
            date = clock[name]["time"]
        else:
            from ..chronology import capture

            date = capture(p)[0].isoformat()
        im.thumbnail((512, 512))
        gray = im.convert("L")
        light = ImageStat.Stat(gray)
        edges = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).mean[0]
        score = edges + light.stddev[0] / 4 - abs(light.mean[0] - 128) / 10
        if sources:
            score = sources[name]["scores"]["album_purpose"] + 0.1 * score
        info = (observations or {}).get(name, {})
        if info.get("max_people") or info.get("max_faces"):
            score += 2
        records.append(
            (
                date,
                name,
                score,
                imagehash.phash(im),
                im.width / im.height,
                light.stddev[0],
            )
        )
    chapters = []
    review = []
    favorites = []
    highlights = []
    for day, items in groupby(sorted(records), lambda r: r[0][:10].replace(":", "-")):
        keep = []
        for row in sorted(items, key=lambda r: -r[2]):
            if row[5] < 5 or any(row[3] - k[3] <= 5 for k in keep):
                review.append(row[1])
            else:
                keep.append(row)
        if not keep:
            continue
        # Reserve different parts of the day even if one viewpoint dominates.
        keep.sort()
        count = min(6, 1 + len(keep) // 8)
        picks = [
            max(
                keep[k * len(keep) // count : (k + 1) * len(keep) // count],
                key=lambda r: r[2] + min(r[4], 1.6) * 5,
            )
            for k in range(count)
        ]
        favorites.append(max(picks, key=lambda r: r[2])[1])
        highlights.append({"title": day, "photos": [r[1] for r in picks]})
        chapters.append({"title": day, "photos": [r[1] for r in keep]})
    if not favorites:
        raise NoUsablePhotos("No usable photos in the selected directory")
    all_names = [n for ch in chapters for n in ch["photos"]]
    if len(favorites) > 4:
        favorites = [favorites[round(i * (len(favorites) - 1) / 3)] for i in range(4)]
    cover = list(
        dict.fromkeys(
            favorites + [p for item in highlights for p in item["photos"]] + all_names
        )
    )[:4]
    return {
        "root": str(root),
        "title": title,
        "subtitle": "TRAVEL JOURNAL",
        "author": "",
        "cover": cover,
        "complete": chapters,
        "short": highlights,
        "review": review,
    }


def groups(ratios):
    """Fit contiguous pictures to rows, minimizing whitespace without cropping."""
    n = len(ratios)
    best = {n: (0, [])}
    for start in reversed(range(n)):
        choices = []
        for end in range(start + 1, min(n, start + 6) + 1):
            for mid in range(start + 1, end + 1):
                rows = [range(start, mid)]
                if mid < end:
                    rows.append(range(mid, end))
                heights = [
                    (900 - 8 * (len(r) - 1)) / sum(ratios[i] for i in r) for r in rows
                ]
                scale = min(1, (487 - 8 * (len(rows) - 1)) / sum(heights))
                area = sum(heights) * scale**2 * 900
                loss = (
                    1
                    - area / (900 * 487)
                    + 0.18
                    + max(0, 180 - min(heights) * scale) / 100
                )
                cost, tail = best[end]
                choices.append((cost + loss, [(rows, heights, scale)] + tail))
        best[start] = min(choices, key=lambda x: x[0])
    return best[0][1]


def render(plan, edition, path):
    from reportlab.lib.colors import HexColor
    from reportlab.pdfgen.canvas import Canvas

    root = Path(plan["root"]).resolve()
    c = Canvas(str(path), pagesize=(960, 620))
    c.setTitle(plan["title"] + " / " + edition)

    def label(x, y, s, size=11, font="Helvetica-Bold", color="#244740", width=None):
        size = min(
            size, (width or (932 - x)) * size / max(1, c.stringWidth(s, font, size))
        )
        if size < 7:
            raise ValueError(f"Shorten text: {s}")
        c.setFont(font, size)
        c.setFillColor(HexColor(color))
        c.drawString(x, y, s)

    def pic(n, x, y, w, h):
        draw_image(c, photo(root, n), (x, y, w, h))

    def bg(color):
        c.setFillColor(HexColor(color))
        c.rect(0, 0, 960, 620, fill=1, stroke=0)

    def page_number():
        label(908, 580, f"{c.getPageNumber():02}", 10)

    bg("#102f2f")
    cover = plan["cover"]
    if len(cover) == 4:
        boxes = [
            (0, 132, 366, 488),
            (370, 368, 590, 252),
            (370, 132, 291, 232),
            (665, 132, 295, 232),
        ]
    elif 1 <= len(cover) <= 3:
        w = 964 / len(cover)
        boxes = [(i * w, 132, w - 4, 488) for i in range(len(cover))]
    else:
        raise ValueError("Use one to four cover photos")
    for name, box in zip(cover, boxes):
        pic(name, *box)
    label(27, 37, plan["title"], 86, "Times-Roman", "#F6F4ED", 620)
    label(679, 80, plan["subtitle"], 13, "Helvetica-Bold", "#a6caba")
    label(679, 49, plan["author"], 23, "Times-Italic", "#F6F4ED")
    c.showPage()
    for item in plan[edition]:
        names = item["photos"]
        if not names:
            raise ValueError("Empty chapter")
        title = item["title"]
        caption = item.get("caption", "")
        ch = item.get("chapter", "")
        layout = item.get("layout", "gallery")
        if layout == "gallery":
            from PIL import Image

            ratios = []
            for name in names:
                with Image.open(root / name) as src:
                    ratio = src.width / src.height
                    ratios.append(
                        1 / ratio
                        if src.getexif().get(274, 1) in (5, 6, 7, 8)
                        else ratio
                    )
            for k, (rows, heights, scale) in enumerate(groups(ratios)):
                bg("#F6F4ED")
                label(30, 590, ch, 10, width=820)
                label(29, 551, title, 31, "Times-Roman", "#132f2d", 850)
                label(899, 590, f"{c.getPageNumber():03}", 10, width=40)
                y = 288 + (sum(heights) * scale + 8 * (len(rows) - 1)) / 2
                for row, height in zip(rows, heights):
                    h = height * scale
                    x = (960 - sum(ratios[i] * h for i in row) - 8 * (len(row) - 1)) / 2
                    y -= h
                    for i in row:
                        w = ratios[i] * h
                        draw_image(c, photo(root, names[i]), (x, y, w, h), "contain")
                        x += w + 8
                    y -= 8
                label(30, 17, caption if k == 0 else plan["author"], 12, "Helvetica")
                c.showPage()
        elif layout in ("trio", "spread") and len(names) == 3:
            bg("#F6F4ED")
            label(32, 580, ch)
            page_number()
            label(30, 532, title, 36, "Times-Roman", "#132f2d")
            if layout == "trio":
                for j, n in enumerate(names):
                    pic(n, 32 + 302 * j, 73, 292, 430)
            else:
                pic(names[0], 32, 73, 583, 430)
                for j, n in enumerate(names[1:]):
                    pic(n, 623, 292 - j * 219, 305, 211)
            label(32, 31, caption, 15, "Helvetica")
            c.showPage()
        elif layout in ("feature", "wide") and len(names) == 1:
            bg("#102f2f")
            if layout == "feature":
                draw_image(c, photo(root, names[0]), (0, 0, 690, 620), "contain")
                label(706, 447, ch, 10, "Helvetica-Bold", "#a6caba")
                y = 396
                for line in textwrap.wrap(title, 15):
                    label(705, y, line, 30, "Times-Roman", "#F6F4ED")
                    y -= 34
                y -= 15
                for line in textwrap.wrap(caption, 31):
                    if y < 50:
                        raise ValueError("Feature caption too long")
                    label(706, y, line, 14, "Helvetica", "#f6f4ed")
                    y -= 20
                label(908, 31, f"{c.getPageNumber():02}", 10, "Helvetica", "#a6caba")
            else:
                pic(names[0], 0, 124, 960, 496)
                label(30, 96, ch, 10, "Helvetica-Bold", "#a6caba")
                label(28, 53, title, 36, "Times-Roman", "#f5f4e9")
                label(30, 23, caption, 14, "Helvetica", "#f5f4e9", 860)
                label(905, 23, f"{c.getPageNumber():02}", 10, "Helvetica", "#a6caba")
            c.showPage()
        else:
            raise ValueError(f"Invalid layout or count for {title}")
    pages = c.getPageNumber() - 1
    c.save()
    return pages


def run(folder, args):
    out = folder / "albums"
    out.mkdir(parents=True, exist_ok=True)
    plan_path = out / "book.json"
    if args.photos:
        if plan_path.exists():
            raise ValueError("Existing book.json preserved. Omit --photos to reuse it.")
        plan = propose(args.photos.resolve(), folder.name)
        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False))
    else:
        plan = json.loads(plan_path.read_text())
    print(plan_path)
    root = Path(plan["root"]).resolve()
    names = set(plan["cover"])
    if len(names) != len(plan["cover"]) or not 1 <= len(names) <= 4:
        raise ValueError("Choose one to four distinct cover photos")
    complete = {p for chapter in plan["complete"] for p in chapter["photos"]}
    if not names.issubset(complete):
        raise ValueError("Include each cover photo in the complete edition")
    for edition in ("short", "complete"):
        photos = [p for item in plan[edition] for p in item["photos"]]
        if not photos or len(photos) != len(set(photos)):
            raise ValueError(f"Empty or duplicate content in {edition}")
        if not set(photos).issubset(complete):
            raise ValueError("Include every short album photo in the complete edition")
        names.update(photos)
        print(edition, len(photos), "photos")
    for name in names:
        path = (root / name).resolve()
        if (
            not path.is_relative_to(root)
            or not path.is_file()
            or path.suffix.lower() not in PHOTO_EXTENSIONS
        ):
            raise ValueError(f"Invalid photo {name}")
    if args.execute:
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            for edition in getattr(args,"editions",("short","complete")):
                path = Path(tmp) / (edition + ".pdf")
                print(
                    edition,
                    render(plan, edition, path),
                    "pages",
                    out / path.name,
                    flush=True,
                )
            for path in Path(tmp).glob("*.pdf"):
                path.replace(out / path.name)
    return 0
