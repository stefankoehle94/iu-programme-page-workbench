"""Phase 4b step 3: "Was lernst Du?" (Stefan approved 2026-12-02). Right after the hero (and
the fact box), a 6th deciding question "content" built from the new fact fields. Gap-tolerant:
facts here are being reworked (IU · 2), so a programme without content facts still builds."""
import copy

from pipeline.build.inputs import page_gaps, usable_facts, writer_input
from pipeline.build.loop import build_page
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner

CONTENT_FIELDS = ["contents", "specialisations", "modules_per_semester", "practice",
                  "learning_method", "semester_abroad"]


def content_doc():
    doc = fx.fact_doc()
    doc["facts"].append(fx._fact("f_contents", "contents", "Recht, Methoden, Fallarbeit",
                                 "Du lernst Recht, Methoden und Fallarbeit.", "approved"))
    doc["facts"].append(fx._fact("f_practice", "practice", "100 Tage Praktikum",
                                 "Dafür machst Du ein Praktikum von 100 Tagen.", "auto_accepted",
                                 "Fernstudium"))
    return doc


def content_writer_output():
    out = fx.good_writer_output()
    at = [x["key"] for x in out["sections"]].index("career")      # config order: content before career
    out["sections"].insert(at, {"key": "content", "sentences": [
        {"text": "Du lernst Recht, Methoden und Fallarbeit.", "type": "fact", "fact_ids": ["f_contents"]},
        {"text": "Im Fernstudium machst Du ein Praktikum von 100 Tagen.", "type": "fact",
         "fact_ids": ["f_practice"]}]})
    return out


def run_real(tmp_path, doc, out):
    cfg = fx.legacy_build_cfg()
    runner = FakeRunner(writer_outputs=[out], reviser_outputs=[out])
    return build_page(fx.PROGRAMME, doc, runner, settings=fx.settings(), build_cfg=cfg,
                      models=fx.MODELS, source_urls=fx.make_sources(tmp_path),
                      sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary(),
                      glossary=fx.CLEAN_GLOSSARY), runner


def test_config_has_the_content_section_after_the_deciding_questions():
    """Order since 2026-12-03 (the user): content after recognition, before career."""
    secs = fx.legacy_build_cfg()["sections"]
    keys = [s["key"] for s in secs]
    assert keys.index("content") == keys.index("recognition") + 1 == keys.index("career") - 1
    content = secs[keys.index("content")]
    assert content["heading"] == "Was lernst Du?" and content["question"] is True
    assert content["fields"] == CONTENT_FIELDS


def test_writer_gets_the_content_facts_in_the_content_section():
    cfg = fx.legacy_build_cfg()
    usable = usable_facts(content_doc(), fx.ALLOWED)
    payload = writer_input(fx.PROGRAMME, usable, cfg["sections"])
    content = next(s for s in payload["sections"] if s["key"] == "content")
    assert {f["id"] for f in content["facts"]} == {"f_contents", "f_practice"}


def test_page_shows_was_lernst_du_after_recognition_and_before_career(tmp_path):
    result, _ = run_real(tmp_path, content_doc(), content_writer_output())
    keys = [s["key"] for s in result["page"]["sections"]]
    assert keys.index("recognition") < keys.index("content") < keys.index("career")
    html = result["html"]
    # headings may carry the programme name (heading templates, 2026-12-02): read them from the page
    shown = {s["key"]: s["heading"] for s in result["page"]["sections"]}
    assert shown["content"].startswith("Was lernst Du")
    assert html.index(shown["admission"]) < html.index(shown["content"])
    assert html.index("Kurz und knapp") < html.index(shown["content"])
    assert result["status"] == "auto_released", result["report"].get("reason")


def test_content_counts_for_decision_coverage(tmp_path):
    with_content, _ = run_real(tmp_path, content_doc(), content_writer_output())
    without = copy.deepcopy(content_writer_output())
    next(x for x in without["sections"] if x["key"] == "content")["sentences"] = []
    no_content, _ = run_real(tmp_path, fx.fact_doc(), without)   # no content facts at all
    cov = lambda r: r["report"]["rounds"][0]["score"]["parts"]["coverage"]   # noqa: E731
    assert cov(with_content) > cov(no_content)


def test_no_content_facts_still_builds_and_lists_the_gaps(tmp_path):
    out = fx.good_writer_output()                  # writer writes nothing for content
    result, runner = run_real(tmp_path, fx.fact_doc(), out)
    assert "content" not in [s["key"] for s in result["page"]["sections"] if s["sentences"]]
    assert "Was lernst Du?" not in result["html"]
    gaps = {(g["section"], g["field"]) for g in result["report"]["gaps"]}
    assert {("content", f) for f in CONTENT_FIELDS} <= gaps
    assert result["status"] in {"auto_released", "exception"}        # builds either way


def test_content_gaps_are_not_top_facts():
    top = set(fx.settings().get("top_facts") or [])
    assert not top & set(CONTENT_FIELDS)
