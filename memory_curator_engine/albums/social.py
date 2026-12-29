"""Private, opt-in photo spreads and a vertical moving album from one book edit."""

import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .books import photo

MOVIE = "Floating photos.mp4"
FPS = 30
HOLD = 105
PAPER = "#FCF7EE"
INK = "#123C39"
RUST = "#A23E22"


def chapters(book):
    """Freeze explicit photo choices or distribute short-book photos in order."""
    settings = book.get("social")
    if settings is True:
        names = [p for day in book["short"] for p in day["photos"]]
        if len(names) > 20:
            names = [names[round(i * (len(names) - 1) / 19)] for i in range(20)]
        size = max(1, math.ceil(len(names) / 4))
        settings = [
            {
                "title": book["title"] if not i else f"Part {i + 1}",
                "photos": names[i * len(names) // size : (i + 1) * len(names) // size],
            }
            for i in range(size)
        ]
    if not isinstance(settings, list) or not 1 <= len(settings) <= 5:
        raise ValueError("Choose one to five album spreads")
    allowed = {p for day in book["complete"] for p in day["photos"]}
    used = set()
    for item in settings:
        if not isinstance(item, dict) or set(item) - {"title", "caption", "photos"}:
            raise ValueError("Invalid spread")
        pics = item.get("photos")
        if (
            not isinstance(pics, list)
            or not 1 <= len(pics) <= 4
            or any(not isinstance(p, str) or p not in allowed for p in pics)
            or len(set(pics)) != len(pics)
            or used.intersection(pics)
        ):
            raise ValueError("Repeated or unverified social photo")
        used.update(pics)
        for text, limit in ((item.get("title"), 60), (item.get("caption", ""), 94)):
            if not isinstance(text, str) or not text.isprintable() or len(text) > limit:
                raise ValueError("Invalid spread text")
        if not item["title"].strip():
            raise ValueError("Missing spread title")
    return settings


def outputs(book):
    if not book.get("social"):
        return []
    return [f"Carousel {n + 1:02}.jpg" for n in range(2 * len(chapters(book)))] + [
        MOVIE
    ]


def font(size, style):
    face = {"serif": "Georgia", "italic": "Georgia Italic", "sans": "Arial Bold"}[style]
    path = Path("/System/Library/Fonts/Supplemental") / (face + ".ttf")
    if not path.is_file():
        path = {
            "serif": "DejaVuSerif.ttf",
            "italic": "DejaVuSerif-Italic.ttf",
            "sans": "DejaVuSans-Bold.ttf",
        }[style]
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default(size=size)


def write(im, pos, text, size, width, color=INK, style="sans"):
    pen = ImageDraw.Draw(im)
    face = font(size, style)
    if pen.textlength(text, font=face) > width:
        face = font(
            max(10, int(size * width / pen.textlength(text, font=face)) - 1), style
        )
    pen.text(pos, text, font=face, fill=color, anchor="mm")


def print_layer(source, width, height, angle):
    # Fit the full original in the mat. All decorative crops are confined to backgrounds.
    art = ImageOps.contain(source, (width, height), method=Image.Resampling.LANCZOS)
    card = ImageOps.expand(art, border=(14, 14, 14, 30), fill="#FFFDFA").convert("RGBA")
    card = card.rotate(angle, Image.Resampling.BICUBIC, expand=True)
    canvas = Image.new("RGBA", (card.width + 92, card.height + 92))
    mask = Image.new("L", canvas.size)
    mask.paste(card.getchannel("A"), (47, 60))
    canvas.putalpha(mask.filter(ImageFilter.GaussianBlur(14)).point(lambda v: v * 0.36))
    canvas.alpha_composite(card, (46, 46))
    return canvas


def place(dest, card, x, y):
    dest.paste(card, (round(x - card.width / 2), round(y - card.height / 2)), card)


def spread(item, pics, index, brand):
    """Lay out a single wide canvas. Never re-crop at the swipe boundary."""
    dark = index % 2
    color = PAPER if dark else INK
    accent = "#FFC397" if dark else RUST
    out = Image.new("RGB", (2160, 1350), INK if dark else PAPER)
    y = 0 if dark else 358
    out.paste(
        ImageOps.fit(pics[0], (2160, 992), method=Image.Resampling.LANCZOS), (0, y)
    )
    center = 1176 if dark else 170
    write(
        out,
        (540, center - 96),
        brand if not index else f"0{index}    /    {brand}",
        27,
        900,
        accent,
    )
    write(
        out,
        (540, center + 17),
        item["title"],
        145 if not index else 117,
        920,
        color,
        "italic",
    )
    if item.get("caption"):
        write(out, (540, center + 121), item["caption"], 35, 930, color, "serif")
    cards = pics[1:] or pics
    layouts = {
        1: [(1610, 710, 800, 1020, -5)],
        2: [(1460, 450, 630, 667, 6), (1770, 980, 540, 570, -6)],
        3: [
            (1340, 397, 520, 588, 6),
            (1822, 465, 484, 630, -5),
            (1550, 970, 692, 565, -3),
        ],
    }
    if index == 0:
        layouts[3] = [
            (282, 973, 405, 524, 6),
            (790, 1042, 472, 475, -5),
            (1620, 652, 760, 1020, -4),
        ]
    for source, (x, cy, w, h, turn) in zip(cards, layouts[len(cards)], strict=True):
        place(out, print_layer(source, w, h, turn), x, cy)
    return out


def scene(pics, item, index, card_no, brand, *, daily=False):
    bg = ImageOps.fit(pics[0], (1152, 2010), method=Image.Resampling.LANCZOS)
    bg = Image.blend(bg, Image.new("RGB", bg.size, INK), 0.49)
    if daily:
        # Diffuse the backdrop so portraits remain distinct from the full print.
        bg = bg.filter(ImageFilter.GaussianBlur(14))
        shade = Image.new("L", (1, bg.height))
        shade.putdata(
            [
                round(125 * min(1, max(0, (abs(y - 1005) - 240) / 495)))
                for y in range(bg.height)
            ]
        )
        bg.paste("#061f24", (0, 0, *bg.size), shade.resize(bg.size))
    card = print_layer(pics[card_no], 830, 915, (-4, 4, -2)[card_no % 3])
    overlay = Image.new("RGBA", (1080, 1920))
    write(overlay, (518, 242), brand, 27, 850, PAPER)
    write(overlay, (518, 350), item["title"], 107, 865, PAPER, "italic")
    caption = item.get("caption", "")
    write(overlay, (518, 1540), caption, 47 if daily else 38, 830, PAPER, "serif")
    return bg, card, overlay, (-1 if (index + card_no) % 2 else 1)


def frame(scene, t):
    bg, card, overlay, side = scene
    x = round(36 + side * (t - 0.5) * 66)
    y = round(t * 84)
    im = bg.crop((x, y, x + 1080, y + 1920))
    # A soft landing, followed by a slow independent drift against the landscape.
    enter = max(0, 1 - t * 4) ** 3
    place(
        im,
        card,
        524 + side * (enter * 144 + 22 * math.sin(t * math.pi)),
        978 + enter * 60 - 36 * t,
    )
    im.paste(overlay, (0, 0), overlay)
    return im


def render(folder, book, *, scored_only=False):
    out = folder / "albums"
    if out.resolve() != folder.resolve() / "albums":
        raise ValueError("Invalid album directory")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        if scored_only and "motion" not in book:
            raise ValueError("Scored slideshow plan required")
        staged = encode(
            Path(tmp) / MOVIE, book, chapters(book), None, carousel=not scored_only
        )
        if "motion" in book:
            from .motion import render as score

            scored = score(folder, book, Path(tmp), staged[MOVIE])
            if scored_only:
                staged = scored
            else:
                staged.update(scored)
        return {name: path.replace(out / name) for name, path in staged.items()}


def encode(movie, book, acts, frames, *, carousel=True):
    import imageio_ffmpeg

    root = Path(book["root"]).resolve()
    brand = book.get("author") or book.get("subtitle") or "PHOTO JOURNAL"
    if not isinstance(brand, str) or len(brand) > 90 or not brand.isprintable():
        raise ValueError("Invalid album credit")
    result = {}
    out = movie.parent
    total = sum(len(a["photos"]) for a in acts)
    cursor = 0
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1080x1920",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(movie),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        prev = None
        for i, item in enumerate(acts):
            pics = []
            for name in item["photos"]:
                pic = photo(root, name)
                pic.thumbnail((2600, 2600))
                pics.append(pic)
            if frames is None and carousel:
                canvas = spread(item, pics, i, brand)
                for half in (0, 1):
                    name = f"Carousel {2 * i + half + 1:02}.jpg"
                    path = out / name
                    canvas.crop((1080 * half, 0, 1080 * (half + 1), 1350)).save(
                        path, quality=96, subsampling=0, optimize=True
                    )
                    result[name] = path
            for j in range(len(pics)):
                current = scene(pics, item, i, j, brand, daily=frames is not None)
                hold = (
                    HOLD
                    if frames is None
                    else round((cursor + 1) * frames / total)
                    - round(cursor * frames / total)
                )
                cursor += 1
                for n in range(hold):
                    im = frame(current, n / hold)
                    if prev is not None and n < 14:
                        alpha = (n + 1) / 14
                        im = Image.blend(prev, im, alpha * alpha * (3 - 2 * alpha))
                    proc.stdin.write(im.tobytes())
                prev = im
        proc.stdin.close()
        if proc.wait(timeout=90):
            raise ValueError("Slideshow encoding failed")
    return {**result, MOVIE: movie}
