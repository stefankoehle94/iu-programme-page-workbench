"""Helpers for the spec section "Diagnose → targeted reviser loop + refinement rubric"
(docs/superpowers/specs/2026-12-02-page-build-design.md, last section). Helpers only: the code
(pipeline/build/diagnose.py, loop and command changes) is written after the tests.

Kept apart from fixtures.py (other test-engineers edit that file). The fixture programme is
"Testprogramm"; fx.build_cfg() is config/build.yaml without the "content" section.

Contracts pinned here (see tests/test_build_diagnose.py):
  diagnose(round_entry, page, build_cfg, rules, settings) -> [{kind, name, cause, where, instruction, rules}]
  refinement(page, build_cfg) -> {score, sections: {key: {score, failed: [check names]}}}
  config/build.yaml: rubric {max_words: 12, min_sentences: 2, max_sentences: 5, min_section: 75}
                     guidelines: readability, coverage, answer_first, short_sentences, scannable,
                     concrete_fact, cta_clarity, headings: rows that exist in the docs
  round report keys "diagnosis" and "refinement"; reviser input failures["diagnosis"]
"""
import copy
import json
from pathlib import Path

from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx

ROOT = fx.ROOT

# The rows the spec names, found by the text they start with (docs/style_guide.md, docs/seo_rules.md).
STYLE_DOC, STYLE_START = "docs/style_guide.md", "Short sentences, everyday words"
SEO_DOC = "docs/seo_rules.md"
ANSWER_START = "Direct answer first"
HEADINGS_START = "Visitor-question headings"

RUBRIC_NAMES = ["answer_first", "short_sentences", "scannable", "concrete_fact", "cta_clarity"]
RUBRIC = {"max_words": 12, "min_sentences": 2, "max_sentences": 5, "min_section": 75}
DEFAULT_GUIDELINES = {
    "readability": [{"doc": STYLE_DOC, "contains": STYLE_START}],
    "short_sentences": [{"doc": STYLE_DOC, "contains": STYLE_START}],
    "coverage": [{"doc": SEO_DOC, "contains": ANSWER_START}],
    "answer_first": [{"doc": SEO_DOC, "contains": ANSWER_START}],
    "headings": [{"doc": SEO_DOC, "contains": HEADINGS_START}],
}


def doc_row(doc: str, contains: str) -> str:
    """The row of a rule doc, word for word, found independently of pipeline/build/guidelines.py:
    a table row gives its first cell, any other line the line without its list marker."""
    line = next(l for l in (ROOT / doc).read_text(encoding="utf-8").splitlines() if contains in l)
    if line.lstrip().startswith("|"):
        return [c.strip() for c in line.strip().strip("|").split("|")][0]
    return line.strip().lstrip("-*# ").strip()


STYLE_ROW = doc_row(STYLE_DOC, STYLE_START)
ANSWER_ROW = doc_row(SEO_DOC, ANSWER_START)


def diag_cfg(**rubric) -> dict:
    """fx.build_cfg() with the rubric numbers and the guideline rows filled in where
    config/build.yaml doesn't have them yet (the real values win once the config has them).
    Keyword args override single rubric numbers."""
    cfg = fx.build_cfg()
    cfg["rubric"] = {**RUBRIC, **(cfg.get("rubric") or {}), **rubric}
    cfg["guidelines"] = {**DEFAULT_GUIDELINES, **(cfg.get("guidelines") or {})}
    return cfg


def faulty_cfg(**mapping) -> dict:
    """diag_cfg() with guideline mappings replaced (e.g. readability pointing at a missing row)."""
    cfg = diag_cfg()
    cfg["guidelines"] = {**cfg["guidelines"], **mapping}
    return cfg


# ---------- writer outputs ----------

def set_section(out: dict, key: str, sentences: list) -> dict:
    """Copy of a writer output with one section's sentences replaced."""
    out = copy.deepcopy(out)
    next(s for s in out["sections"] if s["key"] == key)["sentences"] = sentences
    return out


def sections_changed(out: dict, changes: dict) -> dict:
    for key, sents in changes.items():
        out = set_section(out, key, sents)
    return out


_S = fx._s

# Long, hard sentences that still cite the right facts (no new numbers, no Sie, no pressure).
LONG_SENTENCES = {
    "admission": [_S("Die Zulassungsvoraussetzungen für dieses Bachelorstudium sind erfüllt, wenn Du über "
                     "eine allgemeine Hochschulreife oder eine Fachhochschulreife verfügst und Dich "
                     "anschließend einschreiben möchtest.", ["f_abitur"])],
    "time_model": [_S("Die Regelstudienzeit dieses berufsbegleitenden Fernstudiums beträgt je nach "
                      "gewähltem Studienmodell 36, 48 oder 72 Monate und lässt sich flexibel organisieren.",
                      ["f_dur"])],
    "recognition": [_S("Der erfolgreich abgeschlossene Studiengang ist staatlich anerkannt, sodass Dein "
                       "Hochschulabschluss bundesweit als vollwertige Qualifikation gilt und überall "
                       "akzeptiert wird.", ["f_recog"])],
    "career": [_S("Berufliche Einsatzmöglichkeiten ergeben sich in Beratung, Betreuung und Leitung "
                  "innerhalb sozialer Einrichtungen, die unterschiedliche Aufgabenbereiche und "
                  "Verantwortlichkeiten umfassen.", ["f_career"])],
}


