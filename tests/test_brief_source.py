"""Offline checks written BEFORE the code (2026-12-02): a programme brief becomes a source
snapshot (src_brief-<slug>) and rule-made fact proposals. New module: pipeline/brief_source.py.
Planted errors: tests/planted_errors/brief_*.py. Only tmp_path is used (nothing in data/).
"""
import importlib
import json
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline import facts, fetch
from pipeline.facts import build_fact_file, load_fields, validate_fact
from pipeline.fetch import tier_for, verify_snapshot, write_snapshot

PLANTED = Path(__file__).parent / "planted_errors"
ROLES = ["IU Produktmanagement", "IU Studiengangsleitung", "IU Marketing", "IU Studienberatung"]
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []},
       "independent_fields": {}, "brief_sources": {"scheme": "brief", "tier": 1}}
SID = "src_brief-x"

GOOD = {"programme": "x", "name": "X", "degree": "B.Sc.",
        "provided_by": "IU Studiengangsleitung", "provided_at": "2026-11-30",
        "fields": {
            "price": [{"model": "Fernstudium Vollzeit",
                       "text": "Im Fernstudium Vollzeit kostet das Studium 399 € im Monat."}],
            "duration": [{"model": None, "text": "Das Studium dauert 36 Monate."}]}}


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def bs():
    return importlib.import_module("pipeline.brief_source")


def put(tmp_path, brief, slug="x"):
    b, s = tmp_path / "briefs", tmp_path / "sources"
    b.mkdir(exist_ok=True)
    s.mkdir(exist_ok=True)
    (b / f"{slug}.yaml").write_text(yaml.safe_dump(brief, allow_unicode=True, sort_keys=False),
                                    encoding="utf-8")
    return b, s


def meta_of(s, sid=SID):
    return json.loads((s / sid / "meta.json").read_text(encoding="utf-8"))


@pytest.fixture
def fields():
    return load_fields()


# ---------------- known good ----------------

def test_good_brief_snapshot_and_meta(tmp_path):
    b, s = put(tmp_path, GOOD)
    sid, problems = bs().snapshot_brief("x", b, s, ROLES)
    assert (sid, problems) == (SID, [])
    assert verify_snapshot(s / SID) == []
    m = meta_of(s)
    assert m["url"] == "brief://brief-x" and m["tier"] == 1
    assert m["fetched_at"] == "2026-11-30T00:00:00Z"
    assert (m["role"], m["programme"]) == ("brief", "x")
    assert m["provided_by"] == "IU Studiengangsleitung" and m["provided_at"] == "2026-11-30"
    assert m["brief_file"] == "data/briefs/x.yaml"
    html = (s / SID / "snapshot.html").read_text(encoding="utf-8")
    assert html.count("<p ") == 2                              # one paragraph per sentence
    assert html.index("399 €") < html.index("36 Monate")       # file order


def test_good_brief_facts_pass_the_gates(tmp_path, fields):
    b, s = put(tmp_path, GOOD)
    sid, _ = bs().snapshot_brief("x", b, s, ROLES)
    raws = bs().brief_raws("x", b, sid)
    assert len(raws) == 2
    assert raws[0] == {"field": "price", "model": "Fernstudium Vollzeit", "source_id": SID,
                       "value": GOOD["fields"]["price"][0]["text"],
                       "quote": GOOD["fields"]["price"][0]["text"], "proposed_by": "rule:brief"}
    assert raws[1]["field"] == "duration" and raws[1]["model"] is None
    got = {}
    for r in raws:
        fact, problems = validate_fact(r, fields, s, CFG, "x")
        assert problems == [], problems
        assert fact["tier"] == 1 and fact["authority"] == "iu"
        assert fact["page_kind"] == "programme" and fact["proposed_by"] == "rule:brief"
        got[fact["field"]] = fact
    assert got["price"]["evidence"]["price_kind"] == "regular"


