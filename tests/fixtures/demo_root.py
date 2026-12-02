"""A made-up programme that builds end to end offline (Control STEP 3; scope reduced to the
overview page on 2026-12-02).

    build_demo_root(dest, runner=None, build=True) -> Path   a self-contained root (config/,
                                                              docs/, data/), overview built
    python -m tests.fixtures.demo_root <dest>

"Klangökologie (B.Sc.)" is invented: no iu.de page. Every fact is a sentence of its brief
(source brief://brief-<slug>); what the brief doesn't say is a gap, never filled in.
config/programmes.yaml holds ONLY this programme. Model calls are faked (EchoRunner).
The overview is released (auto_released); tests plant their own errors on top.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
SLUG = "klangoekologie"
NAME = "Klangökologie"
DEGREE = "B.Sc."
SRC = f"src_brief-{SLUG}"
FAKE_MODELS = {"writer": "fake-writer", "judge": "fake-judge", "reviser": "fake-reviser"}

# The brief: IU's own sentences (what a programme owner would type into the intake).
SENTENCES = {
    "degree": "Du schließt das Studium mit dem Bachelor of Science (B.Sc.) ab.",
    "state_recognition": "Der Bachelor ist staatlich anerkannt.",
    "admission_abitur": "Du kannst mit Abitur oder Fachabitur starten.",
    "study_start": "Du kannst jederzeit starten.",
    "price_vollzeit": "Regulär kostet das Fernstudium in Vollzeit 329 € im Monat.",
    "price_teilzeit": "Regulär kostet das Fernstudium in Teilzeit 249 € im Monat.",
    "price_dual": "Regulär kostet das Duale Studium 0 € im Monat, Dein Partnerunternehmen zahlt.",
    "duration_vollzeit": "In Vollzeit dauert das Studium 36 Monate.",
    "duration_teilzeit": "In Teilzeit dauert das Studium 48 Monate.",
    "duration_dual": "Das Duale Studium dauert 42 Monate.",
    "contents_1": "Grundlagen der Akustik",
    "contents_2": "Klanglandschaften erfassen",
    "contents_3": "Wahlpflichtmodul Stadtgeräusche",
    "career_roles": "Typische Tätigkeiten laut Studienschwerpunkt: Lärm in Städten messen und "
                    "ruhigere Orte planen.",
}
# what the brief does not say: a gap, never invented
GAPS = [{"field": "trial_month", "label": "Probemonat", "question": "cost", "authority": "iu",
         "risk": "high", "reason": "the brief does not say"},
        {"field": "accreditation", "label": "Akkreditierung", "question": "recognition",
         "authority": "iu", "risk": "high", "reason": "the brief does not say"}]


def _fact(fid, field, key, value, *, model=None, scope="", **extra) -> dict:
    return {"id": fid, "field": field, "value": value, "quote": SENTENCES[key],
            "source_id": SRC, "model": model, "scope": scope, "status": "auto_accepted",
            "tier": 1, "risk": "high", "authority": "iu", "programme": SLUG, **extra}


def facts() -> list[dict]:
    regular = lambda amount: {"price_kind": "regular", "markup": f"<s>{amount}</s>"}   # noqa: E731
    return [
        _fact("f_deg", "degree", "degree", "Bachelor of Science (B.Sc.)"),
        _fact("f_recog", "state_recognition", "state_recognition", "staatlich anerkannt"),
        _fact("f_abitur", "admission_abitur", "admission_abitur", "Abitur oder Fachabitur"),
        _fact("f_start", "study_start", "study_start", "jederzeit"),
        _fact("f_models", "study_models", "duration_dual", "Duales Studium", model="Duales Studium"),
        _fact("f_models_f", "study_models", "duration_vollzeit", "Fernstudium", model="Fernstudium"),
        _fact("f_p_voll", "price", "price_vollzeit", "329 €", model="Fernstudium Vollzeit",
              scope="fernstudium/vollzeit", evidence=regular("329 €")),
        _fact("f_d_voll", "duration", "duration_vollzeit", "36 Monate", model="Fernstudium Vollzeit",
              scope="fernstudium/vollzeit"),
        _fact("f_p_teil", "price", "price_teilzeit", "249 €", model="Fernstudium Teilzeit",
              scope="fernstudium/teilzeit", evidence=regular("249 €")),
        _fact("f_d_teil", "duration", "duration_teilzeit", "48 Monate", model="Fernstudium Teilzeit",
              scope="fernstudium/teilzeit"),
        _fact("f_p_dual", "price", "price_dual", "0 €", model="Duales Studium",
              scope="duales-studium", evidence=regular("0 €")),
        _fact("f_d_dual", "duration", "duration_dual", "42 Monate", model="Duales Studium",
              scope="duales-studium"),
        _fact("f_c1", "contents", "contents_1", "Grundlagen der Akustik", scope="fernstudium/vollzeit",
              item={"group": "1. Semester", "ects": 5, "elective": False}),
        _fact("f_c2", "contents", "contents_2", "Klanglandschaften erfassen",
              scope="fernstudium/vollzeit", item={"group": "2. Semester", "ects": 5, "elective": False}),
        _fact("f_c3", "contents", "contents_3", "Stadtgeräusche", scope="fernstudium/vollzeit",
              item={"group": "Wahlpflichtmodule", "ects": 5, "elective": True}),
        _fact("f_roles", "career_roles", "career_roles", "Fachkraft für Lärmschutz"),
    ]


def keyword_map() -> dict:
    def kw(keyword, target, section, priority, must=True):
        return {"keyword": keyword, "topic": "basics", "search_intent": "commercial",
                "volume": None, "volume_source": None, "target": target, "section": section,
                "priority": priority, "source": "demo fixture", "must_appear": must,
                "decision_id": "d_demo"}
    return {"programme": SLUG, "decided_at": "2026-12-02T00:00:00Z", "keywords": [
        kw("klangökologie studieren", "title", "head", "primary"),
        kw("klangökologie studium", "h1", "head", "primary_variant"),
        kw("klangökologie fernstudium", "section", "cost", "secondary", must=False)]}


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_demo_root(dest, runner=None, build: bool = True) -> Path:
    """Write the demo root into `dest` (created; must be empty or missing) and build it."""
    root = Path(dest)
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"{root} is not empty")
    shutil.copytree(REPO / "config", root / "config")
    shutil.copytree(REPO / "docs", root / "docs")      # the rule docs (Workbench Rules screen)
    models = yaml.safe_load((root / "config/models.yaml").read_text(encoding="utf-8"))
    models["agents"].update(FAKE_MODELS)
    (root / "config/models.yaml").write_text(yaml.safe_dump(models), encoding="utf-8")
    (root / "config/programmes.yaml").write_text(yaml.safe_dump(
        {"programmes": [{"slug": SLUG, "name": NAME, "degree": DEGREE, "hub_url": None}]},
        allow_unicode=True), encoding="utf-8")
    brief = {"programme": SLUG, "name": NAME, "degree": DEGREE, "provided_by": "Studiengangsleitung",
             "provided_at": "2026-12-02",
             "fields": {"note": [{"model": None, "text": t} for t in SENTENCES.values()]},
             "images": {"mode": "none"}}
    (root / "data/briefs").mkdir(parents=True)
    (root / f"data/briefs/{SLUG}.yaml").write_text(yaml.safe_dump(brief, allow_unicode=True,
                                                                  sort_keys=False), encoding="utf-8")
    _write_json(root / "data/sources" / SRC / "meta.json",
                {"id": SRC, "url": f"brief://brief-{SLUG}", "tier": 1,
                 "fetched_at": "2026-12-02T00:00:00Z"})
    (root / "data/sources" / SRC / "text.txt").write_text("\n".join(SENTENCES.values()) + "\n",
                                                          encoding="utf-8")
    _write_json(root / f"data/facts/{SLUG}.json",
                {"programme": SLUG, "facts": facts(), "gaps": GAPS, "rejected": [],
                 "conflicts": [], "model_gaps": []})
    _write_json(root / f"data/keywords/{SLUG}.json", keyword_map())
    (root / "data/decisions").mkdir(parents=True)
    (root / f"data/decisions/{SLUG}.jsonl").write_text("", encoding="utf-8")

    if build:
        from pipeline.build.command import build as build_page
        if runner is None:
            sys.path.insert(0, str(REPO))
            from tests.test_phase5_offline import EchoRunner
            runner = EchoRunner()
        build_page(SLUG, runner, root=root)
    return root


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python -m tests.fixtures.demo_root <empty folder>")
        raise SystemExit(2)
    out = build_demo_root(sys.argv[1])
    rep = json.loads((out / f"data/pages/{SLUG}/report.json").read_text(encoding="utf-8"))
    print(f"demo root built: {out} · {SLUG}__overview: {rep['status']}")
