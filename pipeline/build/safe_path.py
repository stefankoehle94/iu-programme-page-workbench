"""One check for every file name built from a slug, page id or source id (audit 2026-12-05,
security): letters, digits, "_" and "-" only, starting with a letter or digit, at most 250
characters (source ids carry the whole URL path). So "../", a slash, a backslash or an empty
name can never point outside its folder."""
import re

_OK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,249}")


def segment(name) -> str:
    """`name` unchanged when it is a safe single path segment; ValueError otherwise."""
    if not isinstance(name, str) or not _OK.fullmatch(name):
        raise ValueError(f"not a valid name for a file path: {name!r}")
    return name