def test_no_brief_file_is_not_an_error(tmp_path):
    b, s = tmp_path / "briefs", tmp_path / "sources"
    b.mkdir()
    s.mkdir()
    assert bs().snapshot_brief("x", b, s, ROLES) == (None, [])
    assert list(s.iterdir()) == []


# ---------------- planted errors ----------------

def test_external_field_is_proposed_but_rejected(tmp_path, fields):
    b, s = put(tmp_path, planted("brief_external_field")["BRIEF"])
    sid, problems = bs().snapshot_brief("x", b, s, ROLES)
    assert sid == SID and problems == []
    raws = bs().brief_raws("x", b, sid)
    assert [r["field"] for r in raws] == ["state_recognition"]
    fact, probs = validate_fact(raws[0], fields, s, CFG, "x")
    assert fact is None and any("authority" in p for p in probs)


@pytest.mark.parametrize("name", ["brief_missing_provided_by", "brief_missing_provided_at",
                                  "brief_personal_name", "brief_programme_mismatch"])
def test_refused_briefs_write_nothing(tmp_path, name):
    b, s = put(tmp_path, planted(name)["BRIEF"])
    sid, problems = bs().snapshot_brief("x", b, s, ROLES)
    assert sid is None and problems
    assert list(s.iterdir()) == []


def test_brief_without_any_sentence_is_refused(tmp_path):
    b, s = put(tmp_path, {**GOOD, "fields": {"duration": [{"model": None, "text": "  "}]}})
    sid, problems = bs().snapshot_brief("x", b, s, ROLES)
    assert sid is None and problems and list(s.iterdir()) == []


def test_default_roles_come_from_config(tmp_path):
    b, s = put(tmp_path, planted("brief_personal_name")["BRIEF"])
    assert bs().snapshot_brief("x", b, s)[0] is None          # roles=None -> config/briefs.yaml
    (tmp_path / "ok").mkdir()
    b2, s2 = put(tmp_path / "ok", GOOD)
    assert bs().snapshot_brief("x", b2, s2)[0] == SID


def test_brief_scheme_not_allowlisted(tmp_path, fields):
    cfg = planted("brief_scheme_not_allowlisted")["CFG"]
    assert tier_for("brief://brief-x", cfg) == "blocked"
    assert tier_for("brief://brief-x", CFG) == 1
    b, s = put(tmp_path, GOOD)
    sid, _ = bs().snapshot_brief("x", b, s, ROLES)
    fact, probs = validate_fact(bs().brief_raws("x", b, sid)[1], fields, s, cfg, "x")
    assert fact is None and any("authority" in p for p in probs)


def test_marketing_sentence_rejected(tmp_path, fields):
    b, s = put(tmp_path, planted("brief_marketing_sentence")["BRIEF"])
    sid, _ = bs().snapshot_brief("x", b, s, ROLES)
    fact, probs = validate_fact(bs().brief_raws("x", b, sid)[0], fields, s, CFG, "x")
    assert fact is None and any("marketing" in p for p in probs)


# ---------------- stability, images, gaps, conflict, wiring ----------------

def test_same_brief_same_snapshot_changed_sentence_new_hash(tmp_path):
    b, s = put(tmp_path, GOOD)
    bs().snapshot_brief("x", b, s, ROLES)
    first = meta_of(s)
    bs().snapshot_brief("x", b, s, ROLES)
    assert meta_of(s) == first                                # same hash, same fetched_at
    changed = json.loads(json.dumps(GOOD))
    changed["fields"]["duration"][0]["text"] = "Das Studium dauert 42 Monate."
    put(tmp_path, changed)
    bs().snapshot_brief("x", b, s, ROLES)
    assert meta_of(s)["hash"] != first["hash"]


def test_images_block_is_never_a_source(tmp_path):
    brief = {**GOOD, "images": {"mode": "upload", "files": [
        {"slot": "hero", "file": "data/briefs/x/a.jpg", "source": "IU 2026",
         "alt": "Studierende in der Bibliothek", "rights": "IU", "ai_generated": False}]}}
    b, s = put(tmp_path, brief)
    sid, _ = bs().snapshot_brief("x", b, s, ROLES)
    for name in ("snapshot.html", "text.txt"):
        assert "Bibliothek" not in (s / sid / name).read_text(encoding="utf-8")
    assert len(bs().brief_raws("x", b, sid)) == 2
    assert all("Bibliothek" not in r["value"] for r in bs().brief_raws("x", b, sid))


