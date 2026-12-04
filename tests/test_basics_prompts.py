"""Overview page basics, Task B2: the writer writes a hook line and the new sections; prompts
and the style guide carry R1 (each fact once), R2 (hook is framing), R5 (FAQ answer first), R7
(no automation-risk numbers). A fake-model run on the real section set."""
import copy
import json
from pathlib import Path

import jsonschema

from pipeline.build import agents
from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner

REPO = Path(__file__).resolve().parent.parent
HOOK = "Du begleitest Menschen, die Unterstützung brauchen."


def _s(text, ids=()):
    return {"text": text, "type": "fact" if ids else "framing", "fact_ids": list(ids)}


def basics_output(hook=HOOK):
    return {
        "title": "Testprogramm studieren: Zugang, Kosten, Dauer",
        "meta_description": "Alle wichtigen Infos zum Studium: Zugang, Kosten und Dauer. Du siehst, was zu Dir passt.",
        "hook": hook,
        "sections": [
            {"key": "hero", "sentences": [_s("Du schließt das Studium mit dem Abschluss B.A. ab.", ["f_deg"])]},
            {"key": "why", "sentences": [_s("Du kannst in sozialen Einrichtungen beraten, betreuen und leiten.", ["f_career"])]},
            # the table shows the numbers (R1): the sentences say the trade-off, not them again
            {"key": "cost_time", "sentences": [_s("Regulär zahlst Du im Fernstudium einen festen Betrag im Monat.", ["f_price_fern"]),
                                               _s("Je länger Du studierst, desto weniger Zeit brauchst Du pro Woche.", ["f_dur"])]},
            {"key": "admission", "sentences": [_s("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]},
            {"key": "recognition", "sentences": [_s("Der Abschluss ist staatlich anerkannt.", ["f_recog"])]},
            {"key": "contact", "sentences": [_s("Lies in Ruhe nach, was zu Dir passt.")]},
        ]}


def basics_page(facts, kind="finder") -> dict:
    """A page.json with the real section set and the code-built blocks from these facts (no
    model): what render gets on the real config."""
    from pipeline.build.blocks import build_cost_time, set_blocks, table_rows
    from pipeline.build.loop import model_links
    cfg = fx.real_build_cfg()
    links = model_links(facts)
    secs = []
    for sec in cfg["sections"]:
        entry = {"key": sec["key"], "heading": sec.get("heading"), "sentences": [], "table": []}
        if sec["key"] == "cost_time":
            entry["table"] = table_rows(build_cost_time(facts, links))
        secs.append(entry)
    secs[0]["sentences"] = [{"id": "s1", "text": "Du schließt mit dem Bachelor ab.", "type": "fact",
                             "fact_ids": ["deg"]}]
    page = {"programme": "testprogramm", "title": "T", "meta_description": "M", "h1": "Testprogramm studieren",
            "h1_subline": None, "h1_fact_ids": [], "fact_box": [], "sections": secs, "cta": dict(cfg["cta"]),
            "model_links": links, "hero": {"hook": {"text": HOOK}}}
    set_blocks(page, facts, cfg, kind)
    from pipeline.build.seo import set_seo
    set_seo(page, facts, {**fx.PROGRAMME, "hub_url": "https://www.iu.de/bachelor/x/"}, cfg)
    return page


def run_basics(tmp_path, out, doc=None):
    runner = FakeRunner(writer_outputs=[out], reviser_outputs=[out])
    cfg = fx.real_build_cfg()
    cfg["sections"] = [s for s in cfg["sections"] if s["key"] != "content"]   # fixture has no content facts
    result = build_page(fx.PROGRAMME, doc or fx.fact_doc(), runner, settings=fx.settings(),
                        build_cfg=cfg, models=fx.MODELS, source_urls=fx.make_sources(tmp_path),
                        sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary(),
                        glossary=fx.CLEAN_GLOSSARY)
    return result, runner


def test_writer_schema_accepts_hook():
    jsonschema.validate(basics_output(), agents.WRITER_SCHEMA)
    out = basics_output()
    out.pop("hook")
    jsonschema.validate(out, agents.WRITER_SCHEMA)          # optional: no hook = not_run


def test_scenario_all_new_sections_passes(tmp_path):
    result, _ = run_basics(tmp_path, basics_output())
    page = result["page"]
    assert page["hero"]["hook"] == {"text": HOOK}
    keys = [s["key"] for s in page["sections"]]
    assert keys.index("why") < keys.index("cost_time") < keys.index("admission") < keys.index("recognition")
    gates = {g["name"]: g["status"] for g in result["report"]["rounds"][-1]["gates"]}
    assert gates["fact_once"] == "pass" and gates["hook_framing"] == "pass"
    assert gates["no_risk_stats"] == "pass"
    assert result["status"] == "auto_released", result["report"].get("reason")
    # the fact box is judged and gated but not shown; tiles read only its judged values
    assert page["fact_box"] and 'data-section="fact_box"' not in result["html"]
    box_ids = {e["fact_id"] for e in page["fact_box"]}
    tile_ids = {v.get("fact_id") for t in page.get("study_models") or [] for v in (t.get("values") or [])
                if isinstance(v, dict) and v.get("fact_id")}
    assert tile_ids <= box_ids
    # the closing section is contact and carries the primary CTA
    soup_sections = [x for x in result["html"].split('data-section="')[1:]]
    assert soup_sections[-1].startswith("contact")


def test_a_cta_keyword_is_checked_in_the_closing_section():
    from pipeline.build import gates
    html = ('<html><head><title>T</title></head><body><section data-section="hero"><h1>H</h1></section>'
            '<section data-section="contact"><p>Noch Fragen?</p><a data-cta="primary" href="#">Studienplatz sichern</a>'
            '</section></body></html>')
    t = gates._targets(html)
    where, text = gates._keyword_text({"keyword": "studienplatz sichern", "target": "cta"}, t)
    assert where == "cta (contact)" and "Studienplatz sichern" in text


def test_scenario_iab_sentence_fails_no_risk_stats(tmp_path):
    doc = copy.deepcopy(fx.fact_doc())
    risk = {**fx.external_fact(), "id": "f_auto", "field": "career_future",
            "quote": "9% der typischen Aufgaben könnten vollständig von Maschinen ausgeführt werden."}
    doc["facts"].append(risk)
    out = basics_output()
    out["sections"][1]["sentences"].append(
        _s("Laut IAB könnten 9 % der Aufgaben von Maschinen erledigt werden.", ["f_auto"]))
    result, runner = run_basics(tmp_path, out, doc)
    first = result["report"]["rounds"][0]
    assert "no_risk_stats" in first["failed"]
    # and the writer never got that fact
    given = json.loads(next(c for c in runner.calls if c["role"] == "writer")["user"])
    assert "f_auto" not in json.dumps(given)


def test_scenario_hook_with_a_number_fails(tmp_path):
    result, _ = run_basics(tmp_path, basics_output(hook="Mit 180 ECTS zum Job."))
    assert "hook_framing" in result["report"]["rounds"][0]["failed"]


def test_prompts_name_r1_r2_r5_r7():
    w = (REPO / "prompts/writer.md").read_text(encoding="utf-8")
    assert "`hook`" in w and "each fact once" in w.lower() and "automation" in w.lower()
    for name in ("why", "why_iu", "cost_time"):
        assert f"`{name}`" in w, name
    j = (REPO / "prompts/judge.md").read_text(encoding="utf-8")
    assert "hook" in j and "Ja" in j and "Nein" in j
    r = (REPO / "prompts/reviser.md").read_text(encoding="utf-8")
    assert "fact_once" in r and "hook_framing" in r and "faq_answer_first" in r
    sg = (REPO / "docs/style_guide.md").read_text(encoding="utf-8")
    assert "R1" in sg and "R2" in sg and "R7" in sg
    bp = (REPO / "docs/page_blueprint.md").read_text(encoding="utf-8")
    assert "Part 3" in bp and "cost_time" in bp
