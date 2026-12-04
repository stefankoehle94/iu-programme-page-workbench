"""Shared fixtures for the Phase 4 page-build tests (tests/test_build_*.py).

Made-up programme "testprogramm", made-up facts, no network, no model calls.
Every helper returns fresh copies, so tests and planted errors can change them freely.
"""
import copy
import json
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[3]

PROGRAMME = {"slug": "testprogramm", "name": "Testprogramm", "degree": "B.A."}
ALLOWED = {"approved", "auto_accepted"}

GOOD_SRC = "src_iu-de_bachelor_testprogramm"
BLOCKED_SRC = "src_blog-example_x"
SOURCE_META = {
    GOOD_SRC: {"id": GOOD_SRC, "url": "https://www.iu.de/bachelor/testprogramm/", "tier": 1},
    # meta.json claims tier 1, but the host is blocked: the gate must go by the URL.
    BLOCKED_SRC: {"id": BLOCKED_SRC, "url": "https://blog.example/x/", "tier": 1},
}
SOURCES_CFG = {
    "tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": []}, 3: {"domains": []}},
    "blocked": {"domains": ["blog.example"]},
}
EMPTY_GLOSSARY = {"preferred": [], "forbidden": []}

QUESTION_SECTIONS = ["admission", "cost", "time_model", "recognition", "career", "content"]

# Models given to build_page. The fake runner tells the agents apart by these names.
MODELS = {"writer": "fake-writer", "judge": "fake-judge", "reviser": "fake-reviser"}


def _fact(fid, field, value, quote, status, model=None, source_id=GOOD_SRC):
    f = {"id": fid, "field": field, "value": value, "quote": quote, "source_id": source_id,
         "model": model, "risk": "high", "tier": 1, "programme": "testprogramm",
         "status": status}
    if field == "price":   # IU · 2's price gate marks the regular amount (2026-12-02)
        f["evidence"] = {"price_kind": "regular", "markup": f"<s>{value}</s>"}
    return f


def fact_doc() -> dict:
    """One fact per status, plus one approved fact from a blocked host."""
    return {"programme": "testprogramm", "facts": [
        _fact("f_deg", "degree", "B.A.",
              "Du schließt Dein Studium mit dem Bachelor of Arts (B.A.) ab.", "approved"),
        _fact("f_abitur", "admission_abitur", "Abitur oder Fachabitur",
              "Zugang mit Abitur oder Fachabitur.", "approved"),
        _fact("f_price_fern", "price", "359 €",
              "Regulär kostet das Fernstudium 359 € im Monat.", "auto_accepted", "Fernstudium"),
        _fact("f_price_dual", "price", "699 €",
              "Im Dualen Studium zahlst Du 699 € im Monat.", "approved", "Duales Studium"),
        _fact("f_dur", "duration", "36, 48 oder 72 Monate",
              "Das Studium dauert 36, 48 oder 72 Monate.", "approved", "Fernstudium"),
        _fact("f_recog", "state_recognition", "staatlich anerkannt",
              "Der Abschluss ist staatlich anerkannt.", "approved"),
        _fact("f_career", "career_fields", "Beratung, Betreuung und Leitung in sozialen Einrichtungen",
              "Du arbeitest in Beratung, Betreuung und Leitung in sozialen Einrichtungen.", "approved"),
        _fact("f_nc", "nc", "ohne NC", "Es gibt keinen NC.", "needs_review"),
        _fact("f_conflict", "trial_month", "1 Monat",
              "Du testest 1 Monat lang.", "conflict"),
        _fact("f_rejected", "ects", "180 ECTS", "Das Studium umfasst 180 ECTS.", "rejected"),
        _fact("f_blocked", "accreditation", "akkreditiert",
              "Der Studiengang ist akkreditiert.", "approved", source_id=BLOCKED_SRC),
    ]}


def facts_by_id(doc=None) -> dict:
    return {f["id"]: f for f in (doc or fact_doc())["facts"]}


def make_sources(tmp_path: Path) -> dict:
    """Write tmp_path/<source_id>/meta.json for the good and the blocked host.

    Returns source_urls (source_id -> url), read back from the meta.json files.
    """
    for sid, meta in SOURCE_META.items():
        (tmp_path / sid).mkdir(parents=True, exist_ok=True)
        (tmp_path / sid / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return {d.name: json.loads((d / "meta.json").read_text(encoding="utf-8"))["url"]
            for d in sorted(tmp_path.iterdir()) if (d / "meta.json").exists()}


def real_build_cfg() -> dict:
    return yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))


