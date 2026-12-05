"""The Workbench's design-system parts (docs/workbench_design_system.md §2, rules R1–R10).

Only these parts draw status: one short word in one of 4 kinds (R5), never an icon or a
colour alone. CSS for the kinds lives in app/theme.py RULES and uses IU tokens only.
"""
from __future__ import annotations

from html import escape

KINDS = ("needs", "done", "progress", "neutral")

# check status -> (tag kind, word). "Not run" is neutral, never green (a missing input is
# never a pass). "note" = a score below target that doesn't block.
CHECK_TAG = {"fail": ("needs", "Failed"), "not_run": ("neutral", "Not run"),
             "note": ("neutral", "Score note"), "pass": ("done", "Passed")}


def check_tag(status: str) -> tuple[str, str]:
    return CHECK_TAG.get(status, ("neutral", str(status or "Unknown").replace("_", " ").capitalize()))


def tag_html(kind: str, word: str) -> str:
    if kind not in KINDS:
        raise ValueError(f"unknown tag kind {kind!r}; use one of {KINDS}")
    return f"<span class='wb-tag wb-tag-{kind}'>{escape(str(word))}</span>"  # html-safe: kind is checked against KINDS above


def check_tag_html(status: str) -> str:
    return tag_html(*check_tag(status))


# page status (app/pages_index.STATUS words) -> tag. Open items always win: a released page
# that still waits for the user is "Needs you", never green.
PAGE_TAG = {"no page yet": ("neutral", "No page yet"), "released": ("done", "Released"),
            "published (local)": ("done", "Published (local)"),
            "held back": ("needs", "Held back"), "status unknown": ("needs", "Status unknown")}


def page_tag(status: str, open_items: int = 0, log_broken: bool = False) -> tuple[str, str]:
    """A log we can't read is a missing input: never green. Open items turn a done or
    neutral status into "Needs you"; a needs status (held back) keeps its own word."""
    if log_broken:
        return ("needs", "Log can't be read")
    tag = PAGE_TAG.get(status, ("needs", str(status or "Status unknown").capitalize()))
    return ("needs", "Needs you") if open_items and tag[0] != "needs" else tag


def page_tag_html(status: str, open_items: int = 0, log_broken: bool = False) -> str:
    return tag_html(*page_tag(status, open_items, log_broken))
