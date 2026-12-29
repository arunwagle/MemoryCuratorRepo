"""Conservative English request routing. The skill can normalize other phrasing."""

import re

ALBUM_FILES = {"short": "Highlights.pdf", "complete": "Complete.pdf"}

PRODUCTS = {
    "slideshows": r"slide\s*shows?|floating photos?",
    "albums": r"albums?|photo\s*books?",
    "timeline": r"timeline|chronological (?:movie|video)",
    "documentary": r"documentar(?:y|ies)",
    "capsule": r"time capsule|searchable archive",
    "reels": r"reels?|(?:instagram|insta|ig) videos?",
}


def resolve(request):
    if not isinstance(request, str) or not 0 < len(request) <= 512:
        raise ValueError("invalid_request")
    text = " ".join(request.casefold().split()).strip(" .!?")
    if re.search(r"\b(no|not|without|except|skip|exclude|never|don't|avoid)\b", text):
        raise ValueError("use_positive_product_scope")
    hits = [
        (name, m)
        for name, pattern in PRODUCTS.items()
        if (m := re.search(r"\b(?:" + pattern + r")\b", text))
    ]
    if len(hits) != 1:
        raise ValueError("request_one_product_at_a_time")
    product, match = hits[0]
    if product == "albums":
        if re.search(r"\b(carousel|insta|instagram|social)\b", text):
            raise ValueError("specify_album_format")
        edition = "complete" if re.search(r"\b(complete|full|all)\b", text) else "short"
        return {"product": product, "edition": edition}
    if product == "reels":
        tail = text[match.end() :].strip()
        before = text[: match.start()]
        # Read format modifiers outside the subject so "reel of landscapes" stays intact.
        formats = {
            "portrait": "portrait",
            "vertical": "portrait",
            "landscape": "landscape",
            "horizontal": "landscape",
        }
        modifier = r"\b(portrait|vertical|landscape|horizontal)\b(?: mode)?"
        directions = {formats[m] for m in re.findall(modifier, before)}
        before = re.sub(modifier + r"\s*", "", before)
        suffix = re.search(r"\bin " + modifier + r"$", tail)
        if suffix:
            directions.add(formats[suffix[1]])
            tail = tail[: suffix.start()].rstrip()
        if len(directions) > 1:
            raise ValueError("conflicting_reel_orientation")
        subject = re.match(
            r"(?:of|about|with|showing|featuring|for|highlighting|focused on)\s+(.+)",
            tail,
        )
        if tail == "for instagram":
            subject = None
        prefix = re.sub(
            r"^(?:(?:can|could|would|will|you|please|make|create|build|give|show|me|my|a|an|one|only|just|short|instagram|insta|ig|single|vertical|the|our)\s+)+",
            "",
            before,
        )
        if subject or (prefix and tail in ("", "please", "only", "for instagram")):
            topic = re.sub(
                r"^(?:all\s+)?(?:the\s+)?",
                "",
                subject[1] if subject else prefix.strip(),
            )
            topic = re.sub(
                r"\s+(?:we did|from (?:the|our) trip|during (?:the|our) trip|on (?:the|our) trip|across all days)\b.*$",
                "",
                topic,
            )
            if not topic or len(topic) > 160 or not any(c.isalpha() for c in topic):
                raise ValueError("invalid_scenario")
            route = {"product": product, "topic": topic}
            if directions:
                route["orientation"] = directions.pop()
            return route
        if tail and tail not in ("only", "please", "for instagram"):
            raise ValueError("specify_reel_subject")
        if not match[0].endswith("s"):
            return {"product": product, "reel": 1}
    return {"product": product}
