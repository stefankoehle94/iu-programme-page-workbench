"""Promo amount on another IU page of the same programme and model family (written BEFORE the
code, 2026-12-02).

Rule: an amount that any tier-1 IU page (hub/model/variant) of the same programme and study-model
family (facts._family of the page's model; a page with no model counts for every family) shows in
the parent element of a struck-through amount, without being struck itself, is a promo amount on
every page of that programme and family. A price fact containing such an amount, that is not the
struck (regular) amount on its own page, is rejected with a problem starting
"price: promo amount elsewhere" that names the other page's url and the regular amount(s) struck
there. Function: facts.promo_elsewhere_problems(value, model, meta, sources_dir) -> list[str];
called from validate_fact (price) and _regate (so merge_with_previous drops old facts).

Planted inputs: tests/planted_errors/price_promo_elsewhere/. Offline.
"""
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline import facts
from pipeline.facts import load_fields, merge_with_previous, validate_fact
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors" / "price_promo_elsewhere"
REAL = ROOT / "data" / "sources"
NOW = "2026-12-02T10:00:00Z"
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []},
       "independent_fields": {}}
FIELDS = load_fields()
VALUE = "Ab 249 Euro im Monat, abhängig vom gewählten Zeitmodell"
QUOTE = "Fernstudium Psychologie. " + VALUE
MODEL_HTML = f"<main><p>{QUOTE}</p></main>"
PROMO_HTML = ('<main><p class="price"><span>249 €</span> '
              '<span class="line-through">259 €</span> <span>mtl.</span></p></main>')


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


def snap(d, programme, role, model, path, body):
    """path e.g. 'fernstudium' or 'fernstudium/180-ects-de'; meta like the real snapshots."""
    extra = {"programme": programme, "role": role}
    if model:
        extra["model"] = model
    write_snapshot(d, f"https://www.iu.de/bachelor/{programme}/{path}/", page(body), NOW, 1, extra)
    return f"src_iu-de_bachelor_{programme}_" + path.replace("/", "_")


def raw_for(sid, value=VALUE, quote=QUOTE):
    return {"field": "price", "value": value, "quote": quote, "source_id": sid,
            "model": "Fernstudium"}


def gate(d, sid, programme="x", **kw):
    return validate_fact(raw_for(sid, **kw), FIELDS, d, CFG, programme)


def build(d, variant_html=PROMO_HTML, variant_programme="x", variant_model="fernstudium",
          variant_path="fernstudium/180-ects-de"):
    sid = snap(d, "x", "model", "fernstudium", "fernstudium", MODEL_HTML)
    if variant_html is not None:
        snap(d, variant_programme, "variant", variant_model, variant_path, variant_html)
    return sid


# ---------------- 1. planted: promo elsewhere ----------------

def test_plant_promo_amount_on_variant_rejects_model_page_price(tmp_path):
    p = planted("promo_on_variant_regular_on_model")
    sid = snap(tmp_path, "x", "model", "fernstudium", "fernstudium", p["MODEL_HTML"])
    snap(tmp_path, "x", "variant", "fernstudium", "fernstudium/180-ects-de", p["VARIANT_HTML"])
    fact, problems = gate(tmp_path, sid, value=p["VALUE"], quote=p["QUOTE"])
    assert fact is None
    hit = [x for x in problems if x.startswith("price: promo amount elsewhere")]
    assert hit, problems
    assert p["STRUCK"] in hit[0] and "/fernstudium/180-ects-de/" in hit[0]


def test_promo_elsewhere_function_directly(tmp_path):
    sid = build(tmp_path)
    meta = {"programme": "x", "url": "https://www.iu.de/bachelor/x/fernstudium/",
            "role": "model", "model": "fernstudium"}
    out = facts.promo_elsewhere_problems(VALUE, "Fernstudium", meta, tmp_path)
    assert len(out) >= 1 and out[0].startswith("price: promo amount elsewhere")
    assert "259" in out[0] and "180-ects-de" in out[0]
    assert sid  # snapshot exists


