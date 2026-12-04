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


def test_external_fact_without_date_is_left_to_the_facts_gate():
    """Facts (2026-12-03): the extraction gate rejects a statistic without data_as_of
    (fields with needs_data_as_of); other external facts have null on purpose. The build
    doesn't second-guess an accepted fact."""
    f = {**EXT, "quote": "Median 3.900 Euro", "source": {**EXT["source"], "data_as_of": None}}
    assert usable_facts({"facts": [f, OLD]}, {"approved"}) == [f, OLD]


def test_old_external_record_without_source_object_stays_usable():
    """Until Facts delivers the new schema, records without `source` are judged as before."""
    old_ext = {k: v for k, v in EXT.items() if k not in ("source", "statement")}
    assert usable_facts({"facts": [old_ext]}, {"approved"}) == [old_ext]


# ---------- aligned with Facts (2026-12-03): only an external NUMBER needs its date ----------

def test_external_fact_without_number_or_date_stays_usable():
    """A BERUFENET career field ("Beratung, Betreuung") has no number; it needs no Stand."""
    f = {**EXT, "source": {**EXT["source"], "data_as_of": ""}}
    assert usable_facts({"facts": [f]}, {"approved"}) == [f]


def test_writer_never_names_the_publisher_twice():
    """Facts' external statement already ends "(laut <publisher>, Stand <date>)"."""
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "prompts" / "writer.md").read_text(encoding="utf-8")
    assert "already names the publisher" in text and "never twice" in text


NEW_CAREER = ["career_pay", "career_demand", "career_future"]


def test_the_three_external_career_fields_are_in_the_career_section():
    from pipeline.build.inputs import load_build_config
    career = next(s for s in load_build_config()["sections"] if s["key"] == "why")   # career → why (2026-12-04)
    assert set(NEW_CAREER) <= set(career["fields"])


def test_plant_missing_career_stats_are_gaps_and_the_writer_gets_nothing_for_them():
    """Facts (2026-12-03): the three stay gaps until their sources are verified. A gap gives
    the section no text, never a made-up claim."""
    from pipeline.build.inputs import load_build_config, page_gaps, writer_input
    cfg = load_build_config()
    usable = usable_facts({"facts": [EXT]}, {"approved"})
    gaps = {g["field"] for g in page_gaps(usable, cfg["sections"], None)}
    assert set(NEW_CAREER) <= gaps
    payload = writer_input({"name": "X", "slug": "x"}, usable, cfg["sections"])
    career = next(s for s in payload["sections"] if s["key"] == "why")
    assert {f["field"] for f in career["facts"]} == {"career_fields"}


def test_the_three_external_career_fields_have_framing_words_ready():
    from pipeline.build.inputs import load_build_config
    cfg = load_build_config()
    new = NEW_CAREER
    ext = cfg["external_framing"]
    assert set(new) <= set(ext["fields"])
    for f in new:
        assert "laut" in [w.lower() for w in ext["require_any"][f]]


# ---------- professional_recognition (Facts da38f7f, Control 2026-12-03) ----------

def test_professional_recognition_is_in_the_recognition_section_framed_with_laut():
    from pipeline.build.inputs import load_build_config
    cfg = load_build_config()
    rec = next(s for s in cfg["sections"] if s["key"] == "recognition")
    assert "professional_recognition" in rec["fields"]
    ext = cfg["external_framing"]
    assert "professional_recognition" in ext["fields"]
    assert "laut" in [w.lower() for w in ext["require_any"]["professional_recognition"]]


def test_plant_missing_professional_recognition_is_a_gap_and_gives_no_text():
    from pipeline.build.inputs import load_build_config, page_gaps, writer_input
    cfg = load_build_config()
    usable = usable_facts({"facts": [OLD]}, {"approved"})
    assert "professional_recognition" in {g["field"] for g in page_gaps(usable, cfg["sections"], None)}
    payload = writer_input({"name": "X", "slug": "x"}, usable, cfg["sections"])
    rec = next(s for s in payload["sections"] if s["key"] == "recognition")
    assert not [f for f in rec["facts"] if f["field"] == "professional_recognition"]


def test_plant_professional_recognition_as_iu_promise_fails_external_framing():
    from pipeline.build.gates import check_external_framing, status
    from pipeline.build.inputs import load_build_config
    fact = {"id": "f_pr", "field": "professional_recognition", "authority": "external",
            "quote": "staatlich anerkannte/r Sozialarbeiter/-in", "status": "approved"}
    page = {"sections": [{"key": "recognition", "sentences": [
        {"id": "s1", "type": "fact", "fact_ids": ["f_pr"],
         "text": "Nach dem Studium bist Du staatlich anerkannte Sozialarbeiterin."}]}]}
    cfg = load_build_config()["external_framing"]
    assert status(check_external_framing(page, {"f_pr": fact}, cfg)) == "fail"
    page["sections"][0]["sentences"][0]["text"] = ("Laut Freistaat Thüringen führt der Abschluss "
                                                   "zur staatlichen Anerkennung als Sozialarbeiter/-in.")
    assert status(check_external_framing(page, {"f_pr": fact}, cfg)) == "pass"
