"""Offline checks for pipeline/fetch.py (Handover section 3.2 and Phase 1)."""
import hashlib
import json
from pathlib import Path

import pytest

from pipeline.fetch import (
    discover_model_urls,
    extract_text,
    robots_allows,
    source_id,
    tier_for,
    verify_snapshot,
    write_snapshot,
)

PLANTED = Path(__file__).parent / "planted_errors"
HUB = "https://www.iu.de/bachelor/x/"
SOURCES = {
    "tiers": {
        1: {"domains": ["www.iu.de"]},
        2: {"domains": ["www.kmk.org"]},
    },
    "blocked": {"domains": ["www.reddit.com"]},
}


# ---- discover_model_urls ----

def _discover():
    html = (PLANTED / "hub_nav_links.html").read_text(encoding="utf-8")
    return discover_model_urls(HUB, html)


def test_discover_keeps_only_direct_children_sorted():
    """Only one-segment children of the hub are kept, absolute, sorted, no query/fragment."""
    kept, _ = _discover()
    assert kept == [
        "https://www.iu.de/bachelor/x/duales-studium/",
        "https://www.iu.de/bachelor/x/fernstudium/",
    ]


@pytest.mark.parametrize("url,reason", [
    ("https://www.iu.de/bachelor/y/fernstudium/", "not_child_of_hub"),
    ("https://www.iu.de/en/bachelor/x/", "not_child_of_hub"),
    ("https://www.iu.de/bachelor/x/fernstudium/kosten/", "not_child_of_hub"),
    ("https://www.facebook.com/iu", "other_host"),
    ("https://www.iu.de/bachelor/x/", "hub_itself"),
])
def test_discover_drops_with_reason(url, reason):
    """Each wrong link is dropped with the right reason."""
    _, dropped = _discover()
    assert (url, reason) in dropped


def test_discover_ignores_anchors_mailto_tel_js():
    """Non-http links appear in neither list."""
    kept, dropped = _discover()
    seen = kept + [u for u, _ in dropped]
    assert not any(u.startswith(("#", "mailto:", "tel:", "javascript:")) for u in seen)
    assert len(dropped) == 5


def test_discover_removes_duplicates():
    """The same link twice (one with a fragment) is kept once."""
    html = '<a href="/bachelor/x/fernstudium/">a</a><a href="/bachelor/x/fernstudium/#p">b</a>'
    kept, _ = discover_model_urls(HUB, html)
    assert kept == ["https://www.iu.de/bachelor/x/fernstudium/"]


def test_discover_requires_trailing_slash():
    """A child path without a trailing slash is not a model page."""
    kept, _ = discover_model_urls(HUB, '<a href="/bachelor/x/fernstudium">a</a>')
    assert kept == []


# ---- source_id ----

def test_source_id_shape():
    """Id starts with src_ and uses only a-z, 0-9, _ and -."""
    sid = source_id("https://www.iu.de/bachelor/x/fernstudium/")
    assert sid.startswith("src_")
    assert set(sid) <= set("abcdefghijklmnopqrstuvwxyz0123456789_-")


def test_source_id_is_deterministic_and_unique():
    """Same URL gives the same id; different URLs give different ids."""
    a = "https://www.iu.de/bachelor/x/fernstudium/"
    b = "https://www.iu.de/bachelor/x/duales-studium/"
    assert source_id(a) == source_id(a)
    assert source_id(a) != source_id(b)


def test_source_id_ignores_slash_and_fragment():
    """Trailing slash and #fragment do not change the id."""
    base = source_id("https://www.iu.de/bachelor/x/fernstudium/")
    assert source_id("https://www.iu.de/bachelor/x/fernstudium") == base
    assert source_id("https://www.iu.de/bachelor/x/fernstudium/#info") == base


# ---- tier_for ----

def test_tier_exact_host_match():
    """Listed hosts return their tier number."""
    assert tier_for("https://www.iu.de/bachelor/x/", SOURCES) == 1
    assert tier_for("https://www.kmk.org/a", SOURCES) == 2


def test_tier_blocked_host():
    """A blocked-listed host returns 'blocked'."""
    assert tier_for("https://www.reddit.com/r/a", SOURCES) == "blocked"


@pytest.mark.parametrize("url", [
    "https://iu.de/",
    "https://evil-iu.de/",
    "https://www.iu.de.evil.com/",
    "https://example.com/",
])
def test_tier_unknown_host_is_blocked(url):
    """Unknown or look-alike hosts are blocked (section 3.2)."""
    assert tier_for(url, SOURCES) == "blocked"


# ---- extract_text ----

def _faq_text():
    return extract_text((PLANTED / "faq_jsonld_only.html").read_text(encoding="utf-8"))


def test_extract_includes_visible_text():
    """Visible body text is in the output."""
    assert "Sichtbarer Text" in _faq_text()


def test_extract_excludes_script_and_style():
    """Script code and CSS are not in the output."""
    text = _faq_text()
    assert "var x=1" not in text
    assert "color:red" not in text


def test_extract_appends_faq_jsonld_question_and_answer():
    """FAQ question and answer found only in JSON-LD (@graph) are appended."""
    text = _faq_text()
    assert "Gibt es einen NC?" in text
    assert "Nein, kein NC." in text


