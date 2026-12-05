"""Search volume providers. A provider has `name` and `lookup(keywords) -> {keyword: int | None}`.

No paid source is connected yet (gap, see docs/keyword_loop.md). NoVolumeProvider says so
honestly: every volume is None and the source is "none". apply_volumes refuses invented numbers.
"""
from __future__ import annotations


# kept for docs/keyword_loop.md: the free provider when no paid source is connected
class NoVolumeProvider:
    """Stand-in until a real data source is chosen. Never returns a number."""
    name = "none"

    def lookup(self, keywords: list[str]) -> dict[str, int | None]:
        return {k: None for k in keywords}


def _valid_volume(v) -> bool:
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and v >= 0)


def apply_volumes(candidates: list[dict], provider, only: set[str] | None = None) -> list[dict]:
    """Set volume and volume_source on each candidate. Raises ValueError on any doubtful value.

    Only keywords in `only` (default: all) are asked. A keyword gets volume_source = provider
    name only if the provider really answered it (attribute `answered`, if it has one);
    otherwise None / "none".
    """
    asked = [c["keyword"] for c in candidates if only is None or c["keyword"] in only]
    got = provider.lookup(list(asked)) if asked else {}
    extra, missing = set(got) - set(asked), set(asked) - set(got)
    if extra or missing:
        raise ValueError(f"provider {provider.name!r} answered for other keywords: "
                         f"extra {sorted(extra)}, missing {sorted(missing)}")
    for kw, v in got.items():
        if not _valid_volume(v):
            raise ValueError(f"volume for {kw!r} must be a whole number >= 0 or None, got {v!r}")
        if provider.name == "none" and v is not None:
            raise ValueError(f"provider 'none' returned a number for {kw!r}: invented volume")
    answered = getattr(provider, "answered", set(asked))
    for c in candidates:
        k = c["keyword"]
        if k in got and k in answered:
            c["volume"], c["volume_source"] = got[k], provider.name
        else:                     # not asked, or not really answered: no number kept
            c["volume"], c["volume_source"] = None, "none"
    return candidates