def long_writer_output() -> dict:
    """good_writer_output() with four sections in long, hard sentences (readability ~31 on the
    sentences, against ~73 for the good output). Every sentence is over 12 words."""
    return sections_changed(fx.good_writer_output(), LONG_SENTENCES)


def framing_first_output() -> dict:
    """good_writer_output() whose admission section opens with a framing sentence (then the fact):
    answer_first fails there."""
    return set_section(fx.good_writer_output(), "admission", [
        _S("Hier erfährst Du, wer starten kann."),
        _S("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])])


def weak_cost_output() -> dict:
    """good_writer_output() whose cost section has two framing sentences and no fact sentence:
    answer_first and concrete_fact fail (score 50 < 75). The price still shows in the code-built
    table, so every gate passes."""
    return set_section(fx.good_writer_output(), "cost", [
        _S("Hier siehst Du die Kosten."), _S("Die Preise stehen in der Tabelle.")])


def words(n: int) -> str:
    """A sentence of exactly n words, plain letters only (no numbers, no fact words)."""
    base = ["Das", "Studium", "ist", "klar", "geregelt", "und", "gut", "planbar", "für", "alle",
            "die", "starten", "wollen", "oder", "später", "wechseln"]
    return " ".join(base[:n]) + "."


# ---------- pages ----------

def page_with(sections: dict) -> dict:
    """good_page() with the sentences of some sections replaced: {key: [(text, fact_ids), ...]}.
    Ids are renumbered s1..sN in page order."""
    page = copy.deepcopy(fx.good_page())
    for sec in page["sections"]:
        if sec["key"] in sections:
            sec["sentences"] = [{"id": "", "text": t, "type": "fact" if ids else "framing",
                                 "fact_ids": list(ids)} for t, ids in sections[sec["key"]]]
    n = 0
    for sec in page["sections"]:
        for s in sec["sentences"]:
            n += 1
            s["id"] = f"s{n}"
    return page


# ---------- running the loop ----------

def run_loop(runner, tmp_path, *, cfg=None, keyword_map=fx.keyword_map_primary, **settings) -> dict:
    """build_page with known-good inputs. keyword_map: a dict, None, or a function returning one."""
    src = fx.make_sources(tmp_path)
    km = keyword_map() if callable(keyword_map) else keyword_map
    return build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(**settings),
                      build_cfg=cfg or diag_cfg(), models=fx.MODELS, source_urls=src,
                      sources_cfg=fx.SOURCES_CFG, keyword_map=km)


def one_round(output, tmp_path, *, cfg=None, keyword_map=fx.keyword_map_primary, runner=None, **kw):
    """Run exactly one round on this writer output. Returns (page, round entry, result)."""
    from tests.test_build_loop import FakeRunner
    runner = runner or FakeRunner(writer_outputs=[output], reviser_outputs=[output],
                                  **kw.pop("runner_kw", {}))
    result = run_loop(runner, tmp_path, cfg=cfg, keyword_map=keyword_map, max_rounds=1, **kw)
    return result["page"], result["report"]["rounds"][0], result


def reviser_diagnosis(runner, k=0) -> list:
    """failures.diagnosis the k-th reviser call got (0-based), from the JSON the runner saw."""
    calls = [c for c in runner.calls if c["role"] == "reviser"]
    return json.loads(calls[k]["user"])["failures"]["diagnosis"]


def helped_by_readability_diagnosis(user: str) -> bool:
    """True when the reviser input holds a readability diagnosis item whose rules hold the
    style-guide row word for word. This is all the smart reviser looks at."""
    items = (json.loads(user).get("failures") or {}).get("diagnosis") or []
    return any(i.get("name") == "readability" and STYLE_ROW in (i.get("rules") or []) for i in items)


def smart_runner_class():
    """FakeRunner subclass whose reviser returns the good (short-sentence) output only when its
    input JSON holds a readability diagnosis item with the style-guide row; else the long page again.
    Built lazily so this module doesn't import tests.test_build_loop at import time."""
    from tests.test_build_loop import FakeRunner

    class SmartRunner(FakeRunner):
        def __init__(self, **kw):
            super().__init__(writer_outputs=[long_writer_output()],
                             reviser_outputs=[long_writer_output()], **kw)
            self.helped = []                  # per reviser call: did the diagnosis hold the row?

        def __call__(self, *, system, user, schema, model):
            if model == fx.MODELS["reviser"]:
                ok = helped_by_readability_diagnosis(user)
                self.helped.append(ok)
                self.reviser_outputs = [fx.good_writer_output() if ok else long_writer_output()]
            return super().__call__(system=system, user=user, schema=schema, model=model)

    return SmartRunner
