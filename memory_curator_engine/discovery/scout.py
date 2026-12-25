"""Find possible story arcs across a hike using changes in speech and scenery."""

import re
from collections import defaultdict

# First, middle and final evidence can come from different days.
ARCS = [
    (
        "friendship",
        "Who kept the group going?",
        "Listen for the reply to a check-in.",
        "Start on a question, stay with the group and end on encouragement.",
        ("question", "people", "support"),
    ),
    (
        "effort",
        "Was the climb worth it?",
        "Wait for the first reaction after the climb.",
        "Let walking sounds lead into a wide shot. Save the group reaction for last.",
        ("climb", "view", "celebration"),
    ),
    (
        "water",
        "Following the water",
        "How does the sound of the trail change near water?",
        "Cut from footsteps to running water, then hold a quieter wide view.",
        ("trail", "water", "view"),
    ),
    (
        "perspective",
        "From our boots to the horizon",
        "What was beyond that bend?",
        "Stay close on the approach. Give the widest view the longest hold.",
        ("trail", "climb", "view"),
    ),
    (
        "voices",
        "What changed along the way?",
        "Compare the first check-in with the last.",
        "Let two real voices frame the route. Check the audio before using any dialogue.",
        ("voice", "trail", "voice"),
    ),
]


def signals(m):
    label = m["text"]
    words = m.get("speech", "")
    tags = set()
    for tag, pattern in {
        "trail": "walking|path|hiker|trail|boots|bridge",
        "climb": "climbing|rocky|steep",
        "people": "friends|group|people|hiker",
        "water": "river|waterfall|beach",
        "view": "panoramic|lake|glacier|sunset|canyon",
        "celebration": "cheering|laughing|group selfie",
    }.items():
        if re.search(pattern, label, re.IGNORECASE):
            tags.add(tag)
    if len(words.split()) >= 3:
        tags.add("voice")
    if "?" in words:
        tags.add("question")
    if re.search(
        r"good job|proud|well done|keep going|doing great|you got this|awesome",
        words,
        re.IGNORECASE,
    ):
        tags.add("support")
    if re.search(r"we did it|made it|we.re here|finally", words, re.IGNORECASE):
        tags.add("celebration")
    return tags


def arcs(moments):
    # Dynamic programming keeps the strongest chronological chain for each prefix.
    files = defaultdict(list)
    for mid, m in sorted(moments.items(), key=lambda x: (x[1]["file"], x[1]["start"])):
        files[m["file"]].append((mid, signals(m)))
    for theme, title, hook, why, roles in ARCS:
        paths = {0: (0, [])}
        for group in files.values():
            for j in reversed(range(len(roles))):
                if j not in paths:
                    continue
                score, beats = paths[j]
                for mid, tags in group:
                    if roles[j] not in tags:
                        continue
                    m = moments[mid]
                    value = (
                        score
                        + m["frame"]["quality"]
                        + m["checked"]
                        + 0.15 * ("voice" in tags)
                    )
                    if value > paths.get(j + 1, (-1, []))[0]:
                        paths[j + 1] = value, beats + [[mid, f"Look for {roles[j]}"]]
        if len(roles) in paths:
            yield {
                "theme": theme,
                "title": title,
                "hook": hook,
                "why": why,
                "beats": paths[len(roles)][1],
            }
