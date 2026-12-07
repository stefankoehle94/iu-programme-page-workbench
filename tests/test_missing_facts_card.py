"""ONE missing-facts card before Write (the user 2026-12-04: "Why are you not properly doing the
research, and asking about specific things you are missing?"): each missing top fact is a
question with its own answer field. An answer becomes a brief fact under the default role;
an empty answer or an outside-world fact stays a gap (never invented); then the build goes on."""
import shutil
from pathlib import Path

import pytest
import yaml

from app import briefs, missing_facts
from pipeline.decisions import append_decision, load_decisions, open_exceptions

REPO = Path(__file__).resolve().parents[1]
FIELDS = [{"key": "price", "label": "Preis", "authority": "iu", "question": "Regulärer Preis?"},
          {"key": "duration", "label": "Dauer", "authority": "iu", "question": "Dauer?"},
          {"key": "state_recognition", "label": "Staatliche Anerkennung",
           "authority": "external", "question": "Staatlich anerkannt?"}]


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    for f in ("fact_fields.yaml", "briefs.yaml", "settings.yaml"):
        shutil.copy(REPO / "config" / f, tmp_path / "config" / f)
    (tmp_path / "config/programmes.yaml").write_text(yaml.safe_dump(
        {"programmes": [{"slug": "zz", "name": "Z", "degree": "B.Sc.", "hub_url": ""}]}), "utf-8")
    return tmp_path


def _card(root):
    return append_decision(root / "data/decisions", "zz", step="facts", subject="run:facts",
                           action="exception", exception_kind="missing_facts",
                           reason="Missing facts before writing: Preis, Dauer",
                           evidence={"fields": FIELDS})


def test_answers_become_brief_facts_under_the_default_role(root):
    e = _card(root)
    out = missing_facts.apply(root, "zz", e, {"price": "299 € im Monat", "duration": ""}, who="user")
    b = briefs.load_brief(root, "zz")
    assert b["fields"]["price"] == [{"model": None, "text": "299 € im Monat"}]
    assert b["provided_by"] == briefs.default_role(root) == "IU Produktmanagement"
    assert "duration" not in b["fields"] and "state_recognition" not in b["fields"]
    assert out["saved"] == ["price"] and out["gaps"] == ["duration"]   # outside facts: never accepted


def test_plant_empty_and_outside_facts_stay_gaps_the_build_accepts(root):
    from pipeline.build.loop import accepted_gaps
    e = _card(root)
    missing_facts.apply(root, "zz", e, {"price": "299 €", "state_recognition": "ja"}, who="user")
    b = briefs.load_brief(root, "zz")
    assert "state_recognition" not in b["fields"]          # an outside claim is never a brief fact
    dec = load_decisions(root / "data/decisions", "zz")
    got = {a["field"] for a in accepted_gaps(dec, "zz", ["duration", "state_recognition", "price"])}
    assert got == {"duration"}                             # the agents keep researching the rest
    assert all(x["who"] == "user" for x in dec if x["action"] == "resolve")
    assert [e["exception_kind"] for e in open_exceptions(dec)] == []   # card + skipped gaps closed


def test_answer_adds_to_an_existing_brief(root):
    briefs.save_brief(root / "data/briefs", {
        "programme": "zz", "name": "Z", "degree": "B.Sc.", "provided_by": "IU Marketing",
        "provided_at": "2026-12-01", "fields": {"degree": [{"model": None, "text": "B.Sc."}]},
        "images": {"mode": "none"}}, yaml.safe_load((root / "config/fact_fields.yaml").read_text()))
    missing_facts.apply(root, "zz", _card(root), {"price": "299 €"}, who="user")
    b = briefs.load_brief(root, "zz")
    assert set(b["fields"]) == {"degree", "price"}
    assert missing_facts.role_for(root, "zz") == "IU Marketing"     # the brief's own role


def test_plant_a_bad_answer_saves_nothing(root):
    e = _card(root)
    with pytest.raises(ValueError):
        missing_facts.apply(root, "zz", e, {"price": "x" * 2000}, who="user")
    assert briefs.load_brief(root, "zz") is None
    assert open_exceptions(load_decisions(root / "data/decisions", "zz"))


def test_default_role_comes_from_config(root):
    assert briefs.default_role(root) == "IU Produktmanagement"
    cfg = root / "config/briefs.yaml"
    cfg.write_text(cfg.read_text().replace("default_provided_by: IU Produktmanagement",
                                           "default_provided_by: Max Mustermann"))
    assert briefs.default_role(root) == "IU Produktmanagement"     # plant: not a role -> first role

