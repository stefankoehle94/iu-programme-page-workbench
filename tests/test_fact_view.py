"""Inputs › Facts in the new fact format (docs/fact_model.md §1; on main since 2026-12-03):
one row per usable fact = its statement, its source (publisher, date, link) and where the page
uses it. Facts are read, never written; a field the record lacks says so, nothing is invented."""
from app.fact_view import fact_rows, section_names

OK = ("approved", "auto_accepted")      # config/build.yaml allowed_statuses

SECTIONS = [{"key": "hero", "heading": None, "fields": ["degree"]},
            {"key": "cost", "heading": "Was kostet das Studium?", "fields": ["price"]},
            {"key": "time_model", "heading": "Passt das Studium in mein Leben?", "fields": ["duration", "price"]}]

F_NEW = {"id": "f1", "field": "price", "status": "auto_accepted", "value": "329 €",
         "statement": "Regulär kostet das Studium 329 € im Monat.",
         "source": {"url": "https://www.iu.de/bachelor/x/", "publisher": "IU Internationale Hochschule",
                    "retrieved_at": "2026-12-02", "data_as_of": None, "quote": "329 €"},
         "used_in": ["cost", "time_model"], "owner": "hub"}
F_EXT = {"id": "f2", "field": "career_pay", "status": "approved", "value": "3.900 €",
         "statement": "Laut Entgeltatlas (Stand 2024) liegt der Median bei 3.900 €.",
         "source": {"url": "https://web.arbeitsagentur.de/entgeltatlas/", "publisher": "Bundesagentur für Arbeit",
                    "retrieved_at": "2026-12-03", "data_as_of": "2024"},
         "used_in": [], "owner": "independent"}
F_OLD = {"id": "f3", "field": "duration", "status": "auto_accepted", "value": "36 Monate",
         "url": "https://www.iu.de/bachelor/x/"}
F_REJ = {**F_NEW, "id": "f4", "status": "rejected"}


def test_section_names_use_the_page_headings():
    assert section_names(SECTIONS) == {"hero": "Top of the page", "cost": "Was kostet das Studium?",
                                       "time_model": "Passt das Studium in mein Leben?"}


def test_usable_fact_shows_statement_source_and_where_it_is_used():
    rows = fact_rows([F_NEW], {"price": "Price"}, SECTIONS, OK)
    assert rows == [{"Field": "Price", "Study model": "all models",
                     "Statement": "Regulär kostet das Studium 329 € im Monat.",
                     "Source": "IU Internationale Hochschule · read 2026-12-02",
                     "Link": "https://www.iu.de/bachelor/x/",
                     "Used in": "Was kostet das Studium? · Passt das Studium in mein Leben?"}]


def test_external_fact_shows_its_data_date():
    r = fact_rows([F_EXT], {}, SECTIONS, OK)[0]
    assert r["Source"] == "Bundesagentur für Arbeit · data as of 2024 · read 2026-12-03"
    assert r["Used in"] == "not on the overview page"


def test_plant_old_record_says_not_recorded_never_invents():
    """PLANT: a fact from before the new format has no statement; never make one up."""
    r = fact_rows([F_OLD], {}, SECTIONS, OK)[0]
    assert r["Statement"] == "not recorded (older fact: Rebuild fills it)"
    assert r["Source"] == "publisher not recorded" and r["Link"] == "https://www.iu.de/bachelor/x/"
    assert r["Used in"] == "not recorded"


def test_plant_only_usable_facts_are_listed():
    """PLANT: a rejected fact is never shown as a page fact."""
    assert [r["Statement"] for r in fact_rows([F_REJ, F_NEW], {}, SECTIONS, OK)] == [F_NEW["statement"]]


def test_junk_records_are_skipped():
    assert fact_rows([None, "x", {"status": "approved"}], {}, SECTIONS, OK) == [
        {"Field": "", "Study model": "all models",
         "Statement": "not recorded (older fact: Rebuild fills it)",
         "Source": "not recorded", "Link": "", "Used in": "not recorded"}]


from tests.test_sixth_programme import SLUG, _run, root  # noqa: E402,F401


def test_facts_tab_shows_the_new_format(root):  # noqa: F811
    import json
    (root / "data/facts" / f"{SLUG}.json").write_text(json.dumps(
        {"facts": [F_NEW, F_OLD, F_REJ], "gaps": [], "rejected": []}), encoding="utf-8")
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    inputs = next(e for e in at.expander if e.proto.label == "Inputs")
    frames = [d.value for d in inputs.dataframe]
    table = next(df for df in frames if "Statement" in df.columns)
    assert list(table.columns) == ["Field", "Study model", "Statement", "Source", "Link", "Used in"]
    assert F_NEW["statement"] in set(table["Statement"]) and len(table) == 2   # rejected left out


def test_plant_only_web_links_are_clickable():
    """PLANT (review): a javascript:, data: or brief:// address is never a link."""
    for bad in ("javascript:alert(1)", "data:text/html,x", "brief://brief-x"):
        f = {**F_NEW, "source": {**F_NEW["source"], "url": bad}}
        assert fact_rows([f], {}, SECTIONS, OK)[0]["Link"] == ""


def test_study_model_tells_rows_of_one_field_apart():
    a = {**F_NEW, "model": "vollzeit"}
    b = {**F_NEW, "id": "f9", "model": None}
    assert [r["Study model"] for r in fact_rows([a, b], {}, SECTIONS, OK)] == ["vollzeit", "all models"]


def test_fact_not_found_again_is_marked():
    r = fact_rows([{**F_NEW, "not_refound": True}], {}, SECTIONS, OK)[0]
    assert r["Source"].endswith("not found again on the last read")


def test_plant_no_allowed_statuses_shows_nothing():
    """PLANT (review): without the config rule no fact is shown as usable."""
    assert fact_rows([F_NEW], {}, SECTIONS, ()) == []