def test_extract_faq_jsonld_in_list():
    """JSON-LD given as a top-level list is also read."""
    html = ('<script type="application/ld+json">[{"@type":"FAQPage","mainEntity":'
            '[{"@type":"Question","name":"Q1?","acceptedAnswer":{"text":"A1."}}]}]</script>')
    text = extract_text(html)
    assert "Q1?" in text and "A1." in text


# ---- write_snapshot / verify_snapshot ----

URL = "https://www.iu.de/bachelor/x/fernstudium/"
HTML = "<html><body><p>Hallo Ä</p></body></html>"


def _write(tmp_path, **kw):
    args = dict(fetched_at="2026-12-01T10:00:00Z", tier=1)
    args.update(kw)
    return write_snapshot(tmp_path, URL, HTML, **args)


def test_write_snapshot_files(tmp_path):
    """Writes snapshot.html (exact), text.txt and meta.json in <source_id>/."""
    d = _write(tmp_path)
    assert d == tmp_path / source_id(URL)
    assert (d / "snapshot.html").read_text(encoding="utf-8") == HTML
    assert "Hallo" in (d / "text.txt").read_text(encoding="utf-8")
    assert (d / "meta.json").exists()


def test_write_snapshot_meta(tmp_path):
    """Meta has id, url, fetched_at, tier and a sha256 hash of the html bytes."""
    meta = json.loads((_write(tmp_path) / "meta.json").read_text(encoding="utf-8"))
    assert meta["id"] == source_id(URL)
    assert meta["url"] == URL
    assert meta["fetched_at"] == "2026-12-01T10:00:00Z"
    assert meta["tier"] == 1
    assert meta["hash"] == "sha256:" + hashlib.sha256(HTML.encode("utf-8")).hexdigest()


def test_write_snapshot_merges_extra(tmp_path):
    """Extra keys are merged into meta.json."""
    meta = json.loads((_write(tmp_path, extra={"model": "fernstudium"}) / "meta.json")
                      .read_text(encoding="utf-8"))
    assert meta["model"] == "fernstudium"


def test_verify_known_good(tmp_path):
    """A freshly written snapshot has no problems."""
    assert verify_snapshot(_write(tmp_path)) == []


def _edit_meta(d, **changes):
    p = d / "meta.json"
    meta = json.loads(p.read_text(encoding="utf-8"))
    for k, v in changes.items():
        if v is KeyError:
            meta.pop(k, None)
        else:
            meta[k] = v
    p.write_text(json.dumps(meta), encoding="utf-8")


def test_verify_planted_missing_tier(tmp_path):
    """PLANT: meta without a tier."""
    d = _write(tmp_path)
    _edit_meta(d, tier=KeyError)
    assert verify_snapshot(d)


@pytest.mark.parametrize("empty", [None, ""])
def test_verify_planted_empty_tier(tmp_path, empty):
    """PLANT: tier present but None or empty."""
    d = _write(tmp_path)
    _edit_meta(d, tier=empty)
    assert verify_snapshot(d)


def test_verify_planted_edited_snapshot(tmp_path):
    """PLANT: snapshot.html edited after hashing (hash mismatch)."""
    d = _write(tmp_path)
    (d / "snapshot.html").write_text(HTML + "<!-- edited -->", encoding="utf-8")
    assert verify_snapshot(d)


def test_verify_planted_missing_text(tmp_path):
    """PLANT: text.txt deleted."""
    d = _write(tmp_path)
    (d / "text.txt").unlink()
    assert verify_snapshot(d)


def test_verify_planted_missing_snapshot_and_meta(tmp_path):
    """PLANT: snapshot.html or meta.json deleted."""
    for name in ("snapshot.html", "meta.json"):
        d = _write(tmp_path / name)
        (d / name).unlink()
        assert verify_snapshot(d)


@pytest.mark.parametrize("key", ["url", "fetched_at", "hash"])
def test_verify_planted_missing_meta_key(tmp_path, key):
    """PLANT: meta missing a required key."""
    d = _write(tmp_path)
    _edit_meta(d, **{key: KeyError})
    assert verify_snapshot(d)


@pytest.mark.parametrize("bad", ["yesterday", "01.12.2026", ""])
def test_verify_planted_bad_date(tmp_path, bad):
    """PLANT: fetched_at is not an ISO date."""
    d = _write(tmp_path)
    _edit_meta(d, fetched_at=bad)
    assert verify_snapshot(d)


# ---- robots_allows ----

ROBOTS = "User-agent: *\nDisallow: /*.pdf$\nDisallow: /testingarea/*\n"


def test_robots_allows_normal_page():
    """A normal programme page is allowed."""
    assert robots_allows(ROBOTS, "https://www.iu.de/bachelor/x/")


def test_robots_blocks_pdf_with_end_anchor():
    """'/*.pdf$' blocks a PDF."""
    assert not robots_allows(ROBOTS, "https://www.iu.de/files/a.pdf")


def test_robots_end_anchor_not_over_blocking():
    """'$' means the path must END in .pdf: a .pdf?x or .pdfx path is allowed."""
    assert robots_allows(ROBOTS, "https://www.iu.de/files/a.pdfx")


def test_robots_blocks_wildcard_path():
    """'/testingarea/*' blocks pages below it."""
    assert not robots_allows(ROBOTS, "https://www.iu.de/testingarea/foo")


def test_robots_empty_allows_all():
    """No rules means everything is allowed."""
    assert robots_allows("", "https://www.iu.de/anything/")