def legacy_cfg() -> dict:
    """The overview sections before the basics redesign (2026-12-04), frozen in
    legacy_sections.yaml: the loop is config-driven, so the long-standing loop tests keep this
    set and test the loop; the new set has its own tests (tests/test_basics_*.py)."""
    return yaml.safe_load((Path(__file__).parent / "legacy_sections.yaml").read_text(encoding="utf-8"))


def legacy_build_cfg() -> dict:
    """config/build.yaml with the legacy section set, CTA places, end section and fact box."""
    cfg, old = real_build_cfg(), legacy_cfg()
    cfg["sections"] = old["sections"]
    cfg["cta"] = {**cfg["cta"], "places": old["cta_places"],
                  "secondary": {**cfg["cta"]["secondary"], "places": old["cta_secondary_places"]}}
    cfg["end_section"] = "next_step"
    cfg["section_aliases"] = {}
    cfg["fact_box"] = {**cfg.get("fact_box", {}), "show": True}
    cfg["basics"] = False
    rg = dict(cfg.get("rationale_guidelines") or {})
    rg["next_step"] = rg.pop("contact", rg.get("next_step"))
    cfg["rationale_guidelines"] = rg
    return cfg


def build_cfg() -> dict:
    """The legacy config without the "content" section (Phase 4b step 3). The fixture page was
    written for the 5 original questions; step 3 has its own tests on real_build_cfg()."""
    cfg = legacy_build_cfg()
    cfg["sections"] = [s for s in cfg["sections"] if s["key"] != "content"]
    return cfg


def settings(**override) -> dict:
    s = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
    s.update(override)
    return s


# ---------- the known-good writer output and page ----------

def _s(text, fact_ids=None):
    return {"text": text, "type": "fact" if fact_ids else "framing", "fact_ids": list(fact_ids or [])}