def test_plant_an_answered_gap_is_never_accepted_as_a_gap(root):
    from pipeline.build.loop import accepted_gaps
    gap = append_decision(root / "data/decisions", "zz", step="facts", subject="field:price",
                          action="exception", exception_kind="top_fact_gap",
                          reason="Top fact missing: Preis.", evidence={"field": "price"})
    missing_facts.apply(root, "zz", _card(root), {"price": "299 €", "duration": "6 Semester"},
                        who="user")
    dec = load_decisions(root / "data/decisions", "zz")
    assert "price" not in {a["field"] for a in accepted_gaps(dec, "zz", ["price"])}
    assert gap["id"] in {e["id"] for e in open_exceptions(dec)}


# ---------- the card in the Workbench ----------

from tests.test_sixth_programme import MAIN, SLUG, NAME, _run, _text  # noqa: E402
from tests.test_sixth_programme import root as six_root  # noqa: E402,F401


def _ui(six_root, monkeypatch, **qp):  # noqa: F811
    from streamlit.testing.v1 import AppTest
    from app import data as appdata
    started = []
    monkeypatch.setattr(appdata, "start_run", lambda runs, kind, args: started.append(args) or True)
    append_decision(six_root / "data/decisions", SLUG, step="facts", subject="field:price",
                    action="exception", exception_kind="top_fact_gap",
                    reason="Top fact missing: Preis.", evidence={"field": "price"})
    append_decision(six_root / "data/decisions", SLUG, step="facts", subject="run:facts",
                    action="exception", exception_kind="missing_facts",
                    reason="Missing facts before writing: Preis, Staatliche Anerkennung",
                    evidence={"fields": [FIELDS[0], FIELDS[2]]})
    at = AppTest.from_file(MAIN, default_timeout=60)
    for k, v in qp.items():
        at.query_params[k] = v
    at.run()
    assert not at.exception, at.exception
    return at, started


def test_overview_shows_one_card_with_a_field_per_question(six_root, monkeypatch):  # noqa: F811
    at, _ = _ui(six_root, monkeypatch, screen="pages")
    assert [t.label for t in at.text_input if t.key.startswith("mf-")] == ["Regulärer Preis?"]
    t = _text(at)
    assert "Staatlich anerkannt?" in t and "official source can prove it" in t
    gap = next(e for e in load_decisions(six_root / "data/decisions", SLUG)
               if e.get("exception_kind") == "top_fact_gap")
    assert not [b for b in at.button if gap["id"] in (b.key or "")]   # folded into the one card
    assert not [b for b in at.button if b.label in ("Resolve", "Close as known gap")]


def test_saving_the_card_saves_the_answer_and_starts_the_build(six_root, monkeypatch):  # noqa: F811
    at, started = _ui(six_root, monkeypatch, screen="pages")
    next(t for t in at.text_input if t.key.startswith("mf-")).input("299 € im Monat")
    next(b for b in at.button if b.label == "Save and build").click()
    at.run()
    b = briefs.load_brief(six_root, SLUG)
    assert b["fields"]["price"][-1]["text"] == "299 € im Monat"
    assert started and started[-1][-2:] == ["--programme", SLUG]


def test_plant_a_card_never_repeats_its_own_sentence():
    from app.exception_view import card_html
    s = "Research is not good enough to go on: the programme's hub page is not saved intact"
    html = card_html({"recommendation": "Decide.", "missing": s, "about": "x · overview page",
                      "why_lines": [s], "why_not": s, "ways": ["Approve"]}, title=s)
    visible = html.split("<details")[0]
    assert s not in visible and "all the pipeline recorded" in visible
    other = card_html({"missing": "Price has no source.", "why_lines": ["The hub is old."],
                       "about": "x"}, title="Not released")
    assert "Price has no source." in other and "The hub is old." in other


def test_plant_a_second_submit_is_refused_and_an_answer_replaces_the_old_row(root):
    e = _card(root)
    missing_facts.apply(root, "zz", e, {"price": "299 €"}, who="user")
    with pytest.raises(ValueError, match="already answered"):
        missing_facts.apply(root, "zz", e, {"price": "299 €"}, who="user")
    missing_facts.apply(root, "zz", _card(root), {"price": "319 €"}, who="user")
    assert briefs.load_brief(root, "zz")["fields"]["price"] == [{"model": None, "text": "319 €"}]


def test_plant_a_broken_brief_is_never_overwritten(root):
    (root / "data/briefs").mkdir(parents=True)
    (root / "data/briefs/zz.yaml").write_text("fields: [unclosed", "utf-8")
    with pytest.raises(ValueError, match="can't be read"):
        missing_facts.apply(root, "zz", _card(root), {"price": "299 €"}, who="user")
    assert (root / "data/briefs/zz.yaml").read_text("utf-8") == "fields: [unclosed"


def test_who_is_required():
    import inspect
    assert inspect.signature(missing_facts.apply).parameters["who"].default is inspect.Parameter.empty
