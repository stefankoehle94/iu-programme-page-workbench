"""Search volume providers. A provider has `name` and `lookup(keywords) -> {keyword: int | None}`.

No paid source is connected yet (gap, see docs/keyword_loop.md). NoVolumeProvider says so
honestly: every volume is None and the source is "none". apply_volumes refuses invented numbers.
"""
from __future__ import annotations


class NoVolumeProvider:
    """Stand-in until a real data source is chosen. Never returns a number."""
    name = "none"

    def lookup(self, keywords: list[str]) -> dict[str, int | None]:
        return {k: None for k in keywords}


def _valid_volume(v) -> bool:
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and v >= 0)


def apply_volumes(candidates: list[dict], provider) -> list[dict]:
    """Set volume and volume_source on each candidate. Raises ValueError on any doubtful value."""
    asked = [c["keyword"] for c in candidates]
    got = provider.lookup(list(asked))
    extra, missing = set(got) - set(asked), set(asked) - set(got)
    if extra or missing:
        raise ValueError(f"provider {provider.name!r} answered for other keywords: "
                         f"extra {sorted(extra)}, missing {sorted(missing)}")
    for kw, v in got.items():
        if not _valid_volume(v):
            raise ValueError(f"volume for {kw!r} must be a whole number >= 0 or None, got {v!r}")
        if provider.name == "none" and v is not None:
            raise ValueError(f"provider 'none' returned a number for {kw!r}: invented volume")
    for c in candidates:
        c["volume"], c["volume_source"] = got[c["keyword"]], provider.name
    return candidates
