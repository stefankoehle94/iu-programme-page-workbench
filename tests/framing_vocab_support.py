"""Helpers for tests/test_framing_vocab.py and its planted errors: a build run where the judge
calls the title, the meta description or one sentence a claim, and the page decides whether code
may overrule that. Offline: FakeRunner from tests/test_build_loop.py."""
import copy

from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, M

# the real list pinned for config/build.yaml `framing_vocab` (user-approved wording, 2026-12-02)
VOCAB = ["infos", "kosten", "zeitmodell", "prüfung", "start", "studium", "beruf", "studieren",
         "hier", "findest", "du", "zu", "und", "dein", "alles", "über"]

KNOWN_GOOD_TITLE = "Testprogramm studieren: Infos zu Kosten, Zeitmodellen, Prüfungen und Start"
KNOWN_GOOD_META = "Hier findest Du Infos zu Kosten, Zeitmodellen, Prüfungen und Start."


class ClaimJudge(FakeRunner):
    """FakeRunner whose judge flags `flag` ids (title, meta_description, s3 ...) framing_has_claim."""

    def __init__(self, flag=("title", "meta_description"), **kw):
        super().__init__(**kw)
        self.flag = set(flag)

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if model == M["judge"]:
            for v in out["sentences"]:
                if v["id"] in self.flag:
                    v["verdict"] = "framing_has_claim"
                    v["reason"] = "claim"
        return out


def doc_with_models(*models, degree=True) -> dict:
    """fact_doc() plus usable study_models facts (one per model name)."""
    doc = fx.fact_doc()
    for name in models:
        doc["facts"].append(fx._fact(f"f_models_{name.replace(' ', '_')}", "study_models", name,
                                     f"Du kannst im {name} studieren.", "approved", name))
    if not degree:
        doc["facts"] = [f for f in doc["facts"] if f["field"] != "degree"]
    return doc


def writer_output(title=KNOWN_GOOD_TITLE, meta=KNOWN_GOOD_META, sentence=None) -> dict:
    out = fx.good_writer_output(title=title)
    out["meta_description"] = meta
    if sentence:
        cost = next(s for s in out["sections"] if s["key"] == "cost")
        cost["sentences"][0]["text"] = sentence     # sentence s2 in page order (cost is 2nd since 2026-12-03)
    return out


def run_round_one(tmp_path, *, flag=("title", "meta_description"), vocab=VOCAB, doc=None,
                  **writer_kw) -> dict:
    """Round 1 of a build where the judge flags `flag`. Returns that round's report dict."""
    cfg = copy.deepcopy(fx.build_cfg())
    if vocab is not None:
        cfg["framing_vocab"] = list(vocab)
    else:                                   # "no framing_vocab in the config" = the key is gone
        cfg.pop("framing_vocab", None)
    out = writer_output(**writer_kw)
    if doc is not None and not any(f["id"] == "f_deg" for f in doc["facts"]):
        # no degree fact: the hero sentence can't cite it (facts_allowed is a hard gate that
        # keeps the judge out of the round, and these tests are about the judge's verdict)
        out["sections"][0]["sentences"] = [fx._s("Hier siehst Du, was Dich erwartet.")]
    runner = ClaimJudge(flag=flag, writer_outputs=[out])
    result = build_page(fx.PROGRAMME, doc or fx.fact_doc(), runner, settings=fx.settings(max_rounds=1),
                        build_cfg=cfg, models=M, source_urls=fx.make_sources(tmp_path),
                        sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary())
    return result["report"]["rounds"][0]


def verdict_of(rnd: dict, sid: str) -> str:
    return next(v["verdict"] for v in rnd["judge"]["sentences"] if v["id"] == sid)


def overruled_ids(rnd: dict) -> list:
    return [o["id"] for o in rnd.get("judge_overruled") or []]


def stays_claim(rnd: dict, sid: str) -> bool:
    """True when the judge's framing_has_claim on `sid` still stands (and blocks claims_cited)."""
    return (verdict_of(rnd, sid) == "framing_has_claim" and sid not in overruled_ids(rnd)
            and "claims_cited" in rnd["failed"])
