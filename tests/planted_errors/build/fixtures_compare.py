"""Helpers for the Phase 5 comparison tests (tests/test_compare.py, tests/planted_errors/compare/).

Made-up programmes, made-up "old pages", no network, no model. The new page is the Phase 4 known-good
fixture page. Every helper returns fresh copies.
"""
import copy
import json
import re
import shutil
from pathlib import Path

import yaml

from tests.planted_errors.build import fixtures as fx
from pipeline.util import read_yaml

ROOT = fx.ROOT
QUESTIONS = ["admission", "cost", "time_model", "recognition", "career"]

# Helper config (the real one is pinned separately). Terms are chosen so that each one is on the
# known-good fixture page only in its own section (not in the navigation labels).
COMPARE_CFG = {
    "questions": {
        "admission": ["Abitur", "Zugangsvoraussetzung"],
        "cost": ["€", "Euro"],
        "time_model": ["Monate", "Semester"],
        "recognition": ["anerkannt", "akkreditiert"],
        "career": ["Einrichtungen", "Berufsfeld"],
    },
    "cta_terms": ["anfordern", "bewerben", "anmelden", "Beratung"],
}


def cfg() -> dict:
    """What score_page receives as cfg: the build config with the helper `compare` block."""
    c = fx.build_cfg()
    c["compare"] = copy.deepcopy(COMPARE_CFG)
    return c


def rules() -> dict:
    from pipeline.checks.text import load_rules
    return load_rules()


def good_html() -> str:
    return fx.render_with_sources()


def good_report() -> dict:
    """A report.json the way build writes it: every claim judged supported."""
    page = fx.good_page()
    trace = [{"id": s["id"], "where": sec["key"], "type": s["type"], "text": s["text"],
              "facts": [], "judge": {"verdict": "supported" if s["type"] == "fact" else "framing_ok",
                                     "reason": "ok"}}
             for sec in page["sections"] for s in sec["sentences"]]
    return {"programme": "testprogramm", "status": "auto_released", "gaps": [], "trace": trace,
            "decision": {"status": "auto_released", "reason": "", "top_fact_gaps": [],
                         "not_run": [], "note": ""}}


def report_with_unsupported(n=1) -> dict:
    r = good_report()
    done = 0
    for t in r["trace"]:
        if t["type"] == "fact" and done < n:
            t["judge"] = {"verdict": "unsupported", "reason": "planted: the quote does not say this"}
            done += 1
    assert done == n, "fixture page has too few fact sentences"
    return r


def good_fact_doc() -> dict:
    d = fx.fact_doc()
    d["conflicts"] = []
    return d


def fact_doc_with_conflict() -> dict:
    d = good_fact_doc()
    d["conflicts"] = [{"field": "duration", "model": "Fernstudium", "values": ["36 Monate", "48 Monate"],
                       "fact_ids": ["f_a", "f_b"]}]
    return d


def strip_claim_markup(html: str) -> str:
    """The good page as an 'old page' would look: no data-sentence-id, no data-fact-ids, no data-cta."""
    return re.sub(r'\sdata-(sentence-id|fact-ids|cta)="[^"]*"', "", html)


def remove_terms(html: str, terms) -> str:
    for t in terms:
        html = re.sub(re.escape(t), "", html, flags=re.I)
    return html


def second_primary_cta(html: str, label="Jetzt bewerben") -> str:
    """A second primary CTA with a different label (so it is a second, distinct next step)."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find(attrs={"data-cta": "primary"})
    new = copy.copy(tag)
    new.string = label
    tag.insert_after(new)
    return str(soup)


def old_page_html(extra_body="", cta_links=("Jetzt bewerben",), title="Altes Programm Bachelor | IU",
                  h1s=1, robots="") -> str:
    """A small made-up 'old iu.de page': no claim markup, no data-cta, links only."""
    links = "".join(f'<a href="/x{i}">{label}</a>' for i, label in enumerate(cta_links))
    heads = "".join(f"<h1>Altes Programm {i}</h1>" for i in range(h1s))
    meta_r = f'<meta name="robots" content="{robots}">' if robots else ""
    return (f'<html lang="de"><head><title>{title}</title>'
            '<meta name="description" content="Das Studium für Dich und Deine Zukunft in Deutschland.">'
            f'{meta_r}</head><body>{heads}<p>Du kannst mit Abitur starten. Das Studium kostet 359 € im '
            'Monat und dauert 36 Monate. Der Abschluss ist staatlich anerkannt. Du arbeitest später in '
            f'sozialen Einrichtungen.</p>{extra_body}{links}</body></html>')


# ---------- a project root in tmp_path ----------

PROGRAMMES = [   # deliberately not alphabetical: output must follow this order
    {"slug": "zweitprogramm", "name": "Zweitprogramm", "degree": "B.A.",
     "hub_url": "https://www.iu.de/bachelor/zweitprogramm/"},
    {"slug": "testprogramm", "name": "Testprogramm", "degree": "B.A.",
     "hub_url": "https://www.iu.de/bachelor/testprogramm/"},
]


def make_root(tmp_path: Path, *, built=("testprogramm",), report=None, html=None,
              fact_doc=None, old_html=None, programmes=None) -> Path:
    root = Path(tmp_path)
    shutil.copytree(ROOT / "config", root / "config")
    (root / "docs").mkdir(exist_ok=True)
    shutil.copy(ROOT / "docs" / "glossary.yaml", root / "docs" / "glossary.yaml")
    progs = programmes or PROGRAMMES
    (root / "config/programmes.yaml").write_text(yaml.safe_dump({"programmes": progs}), encoding="utf-8")
    build_yaml = read_yaml(root / "config/build.yaml")
    build_yaml["compare"] = copy.deepcopy(COMPARE_CFG)
    (root / "config/build.yaml").write_text(yaml.safe_dump(build_yaml, allow_unicode=True), encoding="utf-8")
    for p in progs:
        sid = f"src_iu-de_bachelor_{p['slug']}"
        d = root / "data/sources" / sid
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps({"id": sid, "url": p["hub_url"], "tier": 1,
                                                 "programme": p["slug"], "role": "hub"}), encoding="utf-8")
        (d / "snapshot.html").write_text(old_html or old_page_html(), encoding="utf-8")
        if p["slug"] in built:
            out = root / "data/pages" / p["slug"]
            out.mkdir(parents=True)
            (out / "default.html").write_text(html or good_html(), encoding="utf-8")
            (out / "report.json").write_text(json.dumps(report or good_report()), encoding="utf-8")
            (root / "data/facts").mkdir(exist_ok=True)
            (root / "data/facts" / f"{p['slug']}.json").write_text(
                json.dumps(fact_doc or good_fact_doc()), encoding="utf-8")
    return root


def exception_report(reason, top_fact_gaps=()) -> dict:
    r = good_report()
    r["status"] = "exception"
    r["reason"] = reason
    r["decision"] = {"status": "exception", "reason": reason, "top_fact_gaps": list(top_fact_gaps),
                     "not_run": [], "note": "", "diagnosis": []}
    return r


GAP_ONLY_REASON = ("no pass after 3 rounds; kept round 3 (failed gates: top_facts; not run: none; "
                   "score 90.0, target 80)")
OTHER_REASON = ("no pass after 3 rounds; kept round 3 (failed gates: claims_cited, top_facts; "
                "not run: none; score 87.2, target 80)")
