"""Portable local review board. No remote scripts, fonts, or media."""

from html import escape


def board(trip, root, knowledge, result, account):
    sources = knowledge["sources"]
    frames = sum(len(s["frames"]) for s in sources.values())
    seconds = sum(s["duration"] for s in sources.values())
    rows = [
        f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>{escape(trip)} • Story desk</title>
<style>
body{{max-width:1040px;margin:auto;padding:4vw;background:#f6f4ed;color:#162f29;font:16px/1.5 system-ui}}
h1,h2{{font: bold clamp(30px,4vw,52px)/1.1 Georgia;margin:14px 0}}h2{{font-size:31px}}
header,article{{padding:24px 0;border-top:1px solid #abc0b6}}small,b{{color:#99602f}}
section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:14px}}
a{{display:block;color:inherit;background:white;padding:12px;border-radius:9px;text-decoration:none}}
a:hover{{outline:2px solid #99602f}}img{{width:100%;aspect-ratio:16/9;object-fit:contain;background:#152e29}}
nav{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:8px;margin-bottom:24px}}
nav a{{font-weight:600;font-size:14px}}nav b{{padding-right:6px}}article:target{{border-top:3px solid #99602f}}
summary{{cursor:pointer}}details{{margin:12px 0}}p{{max-width:75ch}}h3{{margin:6px 0}}
</style><header><b>{escape(account)} / STORY REVIEW</b><h1>{escape(trip)}</h1>
{len(sources)} unique clips · {seconds / 3600:.2f} hours · {frames} sampled frames
<p>Open a card to play the original excerpt. Still images are nearby samples.
Times are source seconds. Scores measure evidence and visual variety. Check speech and inferred scenes before editing.</p></header>"""
    ]
    rows.append('<nav aria-label="Story index">')
    for i, pitch in enumerate(result["ranked"], 1):
        rows.append(f'<a href="#story-{i}"><b>{i:02}</b>{escape(pitch["title"])}</a>')
    rows.append("</nav>")
    for i, p in enumerate(result["ranked"], 1):
        rows.append(f"""<article id="story-{i}"><b>{i:02} / {escape(p["theme"])} · {p["score"]} pts · {p["seconds"]}s of selected footage</b>
<h2>{escape(p["title"])}</h2><h3>{escape(p["hook"])}</h3><p>{escape(p["why"])}</p>
<details><summary>{escape(p["origin"])} · Score details</summary>
{escape(" · ".join(f"{k} {v}" for k, v in p["scores"].items()))} · reuse penalty {p["penalty"]}</details><section>""")
        for j, (mid, direction) in enumerate(p["beats"]):
            m = knowledge["moments"][mid]
            label = "Checked" if m["checked"] else "Machine suggestion"
            role = (
                "Open" if not j else "Payoff" if j == len(p["beats"]) - 1 else "Build"
            )
            link = (root / m["file"]).as_uri()
            rows.append(f"""<a href="{escape(link)}#t={m["start"]:.3f},{m["end"]:.3f}" target="_blank" rel="noopener">
<img loading="lazy" src="cache/vision-v1/{m["frame"]["image"]}" alt="{escape(m["text"])}">
<small>{role} · {escape(m["day"])}</small><h3>{escape(direction)}</h3>
{escape(m["text"])}<p>{escape(m.get("speech", ""))}</p>
<small>{label} · {escape(m["file"])} · {m["start"]:.1f}–{m["end"]:.1f}s</small></a>""")
        rows.append('</section><p><a href="#">↑ Back to stories</a></p></article>')
    if not result["ranked"]:
        rows.append(
            "No eligible pitches. Add more evidence or review previously reserved material."
        )
    rows.append(
        "<details><summary>Possible spoken day markers · check or correct in settings</summary>"
    )
    for marker in knowledge["possible_announcements"]:
        rows.append(
            f"<p>{escape(marker['file'])} · {marker['start']}s · {escape(marker['text'])}</p>"
        )
    rows.append("</details>")
    return "\n".join(rows)
