"""Private review assets and handoff between skill stages."""

from pathlib import Path

from .discovery.index import fingerprint, read, save


def contact_sheets(folder, root, photos, data):
    """Tie every visual preview to its source or exact moment ID."""
    from PIL import Image, ImageDraw

    from .albums.books import photo

    dest = folder / "contact-sheets"
    dest.mkdir(exist_ok=True)
    references = {}
    for section, items in [
        ("photos", [(p.relative_to(root).as_posix(), p) for p in photos]),
        (
            "clips",
            [
                (mid, folder / "cache/vision-v1" / m["frame"]["image"])
                for mid, m in data.get("moments", {}).items()
            ],
        ),
    ]:
        for page in range(0, len(items), 30):
            name = f"{section}-{page // 30 + 1:04}.jpg"
            batch = items[page : page + 30]
            sheet = Image.new("RGB", (1100, 180 * ((len(batch) + 4) // 5)), "#152626")
            pen = ImageDraw.Draw(sheet)
            for i, (key, path) in enumerate(batch):
                x, y = 220 * (i % 5), 180 * (i // 5)
                with photo(
                    root if section == "photos" else folder.resolve(), str(path)
                ) as im:
                    im.thumbnail((216, 152))
                    sheet.paste(
                        im, (x + (220 - im.width) // 2, y + (152 - im.height) // 2)
                    )
                number = f"{section[0]}{page + i + 1:05}"
                pen.text((x + 6, y + 154), number, fill="white")
                references[number] = {"sheet": name, "id": key}
            sheet.save(dest / name, quality=87)
    save(dest / "index.json", references)


def signature(folder):
    # Include editorial decisions and source bindings, excluding render caches.
    paths = [
        folder / name
        for name in (
            "timeline.json",
            "albums/book.json",
            "knowledge.json",
            "stories.json",
            "documentaries.json",
            "settings.json",
        )
    ]
    paths.extend(sorted(folder.glob("reels/*/edit.json")))
    return {
        p.relative_to(folder).as_posix(): fingerprint(p) for p in paths if p.is_file()
    }


def record_review(folder, output):
    files = {}
    for name, path in output.items():
        if not path.stat().st_size:
            raise ValueError(f"Empty render {path}")
        files[name] = {
            "path": path.relative_to(folder).as_posix(),
            "sha256": fingerprint(path),
        }
        if path.suffix == ".mp4":
            scan = read(path.parent / "sanitation/scan.json")
            files[name].update(
                flags=len(scan["findings"]),
                priority=scan["priority"],
                review=str(path.parent / "sanitation/review.html"),
            )
    review = {"files": files, "plans": signature(folder)}
    save(folder / "review-draft.json", review)
    print("Inspect before delivery", folder / "review-draft.json")


def reviewed_files(folder):
    draft = read(folder / "review-draft.json")
    if not draft or not draft["files"] or draft["plans"] != signature(folder):
        raise ValueError("Missing or changed draft. Run the review stage again.")
    result = {}
    for name, item in draft["files"].items():
        path = (folder / item["path"]).resolve()
        if (
            Path(name).name != name
            or not path.is_relative_to(folder.resolve())
            or path.suffix not in {".pdf", ".mp4"}
            or path.suffix != Path(name).suffix
            or fingerprint(path) != item["sha256"]
        ):
            raise ValueError(f"Invalid or changed draft {name}. Re-render and review.")
        result[name] = path
    return result
