"""Phase 5 steps 1 and 2, offline (Stefan approved steps 1–4 with fake runners, 2026-12-02).

Step 1: the real build code (pipeline.build.command.build) runs for every programme in
config/programmes.yaml on today's facts and keyword maps, with a generic fake model runner. This
proves no crash and that each page/report/rationale is written. It is NOT the Done-when: that is
the real `create --all` run (step 5).

Step 2: a sixth programme (a Master) added ONLY to a copy of config/programmes.yaml builds end to
end through the same code. Its facts are made up for the test (the offline proof Stefan chose:
"Offline proof only"). No code change, no other config entry.
"""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from pipeline.build.command import build
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent
FAKE = {"writer": "fake-writer", "judge": "fake-judge", "reviser": "fake-reviser"}
# real programmes with a frozen fact file (tests/fixtures/real; data/ was wiped on 2026-12-02)
FIX = ROOT / "tests/fixtures/real"
REAL_SLUGS = sorted(p.stem for p in (FIX / "data/facts").glob("*.json"))


# Sample hook lines the demo writer gives each interest (framing: no digit, no claim): the demo
# page then shows the variations. An interest not listed here gets no hook.
SAMPLE_HOOKS = {
    "default": "Finde heraus, ob dieses Studium zu Dir passt.",
    "no_abitur": "Dein Weg ins Studium, auch ohne Abitur.",
    "working_professional": "Studieren neben dem Beruf, passend zu Deinem Alltag.",
    "career_changer": "Ein neuer Berufsweg beginnt mit dem ersten Schritt.",
    "first_degree": "Aufbauen auf Deinem ersten Abschluss.",
    "cost": "Was das Studium kostet und wie Du es finanzierst.",
}


class EchoRunner:
    """Generic fake for any programme: the writer says each section's first fact quote, marked
    as a fact sentence citing it (plus a framing next step); the judge calls every fact sentence
    and copied value supported and every question section answered. Never a real model."""

    def __init__(self):
        self.calls = []
        self.out = None

    def __call__(self, *, system, user, schema, model):
        role = {v: k for k, v in FAKE.items()}[model]
        self.calls.append(role)
        data = json.loads(user)
        if role == "judge":
            sents = [{"id": s["id"], "reason": "ok",
                      "verdict": "supported" if s["type"] == "fact" else "framing_ok",
                      # an alternative hook comes with its interest's topic: the demo judge says on topic
                      **({"topic": "on_topic"} if s.get("interest_topic") else {})}
                     for s in data["sentences"]]
            return {"tone": [], "sentences": sents,
                    "coverage": [{"section": q["key"], "answer": "yes", "reason": "ok"}
                                 for q in data.get("question_sections") or []]}
        if role == "reviser":
            return json.loads(json.dumps(self.out))
        sections = []
        for sec in data["sections"]:
            facts = sec.get("facts") or []
            if sec["key"] in ("next_step", "contact"):
                sents = [{"text": "Lies in Ruhe nach, was zu Dir passt.", "type": "framing",
                          "fact_ids": []}]
            elif sec["key"] == "cost_time" and not facts:   # the table shows the numbers (fact_once)
                sents = [{"text": "Hier siehst Du Kosten und Dauer im Überblick.", "type": "framing",
                          "fact_ids": []}]
            elif sec["key"] == "cost_time":      # C5: lead with ONE fact (Control's call 2026-12-04)
                sents = [{"text": facts[0]["quote"], "type": "fact", "fact_ids": [facts[0]["id"]]}]
            elif facts and sec["key"] != "faq":
                sents = [{"text": facts[0]["quote"], "type": "fact", "fact_ids": [facts[0]["id"]]}]
            else:
                sents = []
            sections.append({"key": sec["key"], "sentences": sents})
        self.out = {"title": f"{data['programme']} studieren",
                    "meta_description": f"Infos, wenn Du {data['programme']} studieren willst.",
                    "sections": sections, "faq": []}
        listed = [r["interest"] for r in data.get("interests") or [] if r["interest"] in SAMPLE_HOOKS]
        if listed and any(sec["key"] == "hero" for sec in data["sections"]):
            self.out["hooks"] = {"default": SAMPLE_HOOKS["default"],
                                 **{name: SAMPLE_HOOKS[name] for name in listed}}
        return json.loads(json.dumps(self.out))


def make_root(tmp_path: Path, slugs, extra_programme=None) -> Path:
    """A copy of what the build reads: config (models faked), facts, keyword maps, source metas,
    decision logs. Optionally one more programme in programmes.yaml only."""
    root = tmp_path / "root"
    shutil.copytree(ROOT / "config", root / "config")
    models = read_yaml(root / "config/models.yaml")
    models["agents"].update({**FAKE, "fresh_check": FAKE["judge"]})   # the fresh check is a judge call
    (root / "config/models.yaml").write_text(yaml.safe_dump(models), encoding="utf-8")
    for sub in ("facts", "keywords", "decisions"):
        (root / "data" / sub).mkdir(parents=True)
    for slug in slugs:
        for src in (f"data/facts/{slug}.json", f"data/keywords/{slug}.json",
                    f"data/decisions/{slug}.jsonl"):
            if (FIX / src).exists():
                shutil.copy(FIX / src, root / src)
    for meta in (FIX / "data/sources").glob("*/meta.json"):
        (root / "data/sources" / meta.parent.name).mkdir(parents=True, exist_ok=True)
        shutil.copy(meta, root / "data/sources" / meta.parent.name / "meta.json")
    if extra_programme:
        cfg = read_yaml(root / "config/programmes.yaml")
        cfg["programmes"].append(extra_programme)
        (root / "config/programmes.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True),
                                                     encoding="utf-8")
    return root


