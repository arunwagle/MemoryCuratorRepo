"""Private, portable index of a trip. Never bundle full originals implicitly."""

import csv
import hashlib
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile

from ..albums.books import photo
from ..discovery.index import read

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Time Capsule</title><style>
body{max-width:60rem;margin:4vw auto;padding:1rem;background:#f6f4ed;color:#193932;font:17px/1.55 system-ui}
h1{font:3rem Georgia}input{font:inherit;padding:.7rem;width:90%}
article{border-top:1px solid #bcc7be;padding:1rem 0;overflow-wrap:anywhere;white-space:pre-line;display:flow-root}
img{width:32%;float:left;margin:0 1rem 1rem 0;border-radius:6px}small{color:#52615b}
</style><h1>Time Capsule</h1><p>Private previews and references. Keep your original files.
Machine tags, sign text and transcripts may contain mistakes.</p>
<input type="search" aria-label="Search memories" placeholder="Search a day, person, place or spoken phrase">
<p id="count"></p><main></main><script>
const records=__RECORDS__, input=document.querySelector('input'), main=document.querySelector('main');
function show(){
 const words=input.value.trim().toLowerCase().split(/\\s+/);
 main.replaceChildren();let n=0;
 for(const r of records){
 const lines=[r.day,r.time,r.file,r.status,r.mood,r.caption,r.people.join(', '),r.place,r.note,r.tags.join(', '),r.text.join(' · '),
 ...r.segments.map(([a,b,t])=>a.toFixed(1)+'s  '+t)].filter(Boolean);
 const content=lines.join('\\n');
 if(!words.every(w=>content.toLowerCase().includes(w)))continue;
 n++;const card=document.createElement('article');
 if(r.preview){const img=document.createElement('img');img.loading='lazy';img.src=r.preview;img.alt='';card.append(img)}
 card.append(document.createTextNode(content));main.append(card);
 }
 document.querySelector('#count').textContent=n+' recordings and photographs';
}
input.oninput=show;show()</script>"""


def table(rows, keys):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(keys)
    for row in rows:
        values = []
        for key in keys:
            value = row.get(key)
            if isinstance(value, list):
                value = " | ".join(value)
            if isinstance(value, str) and value.lstrip().startswith(
                ("=", "+", "-", "@")
            ):
                value = "'" + value
            values.append(value)
        writer.writerow(values)
    return stream.getvalue()


def build(root, folder, report, data, intel):
    edits = read(folder / "memories.json", {})
    if set(edits) - report["sources"].keys():
        raise ValueError("Unknown source in memories.json")
    dest = folder / "Time Capsule.zip"
    rows, checks = [], []
    book = [
        "# Trip memory book",
        "",
        "Private index and previews. Keep the originals. Machine observations and transcripts need verification.",
        "",
    ]
    last = None
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as archive:

        def add(name, content):
            raw = content.encode() if isinstance(content, str) else content
            archive.writestr(name, raw)
            checks.append(f"{hashlib.sha256(raw).hexdigest()}  {name}")

        sources = report["sources"]
        if sources and set(sources) == set(data.get("sources", {})):
            from ..selected_timeline.trip import capture_order

            names = capture_order(data)
        else:
            names = sources
        for i, name in enumerate(names):
            src = sources[name]
            info = intel["sources"].get(name, {})
            video = data.get("sources", {}).get(name, {})
            edit = edits.get(name, {})
            people = edit.get("people", [])
            if not isinstance(people, list) or not all(
                isinstance(x, str) for x in people
            ):
                raise ValueError("Use a list of verified people in memories.json")
            day = video.get("day") or src.get("time", "")[:10] or "Undated"
            row = {
                "file": name,
                "day": day,
                "time": src.get("time"),
                "clock": src.get("source"),
                "sha256": src.get("sha256"),
                "status": src["status"],
                "original": src.get("original"),
                "reason": src.get("reason"),
                "people": people,
                "faces": info.get("max_faces"),
                "people_detected": info.get("max_people"),
                "tags": info.get("tags", []),
                "mood": info.get("scene_mood", ""),
                "text": info.get("text", []),
                "segments": video.get("segments", []),
                "value": src.get("scores", {}).get("time_capsule_purpose"),
            }
            for key in ("caption", "note", "place"):
                row[key] = edit.get(key, "")
                if not isinstance(row[key], str):
                    raise ValueError(f"Invalid {key} in memories.json")  # noqa: TRY004
            rows.append(row)
            if src["status"] != "candidate":
                continue
            frames = video.get("frames", [])
            if frames or src["kind"] == "photo":
                path = (
                    folder
                    / "cache/vision-v1"
                    / max(frames, key=lambda f: f["quality"])["image"]
                    if frames
                    else root / name
                )
                with photo(
                    folder.resolve() if frames else root, path.resolve()
                ) as image:
                    image.thumbnail((480, 360))
                    buf = io.BytesIO()
                    image.convert("RGB").save(buf, "JPEG", quality=80, exif=b"")
                    row["preview"] = f"previews/{i:06}.jpg"
                    add(row["preview"], buf.getvalue())
            if day != last:
                book.extend(["## " + day, ""])
                last = day
            if row.get("preview"):
                book.append(f"![Memory]({row['preview']})")
            # Indented text keeps untrusted filenames, OCR and captions literal.
            for text in [
                name,
                row["caption"],
                row["place"],
                ", ".join(people),
                row["note"],
                "Suggested scenes: " + ", ".join(row["tags"][:3])
                if row["tags"]
                else "",
            ]:
                if text:
                    book.extend(["", *["    " + line for line in text.splitlines()]])
            book.append("")
        for key, fields, group in [
            (
                "time_capsule_manifest",
                "file day time clock status original reason sha256 value",
                rows,
            ),
            (
                "people_index",
                "file day faces people_detected people",
                [r for r in rows if r["faces"] or r["people_detected"] or r["people"]],
            ),
            (
                "place_index",
                "file day place text",
                [r for r in rows if r["place"] or r["text"]],
            ),
            (
                "media_intelligence_manifest",
                "file day tags text mood caption faces people_detected",
                rows,
            ),
        ]:
            add(key + ".csv", table(group, fields.split()))
        payload = json.dumps(rows, ensure_ascii=False)
        add("search_index.json", payload)
        add("index.html", PAGE.replace("__RECORDS__", payload.replace("<", "\\u003c")))
        add("trip_memory_book.md", "\n".join(book))
        add("SHA256SUMS", "\n".join(checks) + "\n")
    with ZipFile(dest) as archive:
        for entry in checks:
            digest, name = entry.split("  ", 1)
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError(f"Damaged archive entry: {name}")
    return dest