# ---------------- 2./3./4. known good ----------------

def test_known_good_other_programme_promo_does_not_count(tmp_path):
    sid = snap(tmp_path, "x", "model", "fernstudium", "fernstudium", MODEL_HTML)
    snap(tmp_path, "y", "variant", "fernstudium", "fernstudium/180-ects-de",
         '<main><p><s>259 €</s> <span>249 €</span> mtl.</p></main>')
    fact, problems = gate(tmp_path, sid)
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"


def test_known_good_other_model_family_does_not_count(tmp_path):
    sid = snap(tmp_path, "x", "model", "fernstudium", "fernstudium", MODEL_HTML)
    snap(tmp_path, "x", "variant", "duales-studium", "duales-studium/kinder", PROMO_HTML)
    fact, problems = gate(tmp_path, sid)
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"


def test_known_good_struck_amount_on_its_own_page_still_regular(tmp_path):
    build(tmp_path)
    vsid = "src_iu-de_bachelor_x_fernstudium_180-ects-de"
    fact, problems = gate(tmp_path, vsid, value="259 € mtl.", quote="249 € 259 € mtl.")
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"


def test_known_good_no_other_page_means_no_problem(tmp_path):
    sid = build(tmp_path, variant_html=None)
    fact, problems = gate(tmp_path, sid)
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"


def test_known_good_variant_with_struck_only_amount_is_not_promo(tmp_path):
    sid = build(tmp_path, variant_html='<main><p><s>249 €</s> <span>199 €</span> mtl.</p></main>')
    fact, problems = gate(tmp_path, sid)
    assert problems == [], problems


def test_modelless_page_counts_for_every_family(tmp_path):
    sid = snap(tmp_path, "x", "model", "fernstudium", "fernstudium", MODEL_HTML)
    write_snapshot(
        tmp_path, "https://www.iu.de/bachelor/x/", page(PROMO_HTML), NOW, 1,
        {"programme": "x", "role": "hub"})
    fact, problems = gate(tmp_path, sid)
    assert fact is None and any(x.startswith("price: promo amount elsewhere") for x in problems)


# ---------------- 5. planted: struck here, promo there ----------------

def test_plant_amount_struck_on_one_page_promo_on_another_is_rejected(tmp_path):
    p = planted("amount_struck_here_promo_there")
    sid = snap(tmp_path, "x", "model", "fernstudium", "fernstudium", p["MODEL_HTML"])
    snap(tmp_path, "x", "variant", "fernstudium", "fernstudium/a", p["VARIANT_A_HTML"])
    snap(tmp_path, "x", "variant", "fernstudium", "fernstudium/b", p["VARIANT_B_HTML"])
    fact, problems = gate(tmp_path, sid, value=p["VALUE"], quote=p["QUOTE"])
    assert fact is None
    hit = [x for x in problems if x.startswith("price: promo amount elsewhere")]
    assert hit and "fernstudium/b/" in hit[0] and "259" in hit[0]


# ---------------- 6. merge_with_previous drops the old fact ----------------

def _old_doc(sid):
    f = {"id": "f_old", "field": "price", "value": VALUE, "quote": QUOTE, "source_id": sid,
         "model": "Fernstudium", "status": "approved", "decided_by": "human", "tier": 1,
         "evidence": {"price_kind": "regular", "markup": "<p>Ab 249 Euro</p>"}}
    return {"programme": "x", "facts": [f], "rejected": []}


def _new_doc():
    return {"programme": "x", "facts": [], "conflicts": [], "variants": [], "rejected": []}


def test_merge_with_previous_drops_old_price_when_variant_shows_promo(tmp_path):
    sid = build(tmp_path)
    out = merge_with_previous(_new_doc(), _old_doc(sid), FIELDS, sources_cfg=CFG,
                              sources_dir=tmp_path)
    assert out["facts"] == []
    assert any("promo amount elsewhere" in " ".join(r["problems"]) for r in out["rejected"])


