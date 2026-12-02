# PLANTS: a TL;DR with 6 lines (the limit is 5).
# Must fail check_rationale (status "fail", an issue about the TL;DR length).
KIND = "mutate"
ISSUE = "tldr"


def plant(rationale, ctx):
    rationale["tldr"] = (list(rationale["tldr"]) + ["Another plain line."] * 6)[:6]
    assert len(rationale["tldr"]) == 6
    return rationale