# ---------- step 1: every programme in config/programmes.yaml ----------

@pytest.fixture(scope="module")
def all_built(tmp_path_factory):
    root = make_root(tmp_path_factory.mktemp("p5"), REAL_SLUGS)
    return root, {slug: build(slug, EchoRunner(), root=root) for slug in REAL_SLUGS}


@pytest.mark.parametrize("slug", REAL_SLUGS)
def test_every_programme_builds_offline_without_a_crash(all_built, slug):
    root, results = all_built
    code, summary = results[slug]
    assert code in (0, 1), summary                   # released or exception, never a crash
    out = root / "data/pages" / slug
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["status"] in ("auto_released", "exception")
    assert (out / "rationale.json").exists() and report["rationale_check"]["status"] == "pass"
    if report.get("rounds"):
        assert (out / "page.json").exists() and (out / "default.html").exists()


@pytest.mark.parametrize("slug", REAL_SLUGS)
def test_every_offline_page_keeps_the_principles(all_built, slug):
    """One primary CTA, Du, every claim with facts, no invented number (principles 1–3)."""
    root, results = all_built
    report_path = root / "data/pages" / slug / "report.json"
    assert report_path.exists(), f"{slug}: not built (see the crash test)"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report.get("rounds"), f"{slug}: no round ran ({report.get('reason')})"
    n = report.get("passed_round") or report.get("kept_round") or len(report["rounds"])
    gates = {g["name"]: g["status"] for g in report["rounds"][n - 1]["gates"]}
    for name in ("one_primary_cta", "claims_cited", "facts_allowed", "numbers_in_facts",
                 "no_proof_on_page"):
        assert gates.get(name) == "pass", (slug, name, gates.get(name))


# ---------- step 2: a sixth programme only in config/programmes.yaml ----------

MASTER = {"slug": "angewandte-testwissenschaft", "name": "Angewandte Testwissenschaft",
          "degree": "M.Sc.", "hub_url": "https://www.iu.de/master/angewandte-testwissenschaft/"}
SRC = "src_iu-de_master_angewandte-testwissenschaft"


def master_facts() -> dict:
    def f(fid, field, value, quote, model=None, **extra):
        return {"id": fid, "field": field, "value": value, "quote": quote, "source_id": SRC,
                "model": model, "status": "auto_accepted", "tier": 1, "risk": "high",
                "authority": "iu", "programme": MASTER["slug"], **extra}
    return {"programme": MASTER["slug"], "facts": [
        f("f_m_deg", "degree", "Master of Science (M.Sc.)",
          "Du schließt mit dem Master of Science (M.Sc.) ab."),
        f("f_m_price", "price", "450 €", "Regulär kostet das Fernstudium 450 € im Monat.",
          "Fernstudium", evidence={"price_kind": "regular", "markup": "<s>450 €</s>"}),
        f("f_m_dur", "duration", "24 Monate", "Das Studium dauert 24 Monate.", "Fernstudium"),
        f("f_m_recog", "state_recognition", "staatlich anerkannt",
          "Der Abschluss ist staatlich anerkannt."),
        f("f_m_adm", "admission_first_degree", "erster Hochschulabschluss",
          "Du brauchst einen ersten Hochschulabschluss mit 180 ECTS-Punkten."),
    ], "gaps": [], "rejected": []}


@pytest.fixture(scope="module")
def master_built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p5m")
    root = make_root(tmp, [], extra_programme=MASTER)
    (root / f"data/facts/{MASTER['slug']}.json").write_text(json.dumps(master_facts()),
                                                           encoding="utf-8")
    (root / "data/sources" / SRC).mkdir(parents=True)
    (root / "data/sources" / SRC / "meta.json").write_text(json.dumps(
        {"id": SRC, "url": MASTER["hub_url"], "tier": 1, "fetched_at": "2026-12-02T00:00:00Z"}),
        encoding="utf-8")
    return root, build(MASTER["slug"], EchoRunner(), root=root)


def test_a_sixth_programme_builds_from_programmes_yaml_alone(master_built):
    root, (code, summary) = master_built
    assert code in (0, 1), summary
    report = json.loads((root / "data/pages" / MASTER["slug"] / "report.json").read_text(
        encoding="utf-8"))
    page = json.loads((root / "data/pages" / MASTER["slug"] / "page.json").read_text(
        encoding="utf-8"))
    assert page["h1"].startswith("Angewandte Testwissenschaft")
    assert "M.Sc." in page["h1_subline"]               # degree from its own fact, not from code
    assert report["programme"] == MASTER["slug"]


def test_the_master_is_not_held_back_by_bachelor_admission(master_built):
    """The finding from step 2 is fixed (the user, option A, 2026-12-02): a Master's
    admission_first_degree stands in for the Abitur, so neither is a gap here."""
    root, _ = master_built
    report = json.loads((root / "data/pages" / MASTER["slug"] / "report.json").read_text(
        encoding="utf-8"))
    gaps = report["decision"]["top_fact_gaps"]
    assert "admission_abitur" not in gaps and "admission_first_degree" not in gaps
    assert "admission_abitur" not in {g["field"] for g in report["gaps"]}


def test_the_sixth_programme_needed_no_other_file(master_built):
    """Only programmes.yaml (+ its own data) differs from the repository copy of config/."""
    root, _ = master_built
    for f in (ROOT / "config").glob("*.yaml"):
        if f.name in ("programmes.yaml", "models.yaml"):    # models: faked for the test only
            continue
        assert (root / "config" / f.name).read_text(encoding="utf-8") == f.read_text(
            encoding="utf-8"), f.name
