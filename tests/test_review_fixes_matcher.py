"""Code-review fixes on the matcher / variant / near-duplicate work (2026-12-02).

1. check_distinct measures word-level difflib ratio(), not quick_ratio() (letter counts only:
   unrelated German text scores ~0.8+, so siblings were flagged for sharing an alphabet).
2. A variant of a programme with short_name gets an H1 that names its label too.
3. config framing_never: a claim word stays a claim even when a page keyword holds it.
4. Stuffing counts a keyword as a phrase (gap 0), not two words five tokens apart.
"""
import copy
import difflib

import yaml

from pipeline.build.gates import check_no_keyword_stuffing, status
from pipeline.build.keyword_match import count
from pipeline.build import request as R
from tests.framing_vocab_support import overruled_ids, run_round_one, stays_claim
from tests.planted_errors.build import fixtures as fx

A = ("Im Fernstudium lernst Du flexibel von zu Hause aus und planst Deine Woche selbst. "
     "Die Prüfungen legst Du online ab, wann es Dir passt, und Du bekommst Hilfe vom Team.")
B = ("Beim dualen Modell arbeitest Du drei Tage im Betrieb und gehst zwei Tage an den Campus. "
     "Dein Partnerunternehmen zahlt Dir ein Gehalt, und Du sammelst früh echte Erfahrung.")


def test_plant_letter_counts_call_unrelated_text_near_identical():
    # the old measure: unrelated text of the same length looks alike
    assert difflib.SequenceMatcher(None, A, B).quick_ratio() > 0.75   # longer pages: higher


def test_word_ratio_keeps_unrelated_text_far_apart():
    sim = difflib.SequenceMatcher(None, A.lower().split(), B.lower().split(), autojunk=False).ratio()
    assert sim < 0.3


def test_check_distinct_uses_the_word_ratio():
    import inspect
    from pipeline.build import command
    src = inspect.getsource(command.check_distinct)
    assert ".ratio()" in src and "quick_ratio()" not in src.replace("quick_ratio only", "")


def test_variant_short_name_h1_templates_name_the_label():
    v = R.load_page_types()["page_types"]["variant"]
    for key in ("h1_short", "h1_short_no_degree"):
        assert "{label}" in v[key] and "{short}" in v[key], key


def test_two_variants_with_short_name_get_different_h1s():
    from pipeline.build.loop import assemble
    pt = R.load_page_types()
    h1 = []
    for label in ("Vollzeit (180 ECTS)", "Teilzeit (120 ECTS)"):
        req = R.make_request("x", "variant", scope="fernstudium/a", page_types=pt,
                             model="Fernstudium", label=label)
        cfg, _, meta = R.adapt(req, fx.real_build_cfg(), {"programme": "x", "facts": []}, pt)
        cfg["page_meta"] = meta
        prog = {**fx.PROGRAMME, "short_name": "TP"}
        page = assemble(fx.good_writer_output(), prog, list(fx.facts_by_id().values()), cfg)
        h1.append(page["h1"])
    assert h1[0] != h1[1] and "Vollzeit (180 ECTS)" in h1[0], h1


def test_plant_claim_keyword_in_the_title_stays_a_claim(tmp_path, monkeypatch):
    # "kostenlos" is a keyword of the page; without framing_never it would be overruled
    km = fx.keyword_map_primary(extra=[fx.keyword_entry("kostenlos", "head")])
    monkeypatch.setattr(fx, "keyword_map_primary", lambda *a, **k: km)
    import tests.framing_vocab_support as sup
    monkeypatch.setattr(sup.fx, "keyword_map_primary", lambda *a, **k: km)
    rnd = run_round_one(tmp_path, flag=("title",), title="Testprogramm studieren: kostenlos")
    assert stays_claim(rnd, "title") and overruled_ids(rnd) == []


def test_real_config_has_framing_never_with_the_claim_words():
    cfg = yaml.safe_load((fx.ROOT / "config/build.yaml").read_text(encoding="utf-8"))
    assert {"kostenlos", "garantiert", "ohne"} <= set(cfg["framing_never"])


def test_stuffing_count_is_a_phrase_not_words_nearby():
    text = "Psychologie ist spannend. Im Fernstudium lernst Du flexibel."
    assert count("psychologie fernstudium", text, max_gap=0) == 0
    assert count("psychologie fernstudium", "Psychologie Fernstudium und Psychologie Fernstudium",
                  max_gap=0) == 2


def test_plant_two_words_in_separate_sentences_are_no_stuffing():
    page = copy.deepcopy(fx.good_page_faq())
    sec = next(s for s in page["sections"] if s["key"] == "admission")
    n = max(int(s["id"][1:]) for x in page["sections"] for s in x["sentences"])
    for i in range(4):
        sec["sentences"].append({"id": f"s{n + 1 + i}", "type": "framing", "fact_ids": [],
                                 "text": "Ein Lernplan hilft. Am Wochenende ist Zeit."})
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Lernplan Wochenende", "section", section="admission"))
    assert status(check_no_keyword_stuffing(page, fx.render_faq(page), km, limit=3)) == "pass"