def good_writer_output(title="Testprogramm studieren: Zugang, Kosten, Dauer") -> dict:
    """What a perfect writer returns for fact_doc(): no ids, no headings, no tables."""
    return {
        "title": title,
        "meta_description": "Alle wichtigen Infos zum Studium: Zugang, Kosten und Dauer. "
                            "Du siehst, was zu Dir passt.",
        "sections": [
            # config order (the user, 2026-12-03): hero, cost, admission, time_model, …
            {"key": "hero", "sentences": [_s("Du schließt das Studium mit dem Abschluss B.A. ab.", ["f_deg"])]},
            {"key": "cost", "sentences": [_s("Hier siehst Du die Kosten."),
                                          _s("Regulär kostet das Fernstudium 359 € im Monat.", ["f_price_fern"])]},
            {"key": "admission", "sentences": [_s("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]},
            {"key": "time_model", "sentences": [_s("Das Studium dauert 36, 48 oder 72 Monate.", ["f_dur"])]},
            {"key": "recognition", "sentences": [_s("Der Abschluss ist staatlich anerkannt.", ["f_recog"])]},
            {"key": "career", "sentences": [
                _s("Du kannst in sozialen Einrichtungen beraten, betreuen und leiten.", ["f_career"])]},
            {"key": "next_step", "sentences": [_s("Lies in Ruhe nach, was zu Dir passt.")]},
        ],
    }


def good_page() -> dict:
    """The page.json the code builds from good_writer_output() (ids, headings, tables, CTA)."""
    cfg = build_cfg()
    heading = {s["key"]: s["heading"] for s in cfg["sections"]}
    out, n = good_writer_output(), 0
    sections = []
    for sec in out["sections"]:
        sents = []
        for s in sec["sentences"]:
            n += 1
            sents.append({"id": f"s{n}", **s})
        sections.append({"key": sec["key"], "heading": heading[sec["key"]], "sentences": sents, "table": []})
    cost = next(s for s in sections if s["key"] == "cost")
    cost["table"] = [
        {"model": "Fernstudium", "field": "price", "label": "Regulärer Preis pro Monat",
         "value": "359 €", "fact_id": "f_price_fern"},
        {"model": "Duales Studium", "field": "price", "label": "Regulärer Preis pro Monat",
         "value": "699 €", "fact_id": "f_price_dual"},
    ]
    return {"programme": "testprogramm", "title": out["title"],
            "meta_description": out["meta_description"], "h1": "Testprogramm studieren",
            "sections": sections, "cta": dict(cfg["cta"])}


def sentence(page: dict, sid: str) -> dict:
    return next(s for sec in page["sections"] for s in sec["sentences"] if s["id"] == sid)


def edit_sentence(page: dict, sid: str, **changes) -> dict:
    """Copy of page with sentence `sid` changed (text, type, fact_ids)."""
    page = copy.deepcopy(page)
    sentence(page, sid).update(changes)
    return page


def fact_sentences(page: dict) -> list[dict]:
    return [s for sec in page["sections"] for s in sec["sentences"] if s["type"] == "fact"]


# ---------- judge answers ----------

def judge_ok(page: dict, overrides: dict | None = None, coverage="yes") -> dict:
    """Judge output for `page`: every fact sentence supported, framing ok, all questions covered."""
    overrides = overrides or {}
    sents = []
    for sec in page["sections"]:
        for s in sec["sentences"]:
            default = "supported" if s["type"] == "fact" else "framing_ok"
            sents.append({"id": s["id"], "verdict": overrides.get(s["id"], default), "reason": "ok"})
    return {"tone": [], "sentences": sents,
            "coverage": [{"section": k, "answer": coverage, "reason": "ok"} for k in QUESTION_SECTIONS]}


# ---------- html tampering (for the CTA planted errors) ----------

def remove_cta(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(attrs={"data-cta": "primary"}):
        tag.decompose()
    return str(soup)


def duplicate_cta(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find(attrs={"data-cta": "primary"})
    tag.insert_after(copy.copy(tag))
    return str(soup)


# ---------- references on the page (Phase 4b step 1) ----------

FETCHED_AT = "2026-12-01T20:17:02Z"          # shown on the page as 01.12.2026

# 30 distinct words, so a cut at 25 words is easy to see.
LONG_WORDS = [f"wort{i}" for i in range(1, 31)]
LONG_QUOTE = "Das Studium bietet " + " ".join(LONG_WORDS) + " und vieles mehr."   # > 25 words


def source_info() -> dict:
    """source_id -> meta.json dict (url, fetched_at), as render() gets it from the command."""
    return {sid: {**meta, "fetched_at": FETCHED_AT} for sid, meta in SOURCE_META.items()}


def long_quote_fact(fid="f_long", field="career_fields") -> dict:
    return _fact(fid, field, "viele Möglichkeiten", LONG_QUOTE, "approved")


def facts_with_long_quote() -> dict:
    """facts_by_id() plus f_long (quote has more than 25 words)."""
    facts = facts_by_id()
    facts["f_long"] = long_quote_fact()
    return facts


# An IU quote may hold what our own text must never say: a banned phrase and a formal "Sie".
IU_QUOTE_FORBIDDEN = "Studiere 100% flexibel, denn Sie können Ihr Tempo selbst wählen."


def facts_with_iu_wording() -> dict:
    """facts_by_id() plus f_flex whose quote has '100% flexibel' and a mid-sentence 'Sie'."""
    facts = facts_by_id()
    facts["f_flex"] = _fact("f_flex", "time_model_flex", "flexibel", IU_QUOTE_FORBIDDEN, "approved")
    return facts


def page_citing(fact_id: str, sid="s7") -> dict:
    """good_page() where sentence `sid` (a fact sentence) cites `fact_id` as well."""
    page = copy.deepcopy(good_page())
    sentence(page, sid)["fact_ids"] = list(sentence(page, sid)["fact_ids"]) + [fact_id]
    return page


def render_with_sources(page=None, facts=None, urls=None) -> str:
    from pipeline.build.render import render
    urls = urls or {sid: m["url"] for sid, m in SOURCE_META.items()}
    return render(page or good_page(), facts or facts_by_id(), urls, source_info())


def sources_soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def source_entries(soup: BeautifulSoup) -> list:
    sec = soup.find("section", class_="sources")
    return sec.find_all("li") if sec else []


# ---------- fact box "Kurz und knapp" (Phase 4b step 2) ----------

FIELD_LABELS = {"degree": "Abschluss", "study_models": "Angebotene Studienmodelle",
                "duration": "Studiendauer je Zeitmodell",
                "price": "Regulärer Preis pro Monat", "ects": "ECTS-Punkte"}


def facts_with_ects() -> dict:
    """facts_by_id() plus f_ects_fern: approved, cited by nothing but the fact box."""
    facts = facts_by_id()
    facts["f_ects_fern"] = _fact("f_ects_fern", "ects", "180 ECTS",
                                 "Das Studium umfasst 180 ECTS-Punkte.", "approved", "Fernstudium")
    return facts


def _box(fid, field, model, value):
    return {"field": field, "label": FIELD_LABELS[field], "model": model, "value": value,
            "fact_id": fid}


def good_fact_box() -> list:
    """Fact box for facts_with_ects(): order by config fields, then model name."""
    return [_box("f_deg", "degree", None, "B.A."),
            _box("f_dur", "duration", "Fernstudium", "36, 48 oder 72 Monate"),
            _box("f_price_dual", "price", "Duales Studium", "699 €"),
            _box("f_price_fern", "price", "Fernstudium", "359 €"),
            _box("f_ects_fern", "ects", "Fernstudium", "180 ECTS")]


def good_page_with_fact_box() -> dict:
    page = copy.deepcopy(good_page())
    page["fact_box"] = good_fact_box()
    return page


# ---------- "no check passes without its input" (spec 2026-12-02) ----------

# A glossary that has a forbidden term (one the good page never uses): the glossary check can run.
CLEAN_GLOSSARY = {"preferred": [], "forbidden": [{"term": "Billigstudium", "use_instead": "Studium"}]}


def keyword_entry(keyword, target="head", must_appear=True, **extra) -> dict:
    """One keyword-map entry in the shape of data/keywords/<slug>.json."""
    return {"keyword": keyword, "topic": "test", "search_intent": "informational",
            "target": target, "section": None if target == "head" else target, "priority": 1,
            "source": "test", "must_appear": must_appear, "volume": None, "volume_source": None,
            "decision_id": "d_test", **extra}


def keyword_map(entries=None) -> dict:
    """Keyword map whose must_appear keywords are all on good_page() at their target."""
    if entries is None:
        entries = [keyword_entry("Testprogramm", "head"),       # title, h1
                   keyword_entry("Zugang", "head"),             # title
                   keyword_entry("Abitur", "admission"),
                   keyword_entry("fernstudium", "cost")]        # case-insensitive
    return {"programme": "testprogramm", "decided_at": "2026-12-02", "keywords": entries}


def page_without_sentences() -> dict:
    """good_page() with every sentence, table and fact removed: nothing to check."""
    page = copy.deepcopy(good_page())
    for sec in page["sections"]:
        sec["sentences"], sec["table"] = [], []
    page["h1_fact_ids"], page["fact_box"] = [], []
    return page


def judge_framing_only(page: dict) -> dict:
    """A judge answer that holds verdicts for framing text only: no fact verdict at all."""
    return {"tone": [], "sentences": [{"id": "title", "verdict": "framing_ok", "reason": "ok"}],
            "coverage": []}


# ---------- keywords in the text + FAQ (Phase 4b step 4) ----------

FAQ_Q_ADMISSION = "Kann ich Testprogramm ohne Abitur studieren?"
FAQ_Q_COST = "Was kostet das Studium Testprogramm?"
FAQ_HEADING = "Häufige Fragen"
FAQ_SECTION = {"key": "faq", "heading": FAQ_HEADING, "question": False, "fields": []}


def faq_build_cfg() -> dict:
    """build_cfg() with the FAQ section (before next_step) and no_keyword_stuffing required,
    whether or not config/build.yaml has them yet."""
    cfg = build_cfg()
    if "faq" not in [s["key"] for s in cfg["sections"]]:
        i = [s["key"] for s in cfg["sections"]].index("next_step")
        cfg["sections"].insert(i, dict(FAQ_SECTION))
    if "no_keyword_stuffing" not in cfg["required_checks"]:
        cfg["required_checks"] = list(cfg["required_checks"]) + ["no_keyword_stuffing"]
    return cfg


def faq_keyword_entries() -> list:
    """Two FAQ keywords (the question is the keyword); target faq, topic section = admission/cost."""
    return [keyword_entry(FAQ_Q_ADMISSION, "faq", section="admission", topic="admission"),
            keyword_entry(FAQ_Q_COST, "faq", section="cost", topic="cost")]


def keyword_map_faq() -> dict:
    """keyword_map_primary() plus the two FAQ keywords. All of them are on good_page_faq()."""
    return keyword_map_primary(faq_keyword_entries())


def good_writer_output_faq() -> dict:
    """good_writer_output() plus two FAQ answers, each with a fact sentence."""
    out = good_writer_output()
    out["faq"] = [
        {"question": FAQ_Q_ADMISSION,
         "sentences": [_s("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]},
        {"question": FAQ_Q_COST,
         "sentences": [_s("Regulär kostet das Fernstudium 359 € im Monat.", ["f_price_fern"])]},
    ]
    return out


def good_page_faq(out=None) -> dict:
    """The page.json the code builds from good_writer_output_faq(): FAQ section before
    next_step, sentence ids in page order (faq = s8, s9; next_step = s10)."""
    cfg, out, base = faq_build_cfg(), out or good_writer_output_faq(), good_page()
    by_key = {s["key"]: s for s in out["sections"]}
    old = {s["key"]: s for s in base["sections"]}
    sections, n = [], 0
    for sec in cfg["sections"]:
        sents, entry = [], {"key": sec["key"], "heading": sec["heading"]}
        if sec["key"] == "faq":
            entry["faq"] = []
            for q in out.get("faq") or []:
                ids = []
                for s in q["sentences"]:
                    n += 1
                    sents.append({"id": f"s{n}", **s})
                    ids.append(f"s{n}")
                entry["faq"].append({"question": q["question"], "sentence_ids": ids})
        else:
            for s in (by_key.get(sec["key"]) or {}).get("sentences") or []:
                n += 1
                sents.append({"id": f"s{n}", **s})
        entry["sentences"] = sents
        entry["table"] = copy.deepcopy((old.get(sec["key"]) or {}).get("table") or [])
        sections.append(entry)
    return {**copy.deepcopy(base), "sections": sections}


def render_faq(page=None) -> str:
    from pipeline.build.render import render
    urls = {sid: m["url"] for sid, m in SOURCE_META.items()}
    return render(page or good_page_faq(), facts_by_id(), urls, source_info(), faq_build_cfg())


def page_with_repeated_keyword(keyword="Studienstart", times=4, section="admission") -> dict:
    """good_page_faq() where `section` gets `times` extra framing sentences that each hold
    `keyword` once (the heading and the other sentences don't hold it)."""
    page = copy.deepcopy(good_page_faq())
    sec = next(s for s in page["sections"] if s["key"] == section)
    n = max(int(s["id"][1:]) for x in page["sections"] for s in x["sentences"])
    for i in range(times):
        sec["sentences"].append({"id": f"s{n + 1 + i}", "text": f"{keyword} ist bei Dir flexibel.",
                                 "type": "framing", "fact_ids": []})
    return page


# ---------- "Why this page" rationale (spec section '"Why this page" rationale') ----------
# Helpers only. build_rationale / check_rationale live in pipeline/build/rationale.py.

KW_DECISION_IDS = ["d_kw_1", "d_kw_2", "d_kw_3", "d_kw_4"]
DROPPED_KEYWORD = "Testprogramm Gehalt"
MAIN_KEYWORD_VOLUME = 1900
REJECT_REASON = "Quote not found word for word on the allowed page: the fact is rejected."


def keyword_map_with_decisions(volume=MAIN_KEYWORD_VOLUME) -> dict:
    """keyword_map() whose entries point at logged decisions d_kw_1..d_kw_4 (see decision_log()).
    The first entry is the primary keyword and has a search volume; the others have none."""
    m = keyword_map()
    for i, (entry, did) in enumerate(zip(m["keywords"], KW_DECISION_IDS)):
        entry["decision_id"] = did
        entry["priority"] = "primary" if i == 0 else "secondary"
        entry["volume"] = volume if i == 0 else None
        entry["volume_source"] = "dataforseo" if i == 0 else "none"
    return m


def _decision(did, step, subject, action, reason, evidence=None, **extra) -> dict:
    """One decision-log line in the format of pipeline/decisions.py."""
    return {"at": "2026-12-02T00:55:23Z", "slug": "testprogramm", "step": step, "subject": subject,
            "action": action, "reason": reason, "evidence": evidence or {}, "who": "pipeline",
            "id": did, **extra}


def decision_log() -> list:
    """A small log for testprogramm: 4 keyword picks (ids match keyword_map_with_decisions()),
    2 fact accepts and 1 merge (routine), a fact reject, a fact gap, a seo skip, a seo drop."""
    return [
        _decision("d_kw_1", "seo", "Testprogramm", "pick",
                  "Picked as primary: backed by usable fact(s) for degree; search intent "
                  "informational; volume 1900.", {"priority": "primary", "volume": 1900}),
        _decision("d_kw_2", "seo", "Zugang", "pick",
                  "Picked as secondary: backed by usable fact(s) for admission_abitur; "
                  "no search volume data.", {"priority": "secondary"}),
        _decision("d_kw_3", "seo", "Abitur", "pick",
                  "Picked as secondary: the admission question uses this word; "
                  "no search volume data.", {"priority": "secondary"}),
        _decision("d_kw_4", "seo", "fernstudium", "pick",
                  "Picked as secondary: the cost section names the study model; "
                  "no search volume data.", {"priority": "secondary"}),
        _decision("d_acc_1", "facts", "f_deg", "accept",
                  "All checks pass: quote word for word on an allowed page."),
        _decision("d_acc_2", "facts", "f_abitur", "accept",
                  "All checks pass: quote word for word on an allowed page."),
        _decision("d_mrg_1", "facts", "f_nc", "merge",
                  "Same meaning as 'ohne NC'; kept that version."),
        _decision("d_rej_1", "facts", "f_rejected", "reject", REJECT_REASON),
        _decision("d_gap_1", "facts", "field:next_degree", "gap",
                  "No accepted fact for Weiterführender Abschluss (not found in sources)."),
        _decision("d_skip_1", "seo", "iu testprogramm", "skip",
                  "Backed by facts but ranked below the limits for this page."),
        _decision("d_drop_1", "seo", DROPPED_KEYWORD, "drop",
                  "No longer picked: it is not a candidate any more.",
                  {"previous_decision": "d_kw_old"}),
    ]


def facts_all_unusable() -> dict:
    """fact_doc() without any fact whose status is allowed: the build ends as an exception."""
    doc = fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f["status"] not in ALLOWED]
    return doc


_KEEP = object()


def rationale_ctx(tmp_path, *, keyword_map=_KEEP, decisions=_KEEP, doc=None) -> dict:
    """The nine inputs of build_rationale for a finished build of testprogramm, made with the
    FakeRunner (tests/test_build_loop.py). Defaults: known-good page, keyword map with decision
    ids, the decision_log(). Pass keyword_map=None or decisions=[] for a missing input."""
    from tests.test_build_loop import FakeRunner, run     # late import: that module imports us
    km = keyword_map_with_decisions() if keyword_map is _KEEP else keyword_map
    result = run(FakeRunner(), doc=doc, tmp_path=tmp_path, keyword_map=km)
    return {"slug": "testprogramm", "report": {**result["report"], "status": result["status"]},
            "page": result["page"], "fact_doc": doc or fact_doc(), "keyword_map": km,
            "decisions": decision_log() if decisions is _KEEP else decisions,
            "build_cfg": build_cfg(), "settings": settings()}


def rationale_for(ctx: dict) -> dict:
    from pipeline.build.rationale import build_rationale
    return build_rationale(ctx["slug"], ctx["report"], ctx["page"], ctx["fact_doc"],
                           ctx["keyword_map"], ctx["decisions"], ctx["build_cfg"], ctx["settings"])


def rationale_inputs_text(ctx: dict) -> str:
    """All input data as one text: what check_rationale compares numbers against."""
    return "\n".join(json.dumps(ctx[k], ensure_ascii=False, sort_keys=True, default=str)
                     for k in ("report", "page", "fact_doc", "keyword_map", "decisions",
                               "build_cfg", "settings"))


# ---------- keyword variants + keyword minimum (spec section "Keyword variants + keyword minimum") ----------
# Helpers only; the checks live in pipeline/build/gates.py (keyword_fit, keyword_placement,
# keyword_minimum). The code-built H1 of the fixture build is "Testprogramm studieren".

KW_PRIMARY = "Testprogramm studieren"     # on good_page(): title and H1
KW_VARIANT = "Testprogramm Bachelor"      # first close variant: on the page nowhere
KW_NEVER_ON_PAGE = "Raumfahrttechnik"


def primary_entry(keyword=KW_PRIMARY, **extra) -> dict:
    return keyword_entry(keyword, "title", section="head", priority="primary", **extra)


def variant_entry(keyword=KW_VARIANT, **extra) -> dict:
    return keyword_entry(keyword, "h1", section="head", priority="primary_variant", **extra)


def keyword_map_primary(extra=(), variant=True) -> dict:
    """keyword_map() plus a primary (target title) and, by default, variant 1 (target h1).
    All entries are fine on good_page(): the H1 holds the primary, so the variant counts."""
    entries = keyword_map()["keywords"] + [primary_entry()] + ([variant_entry()] if variant else [])
    return keyword_map(entries + list(extra))


def set_head(html: str, *, title=None, h1=None, meta=None) -> str:
    """Copy of the rendered html with title / H1 text / meta description replaced."""
    soup = BeautifulSoup(html, "html.parser")
    if title is not None:
        soup.title.string = title
    if h1 is not None:
        tag = soup.find("h1")
        tag.clear()
        tag.append(h1)
    if meta is not None:
        soup.find("meta", attrs={"name": "description"})["content"] = meta
    return str(soup)


def keyword_poor_writer_output() -> dict:
    """good_writer_output() whose title lacks the primary keyword and 'Zugang'. With
    keyword_loop_map() that is 4 of 6 must_appear keywords found (66.7 %): placement and
    minimum both fail."""
    out = good_writer_output(title="Alle Infos zum Studium")
    # The meta must not hold "Zugang" either: an old "head" target reads title + H1 + meta.
    out["meta_description"] = "Alle wichtigen Infos zum Studium. Du siehst, was zu Dir passt."
    return out


def keyword_loop_map() -> dict:
    """6 must_appear keywords, all reachable by good_writer_output(): Testprogramm (head),
    primary (title), variant (h1, found through the primary in the H1), 'Zugang' (head),
    Abitur, fernstudium."""
    return keyword_map_primary([])     # keyword_map() already holds Testprogramm, Zugang, Abitur, fernstudium


def kw_build_cfg(min_fit=75) -> dict:
    """build_cfg() with keyword_placement and keyword_minimum required, keywords.min_fit set and
    a guidelines mapping, whether or not config/build.yaml has them yet (like faq_build_cfg)."""
    cfg = build_cfg()
    cfg["required_checks"] = list(cfg["required_checks"]) + [
        c for c in ("keyword_placement", "keyword_minimum") if c not in cfg["required_checks"]]
    cfg["keywords"] = {**(cfg.get("keywords") or {}), "min_fit": min_fit}
    if not cfg.get("guidelines"):
        row = [{"doc": "docs/seo_rules.md", "contains": TITLE_RULE_START}]
        cfg["guidelines"] = {k: list(row) for k in
                             ("keyword_fit", "keyword_placement", "keyword_minimum", "keywords")}
    return cfg


TITLE_RULE_START = "Primary keyword in `<title>`"


# ---------- outside-world facts in the text (spec section "Outside-world facts in the text") ----------
# Helpers only. The gate check_external_framing lives in pipeline/build/gates.py.
# The fact doc has no "authority" key by default; the new cases add it. A fact without an
# authority key counts as "not external" (nothing to check).

EXT_SRC = "src_web-arbeitsagentur-de_berufenet_beruf_x"
EXT_URL = "https://web.arbeitsagentur.de/berufenet/beruf/x"
EXT_FACT_ID = "f_ext_career"
GOOD_EXTERNAL_SENTENCE = "Typische Arbeitsfelder von Sozialarbeiter*innen sind Beratung und Betreuung."

# What the spec puts in config/build.yaml (the dict that run_gates gets as external_framing=).
EXTERNAL_FRAMING_CFG = {
    "fields": ["career_fields", "public_funding"],
    "require_any": ["typisch"],
    "forbid": ["IU", "Absolvent", "nach dem Studium", "nach Deinem Studium", "Du wirst", "danach"],
}


def external_cfg(**override) -> dict:
    """Fresh copy of the spec's external_framing config, with keys replaced."""
    cfg = copy.deepcopy(EXTERNAL_FRAMING_CFG)
    cfg.update(override)
    return cfg


def external_fact(fid=EXT_FACT_ID, field="career_fields", authority="external") -> dict:
    """An outside-world fact from an independent host (tier 2)."""
    f = _fact(fid, field, "Beratung und Betreuung",
              "Sozialarbeiter*innen arbeiten in der Beratung und Betreuung.", "approved",
              source_id=EXT_SRC)
    f["authority"] = authority
    return f


def facts_with_external(**kw) -> dict:
    """facts_by_id() plus the external career fact."""
    facts = facts_by_id()
    facts[EXT_FACT_ID] = external_fact(**kw)
    return facts


def doc_with_external(**kw) -> dict:
    doc = fact_doc()
    doc["facts"].append(external_fact(**kw))
    return doc


def sources_cfg_with_external() -> dict:
    cfg = copy.deepcopy(SOURCES_CFG)
    cfg["tiers"][2]["domains"] = list(cfg["tiers"][2]["domains"]) + ["web.arbeitsagentur.de"]
    return cfg


def make_sources_with_external(tmp_path: Path) -> dict:
    """make_sources() plus the independent source (returns source_id -> url)."""
    urls = make_sources(tmp_path)
    urls[EXT_SRC] = EXT_URL
    return urls


def page_with_career_sentence(text=GOOD_EXTERNAL_SENTENCE, fact_ids=(EXT_FACT_ID,), page=None) -> dict:
    """good_page() (or `page`) where the career sentence s6 says `text` and cites `fact_ids`."""
    return edit_sentence(page or good_page(), "s6", text=text, fact_ids=list(fact_ids), type="fact")


def page_with_faq_answer(text, fact_ids=(EXT_FACT_ID,)) -> dict:
    """good_page_faq() where the first FAQ answer (s8) says `text` and cites `fact_ids`."""
    return edit_sentence(good_page_faq(), "s8", text=text, fact_ids=list(fact_ids), type="fact")


def writer_output_with_career(text, fact_ids=(EXT_FACT_ID,)) -> dict:
    """good_writer_output() whose career sentence says `text` and cites `fact_ids`."""
    out = good_writer_output()
    career = next(s for s in out["sections"] if s["key"] == "career")
    career["sentences"] = [_s(text, list(fact_ids))]
    return out


def box_entry(field, model, value, fid=None) -> dict:
    """One fact-box entry for study_models() tests."""
    return _box(fid or f"f_{field}_{(model or 'none').replace(' ', '_')}", field, model, value)


def facts_with_ects_doc() -> dict:
    """fact_doc() plus the approved Fernstudium ECTS fact (so the fact box has all five fields)."""
    doc = fact_doc()
    doc["facts"].append(_fact("f_ects_fern", "ects", "180 ECTS",
                              "Das Studium umfasst 180 ECTS-Punkte.", "approved", "Fernstudium"))
    return doc


def model_gap(field, model, reason="no accepted fact for this study model") -> dict:
    """One row of fact_doc["model_gaps"] (shape from the IU · 2 branch, commit c428538)."""
    return {"field": field, "model": model, "label": field, "reason": reason}


def gate_cfg() -> dict:
    """run_gates kwargs every full-page test needs since the headings gate (2026-12-02): the
    build config and the programme name. Without them `headings` is not_run (never a pass)."""
    return {"build_cfg": build_cfg(), "programme_name": PROGRAMME["name"]}


# Gates that are "not run" by design on a page without what they check (external_framing:
# no sentence cites an outside-world fact; links: the page has no page-tree links). Full-page
# tests don't count that as a problem.
NOT_APPLICABLE_OK = {"external_framing", "links"}


def counts(g) -> bool:
    """A gate result (CheckResult or report dict) that counts against a known-good page: a
    fail, or a not_run of any gate except the ones in NOT_APPLICABLE_OK."""
    name = g["name"] if isinstance(g, dict) else g.name
    st = (g.get("status") if isinstance(g, dict) else getattr(g, "status", None)) or (
        "pass" if (g["passed"] if isinstance(g, dict) else g.passed) else "fail")
    return st == "fail" or (st == "not_run" and name not in NOT_APPLICABLE_OK)