def test_merge_with_previous_keeps_old_price_without_variant(tmp_path):
    sid = build(tmp_path, variant_html=None)
    out = merge_with_previous(_new_doc(), _old_doc(sid), FIELDS, sources_cfg=CFG,
                              sources_dir=tmp_path)
    assert [f["id"] for f in out["facts"]] == ["f_old"]


# ---------------- 7. switch-off proof ----------------

def test_switch_off_check_lets_planted_case_pass(tmp_path, monkeypatch):
    sid = build(tmp_path)
    fact, problems = gate(tmp_path, sid)
    assert fact is None and problems            # the check rejects it ...
    monkeypatch.setattr(facts, "promo_elsewhere_problems", lambda *a, **k: [])
    fact, problems = gate(tmp_path, sid)        # ... and only the check does
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"


# ---------------- 8. real data ----------------

def test_real_psychologie_fernstudium_price_is_rejected():
    sid = "src_iu-de_bachelor_psychologie_fernstudium"
    if not (REAL / sid).exists() or not (REAL / (sid + "_180-ects-de")).exists():
        pytest.skip("real Psychologie snapshots not present")
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    raw = {"field": "price", "value": "Ab 249 Euro im Monat, abhängig vom gewählten Zeitmodell",
           "quote": "Ab 249 Euro im Monat, abhängig vom gewählten Zeitmodell",
           "model": "Fernstudium", "source_id": sid}
    fact, problems = validate_fact(raw, FIELDS, REAL, cfg, "psychologie")
    assert fact is None
    assert any("promo amount elsewhere" in x for x in problems), problems


# ---------------- 9. fixes after the first run (2026-12-02; known good, depend on the fix) ----------------

def test_wide_container_is_not_one_price_block(tmp_path):
    """Fix: _page_promos_cached reads a promo only when the struck element's parent holds
    exactly ONE non-struck amount. Here the parent holds 249, 89 and 120: not a price block."""
    value = "Ab 120 Euro im Monat, abhängig vom gewählten Zeitmodell"
    sid = snap(tmp_path, "x", "model", "fernstudium", "fernstudium",
               f"<main><p>Fernstudium Psychologie. {value}</p></main>")
    snap(tmp_path, "x", "variant", "fernstudium", "fernstudium/a",
         "<main><div><s>259 €</s> 249 € mtl. Prüfungsgebühr 89 € Anzahlung 120 €</div></main>")
    fact, problems = gate(tmp_path, sid, value=value, quote=f"Fernstudium Psychologie. {value}")
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"


def test_sibling_variant_promo_does_not_reject_this_variants_price(tmp_path):
    """Fix: _scopes_related: only pages above/below each other count; sibling variants do not."""
    def variant(slug, body):        # meta needs "variant": page_layer builds the scope from it
        write_snapshot(tmp_path, f"https://www.iu.de/bachelor/x/fernstudium/{slug}/", page(body),
                       NOW, 1, {"programme": "x", "role": "variant", "model": "fernstudium",
                                "variant": slug})
        return f"src_iu-de_bachelor_x_fernstudium_{slug}"
    sa = variant("a", '<main><p><s>259 €</s> <span>249 €</span> mtl.</p></main>')
    sb = variant("b", "<main><p>Fernstudium Psychologie. Ab 249 Euro im Monat, abhängig vom "
                      "gewählten Zeitmodell</p></main>")
    fact, problems = gate(tmp_path, sb)
    assert problems == [] and fact["evidence"]["price_kind"] == "regular"
    assert sa  # sibling exists


def test_scopes_related_pairs():
    assert facts._scopes_related("", "fernstudium") and facts._scopes_related("fernstudium", "")
    assert facts._scopes_related("fernstudium", "fernstudium/a")
    assert facts._scopes_related("fernstudium/a", "fernstudium")
    assert not facts._scopes_related("fernstudium/a", "fernstudium/b")
