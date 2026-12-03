"""The fact record (docs/fact_model.md §1, Phase B approved 2026-12-03).

A fact is one clear statement + one source + where it is used. validate_fact adds these keys to
every fact that passed the gates; today's flat keys (value, quote, url, ...) stay unchanged:
  statement  the sentence the page may use. IU fact: the value. External fact: the value with
             the publisher and date named inside the sentence (the user, Q1: no list, no
             footnotes).
  source     {url, publisher, title, retrieved_at, data_as_of, licence, quote}
  used_in    overview sections that show the field, read from config/build.yaml (the page
             builder's blueprint, so both always agree)
  owner      the page role the fact was read from
A field marked `needs_data_as_of` in config/fact_fields.yaml (statistics: pay, demand, future
of an occupation) needs the date its data stands for ("Stand ...") on its page; without it the
fact is rejected. Other facts use the day the page was read.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
BUILD_PATH = ROOT / "config" / "build.yaml"
BRIEF_PUBLISHER = {"publisher": "IU Internationale Hochschule (Programm-Brief)",
                   "licence": "IU-eigene Angaben"}
OWNERS = {"hub", "model", "variant", "iu_wide", "independent", "brief"}

_MONTH = ("Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember")
_STAND = re.compile(r"\b(?:daten)?stand\b\s*:?\s*(?:vom\s+|am\s+)?("
                    r"\d{1,2}\.\s?\d{1,2}\.\s?\d{4}"
                    r"|\d{1,2}/\d{4}"
                    rf"|(?:{_MONTH})\s+\d{{4}}"
                    r"|(?:19|20)\d{2})\b", re.IGNORECASE)


@lru_cache(maxsize=1)
def _sections_cached() -> tuple:
    cfg = yaml.safe_load(BUILD_PATH.read_text(encoding="utf-8")) or {}
    return tuple((s.get("key"), tuple(s.get("fields") or [])) for s in cfg.get("sections") or [])


def _sections() -> list[dict]:
    return [{"key": k, "fields": list(f)} for k, f in _sections_cached()]


def used_in_for(field_key: str, sections: list[dict] | None = None) -> list[str]:
    """The overview sections whose fields list this field, in page order."""
    sections = _sections() if sections is None else sections
    return [s["key"] for s in sections if field_key in (s.get("fields") or [])]


def data_as_of(text: str) -> str | None:
    """The date a page says its data stands for ("Stand: März 2025"); None if it says none."""
    m = _STAND.search(text or "")
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else None


NEAR = 400   # characters around the quote searched for its "Stand" date


def near_quote(page_text: str, quote: str, width: int = NEAR) -> str:
    """The page text around the quote (whitespace-normalised); "" if the quote is not there."""
    text, q = " ".join((page_text or "").split()), " ".join((quote or "").split())
    i = text.find(q) if q else -1
    return "" if i < 0 else text[max(0, i - width): i + len(q) + width]


def publisher_for(url: str, sources_cfg: dict) -> dict | None:
    """{publisher, licence} for a source URL from config/sources.yaml `publishers`."""
    brief = sources_cfg.get("brief_sources") or {"scheme": "brief"}
    if urlsplit(url).scheme == brief.get("scheme"):
        return dict(BRIEF_PUBLISHER)
    entry = (sources_cfg.get("publishers") or {}).get(urlsplit(url).netloc.lower()) or {}
    if entry.get("publisher") and entry.get("licence"):
        return {"publisher": entry["publisher"], "licence": entry["licence"]}
    return None


def page_role(meta: dict) -> str:
    """The page role for owner_pages: hub, model, variant, iu_wide, independent, brief, or
    "other" for a snapshot without a known role (fetch always sets one; "other" is not ranked
    and not refused by the owner rule, the other gates still apply)."""
    role = meta.get("role")
    return role if role in OWNERS else "other"


def owner_of(meta: dict) -> str:
    return page_role(meta)


def record_fields(fact: dict, meta: dict, page_text: str, sources_cfg: dict,
                  title: str = "", sections: list[dict] | None = None,
                  field: dict | None = None, rule: dict | None = None,
                  page_html: str = "") -> tuple[dict, list[str]]:
    """(fact with statement/source/used_in/owner, problems). Problems mean: reject the fact."""
    url = fact.get("url") or meta.get("url") or ""
    retrieved = meta.get("fetched_at") or ""
    external = fact.get("authority") == "external"
    pub = publisher_for(url, sources_cfg)
    problems = []
    if pub is None:
        if external:       # sources.yaml: an external host without an entry proves nothing
            problems.append(f"publisher: no publisher and licence listed for "
                            f"{urlsplit(url).netloc or url!r} in config/sources.yaml publishers")
        pub = {"publisher": urlsplit(url).netloc or url, "licence": "not listed"}
    stat = bool((field or {}).get("needs_data_as_of"))
    # the "Stand" date must stand next to the quote, not in a footer or another table; a source
    # rule may instead name where its page states the data date (e.g. "Datenstand: Entgeltatlas
    # 2025" in the footer, or the IAB study the page links), verified by hand 2026-12-03
    if rule and rule.get("data_as_of_pattern"):
        where = page_html if rule.get("data_as_of_in") == "html" else page_text
        m = re.search(rule["data_as_of_pattern"], where or "")
        as_of = m.group(1) if m else None
    else:
        as_of = data_as_of(near_quote(page_text, fact.get("quote") or "")) \
            if external or stat else None
    if as_of is None and stat:
        problems.append("data_as_of: this statistic needs the date its data stands for "
                        "(\"Stand ...\") next to the quote on the source page; none found")
    if as_of is None and not external:
        as_of = retrieved[:10] or None   # IU's offer: as of the day it was read
    value = fact.get("value") or ""
    job = meta.get("job")
    head = f"{job}: " if job and job.lower() not in value.lower() else ""
    note = (field or {}).get("statement_note")
    if external:           # Q1: publisher (and date, if the page gives one) inside the sentence
        statement = (f"{head}{value} (laut {pub['publisher']}"
                     + (f", Stand {as_of}" if as_of else "") + (f"; {note}" if note else "") + ")")
    else:
        statement = value
    out = {**fact,
           "statement": statement,
           "source": {"url": url, "publisher": pub["publisher"], "title": title,
                      "retrieved_at": retrieved, "data_as_of": as_of,
                      "licence": pub["licence"], "quote": fact.get("quote"),
                      **({"about_job": job} if job else {})},
           "used_in": used_in_for(fact.get("field", ""), sections),
           "owner": owner_of(meta)}
    return out, problems
