"""E1 loop regression cases (Control 2026-12-04, the user: "All core evals"). Each case is a
planted failing page (as the writer's answer) that the reviser must fix within max_rounds:
tone, readability, keyword placement, fact_once, hook, SEO. The gate
(pipeline/build/prompt_gate.py) reads tests/evals/loop_cases.json; this file writes it:

    python -m tests.evals.make_loop_cases

test_prompt_gate checks the JSON equals cases() and that every planted page fails its target."""
import copy
import json
from pathlib import Path

from tests.planted_errors.build import fixtures as fx
from tests.test_basics_prompts import _s, basics_output

OUT = Path(__file__).resolve().parent / "loop_cases.json"
SOURCE_URLS = {sid: m["url"] for sid, m in fx.SOURCE_META.items()}


def _with(out, key, sentences):
    out = copy.deepcopy(out)
    for s in out["sections"]:
        if s["key"] == key:
            s["sentences"] = sentences
    return out


def planted() -> dict:
    good = basics_output()
    long_why = [_s("Die im Rahmen der vorliegenden Studiengangsbeschreibung ausdrücklich dargestellten "
                   "Tätigkeitsfelder umfassen insbesondere Beratungstätigkeiten, Betreuungsverantwortlichkeiten "
                   "sowie Leitungsfunktionen in unterschiedlichsten sozialwirtschaftlichen Einrichtungsformen "
                   "einschließlich ambulanter, teilstationärer und stationärer Organisationsstrukturen.", ["f_career"])]
    long_adm = [_s("Die Zugangsberechtigung zum Studium ergibt sich grundsätzlich aus dem Nachweis der allgemeinen "
                   "Hochschulreife beziehungsweise der Fachhochschulreife entsprechend den einschlägigen "
                   "hochschulrechtlichen Zulassungsbestimmungen.", ["f_abitur"])]
    return {
        "tone_voice": _with(good, "admission", [_s("Sie können mit Abitur oder Fachabitur starten.", ["f_abitur"])]),
        "readability": _with(_with(good, "why", long_why), "admission", long_adm),
        "keyword_placement": {**copy.deepcopy(good), "title": "Alles Wichtige im Überblick"},
        "fact_once": _with(good, "recognition", [_s("Der Abschluss ist staatlich anerkannt.", ["f_recog"]),
                                                  _s("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]),
        "hook_framing": {**copy.deepcopy(good), "hook": "In 36 Monaten zu Deinem Abschluss."},
        "title_meta_length": {**copy.deepcopy(good),
                              "title": "Testprogramm studieren: Zugang, Kosten, Dauer, Abschluss und Berufsfelder im Überblick"},
    }


def cases() -> list[dict]:
    doc = fx.fact_doc()
    return [{"id": f"loop_{target}", "target": target, "programme": fx.PROGRAMME, "fact_doc": doc,
             "keyword_map": fx.keyword_map_primary(), "source_urls": SOURCE_URLS,
             "sources_cfg": fx.SOURCES_CFG, "skip_sections": ["content"],
             "planted_output": out, "fixed_output": basics_output()}
            for target, out in planted().items()]


if __name__ == "__main__":
    OUT.write_text(json.dumps({"cases": cases()}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(cases())} cases to {OUT}")
