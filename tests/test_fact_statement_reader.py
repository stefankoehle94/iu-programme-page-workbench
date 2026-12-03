"""Phase B part 4: the build reads the new fact fields (docs/fact_model.md §1): statement,
source.publisher, source.data_as_of, used_in. Field names as proposed to Facts on 2026-12-03;
an old record without them keeps working (quote only)."""
from pipeline.build.inputs import _brief, usable_facts

OLD = {"id": "f1", "field": "duration", "model": None, "quote": "36 Monate", "status": "approved",
       "authority": "iu", "source_id": "s"}
NEW = {**OLD, "statement": "Das Studium dauert 36 Monate.", "used_in": ["time_model", "hero"],
       "source": {"url": "https://www.iu.de/x", "publisher": "IU Internationale Hochschule",
                  "title": "x", "retrieved_at": "2026-12-03", "data_as_of": "2026-12-03",
                  "licence": "IU"}}
EXT = {"id": "f2", "field": "career_fields", "model": None, "quote": "Beratung, Betreuung",
       "status": "approved", "authority": "external", "statement": "Typische Felder sind Beratung.",
       "source": {"url": "https://web.arbeitsagentur.de/x", "publisher": "Bundesagentur für Arbeit",
                  "data_as_of": "2025"}}


def test_old_record_has_no_new_keys():
    b = _brief(OLD)
    assert b["quote"] == "36 Monate" and b.get("statement") is None and "publisher" not in b


def test_statement_goes_to_the_writer():
    assert _brief(NEW)["statement"] == "Das Studium dauert 36 Monate."


def test_iu_fact_gets_no_publisher_line():
    """IU facts need no credit in the sentence; only outside-world facts name their publisher."""
    assert "publisher" not in _brief(NEW)


def test_external_fact_carries_publisher_and_date():
    b = _brief(EXT)
    assert b["publisher"] == "Bundesagentur für Arbeit" and b["data_as_of"] == "2025"


def test_plant_external_fact_without_date_is_not_usable():
    bad = {**EXT, "source": {**EXT["source"], "data_as_of": ""}}
    assert usable_facts({"facts": [bad, OLD]}, {"approved"}) == [OLD]


def test_old_external_record_without_source_object_stays_usable():
    """Until Facts delivers the new schema, records without `source` are judged as before."""
    old_ext = {k: v for k, v in EXT.items() if k not in ("source", "statement")}
    assert usable_facts({"facts": [old_ext]}, {"approved"}) == [old_ext]