def test_brief_only_programme_every_field_fact_or_gap(tmp_path, fields):
    b, s = put(tmp_path, GOOD)
    sid, _ = bs().snapshot_brief("x", b, s, ROLES)
    doc = build_fact_file("x", bs().brief_raws("x", b, sid), fields, s, CFG)
    have = {f["field"] for f in doc["facts"]}
    gap = {g["field"] for g in doc["gaps"]}
    assert {"price", "duration"} <= have
    assert have | gap == {f["key"] for f in fields}
    assert not have & gap


def test_conflict_with_iu_page_lists_both_ids(tmp_path, fields):
    b, s = put(tmp_path, GOOD)
    sid, _ = bs().snapshot_brief("x", b, s, ROLES)
    write_snapshot(s, "https://www.iu.de/bachelor/x/",
                   "<html><body><p>Das Studium dauert 48 Monate.</p></body></html>",
                   "2026-12-01T10:00:00Z", 1, {"programme": "x", "role": "model"})  # owner_pages
    page = {"field": "duration", "model": None, "source_id": "src_iu-de_bachelor_x",
            "value": "Das Studium dauert 48 Monate.", "quote": "Das Studium dauert 48 Monate."}
    doc = build_fact_file("x", [page] + bs().brief_raws("x", b, sid), fields, s, CFG)
    dur = [c for c in doc["conflicts"] if c["field"] == "duration"]
    assert len(dur) == 1 and len(dur[0]["fact_ids"]) == 2
    ids = {f["source_id"]: f["id"] for f in doc["facts"] if f["field"] == "duration"}
    assert set(dur[0]["fact_ids"]) == set(ids.values()) and set(ids) == {SID, "src_iu-de_bachelor_x"}


def test_sources_for_lists_brief_and_llm_skips_it(tmp_path, monkeypatch, fields):
    from pipeline import run
    b, s = put(tmp_path, GOOD)
    bs().snapshot_brief("x", b, s, ROLES)
    monkeypatch.setattr(run, "SOURCES_DIR", s)
    assert SID in run._sources_for("x")
    assert SID not in run._sources_for("other")
    assert facts.fields_for_source(meta_of(s), fields, CFG) == []


def test_plant_brief_only_programme_fetches_nothing_and_logs_no_failure(tmp_path):
    """PLANT: a programme added with a brief only (hub_url "") must not be requested."""
    import httpx

    from pipeline.fetch import fetch_all
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, text="User-agent: *\nDisallow:\n")
    m = fetch_all([{"slug": "x", "name": "X", "hub_url": ""}], [], CFG, tmp_path,
                  transport=httpx.MockTransport(handler), pause_seconds=0)
    assert calls == [] and m["failures"] == []
    assert m["programmes"]["x"]["hub"] is None


@pytest.mark.parametrize("change", ["invalid", "deleted"])
def test_plant_old_brief_snapshot_is_removed_when_brief_is_refused_or_gone(tmp_path, change):
    """PLANT: a brief was valid (snapshot written), then it is refused or deleted. The old
    snapshot must not stay behind, or decided facts from it would survive the merge."""
    b, s = put(tmp_path, GOOD)
    assert bs().snapshot_brief("x", b, s)[0] == SID
    if change == "invalid":
        (b / "x.yaml").write_text(yaml.safe_dump({**GOOD, "provided_by": "Max Mustermann"}),
                                  encoding="utf-8")
    else:
        (b / "x.yaml").unlink()
    sid, _ = bs().snapshot_brief("x", b, s)
    assert sid is None and not (s / SID).exists()


