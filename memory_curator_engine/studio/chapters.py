"""Pure catalog transforms shared by the compiler and isolated image critic."""


def relabel(original, review):
    """Allow only day relabeling and whole-source exclusions, bound to original evidence."""
    if (
        original["product"] not in ("reels", "timeline", "documentary")
        or not isinstance(review, dict)
        or set(review) != {"catalog", "editor", "basis", "days"}
        or review["catalog"] != original["revision"]
        or any(
            type(review[k]) is not str or not 1 <= len(review[k].strip()) <= 512
            for k in ("editor", "basis")
        )
        or not isinstance(review["days"], dict)
    ):
        raise ValueError("invalid_chapters")
    labels = review["days"]
    if (
        set(labels) != {m["key"] for m in original["moments"].values()}
        or any(
            v is not None and (type(v) is not int or not 1 <= v <= 366)
            for v in labels.values()
        )
        or not any(labels.values())
    ):
        raise ValueError("invalid_chapters")
    data = {k: v for k, v in original.items() if k != "revision"}
    data["moments"] = {
        key: {**m, "day": f"Day {labels[m['key']]}"}
        for key, m in original["moments"].items()
        if labels[m["key"]] is not None
    }
    return data