@pytest.mark.parametrize("edit", ["move_field", "change_model", "change_role"])
def test_plant_brief_change_outside_the_sentence_changes_the_hash(tmp_path, edit):
    """PLANT: same sentence, but moved to another field / other model / other provider."""
    b, s = put(tmp_path, GOOD)
    bs().snapshot_brief("x", b, s)
    before = meta_of(s)["hash"]
    changed = json.loads(json.dumps(GOOD))
    key = next(iter(changed["fields"]))
    if edit == "move_field":
        changed["fields"]["contents"] = changed["fields"].pop(key)
    elif edit == "change_model":
        changed["fields"][key][0]["model"] = "Duales Studium"
    else:
        changed["provided_by"] = "IU Marketing"
    put(tmp_path, changed)
    bs().snapshot_brief("x", b, s)
    assert meta_of(s)["hash"] != before


@pytest.mark.parametrize("text", ["fields: [unclosed", "- just a list", "programme: x\nfields: [a, b]",
                                  "programme: x\nprovided_by: IU Marketing\nprovided_at: 2026-11-30\n"
                                  "fields:\n  duration:\n    - just a string row"])
def test_plant_malformed_brief_is_refused_not_a_crash(tmp_path, text):
    """PLANT: a hand-edited brief with broken YAML or shape must be refused, never crash."""
    b, s = tmp_path / "briefs", tmp_path / "sources"
    b.mkdir()
    (b / "x.yaml").write_text(text, encoding="utf-8")
    sid, problems = bs().snapshot_brief("x", b, s)
    assert sid is None and problems


def test_plant_brief_url_is_never_fetched(tmp_path):
    """PLANT: a brief:// address given to the fetcher (as an independent page) is refused
    with a clear reason and never reaches the network or an existing brief snapshot."""
    import httpx

    from pipeline.fetch import fetch_all
    calls = []
    cfg = {**CFG, "tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": []}}}
    m = fetch_all([], [{"url": "brief://brief-x", "question": "q"}], cfg, tmp_path,
                  transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200)),
                  pause_seconds=0)
    assert calls == []
    assert any("never fetched" in f["reason"] for f in m["failures"])


# ---------------- instructions only = no brief (Control, 2026-12-02) ----------------
# An improve wish for an iu.de programme (app/briefs.add_instruction) writes a brief file with
# only `instructions:` (and maybe `pages:`). It carries no fact, so it is not a brief source:
# no snapshot, no problems, no "BRIEF REFUSED … provided_by missing".

WISH = {"text": "Mehr Beispiele aus dem Alltag", "provided_by": "IU Studiengangsleitung",
        "provided_at": "2026-12-02"}


@pytest.mark.parametrize("brief", [
    {"programme": "x", "instructions": [WISH]},
    {"programme": "x", "instructions": [WISH], "fields": {}},
    {"programme": "x", "pages": [{"scope": "fernstudium"}], "instructions": [WISH]},
])
def test_instructions_only_is_no_brief(tmp_path, brief):
    b, s = put(tmp_path, brief)
    assert bs().snapshot_brief("x", b, s, ROLES) == (None, [])
    assert list(s.iterdir()) == []
    assert bs().brief_raws("x", b, SID) == []


def test_instructions_only_removes_an_old_brief_snapshot(tmp_path):
    b, s = put(tmp_path, GOOD)
    assert bs().snapshot_brief("x", b, s, ROLES)[0] == SID
    put(tmp_path, {"programme": "x", "instructions": [WISH]})
    assert bs().snapshot_brief("x", b, s, ROLES) == (None, [])
    assert not (s / SID).exists()            # the old facts lose their proof


def test_planted_fields_without_provider_are_still_refused(tmp_path):
    """planted: a brief that does give a fact must still name its provider."""
    brief = {k: v for k, v in GOOD.items() if k != "provided_by"}
    b, s = put(tmp_path, {**brief, "instructions": [WISH]})
    sid, problems = bs().snapshot_brief("x", b, s, ROLES)
    assert sid is None and any("provided_by is missing" in p for p in problems)
