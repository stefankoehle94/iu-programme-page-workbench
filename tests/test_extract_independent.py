"""Independent pages are read with their own prompt and only for the fields their host may
prove (2026-12-02): a job register is not a programme page."""
from pathlib import Path

from pipeline.facts import fields_for_source, load_fields

CFG = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["web.arbeitsagentur.de"]}},
       "independent_fields": {"web.arbeitsagentur.de": ["career_fields"]}}
FIELDS = load_fields()


def test_independent_page_gets_only_its_listed_fields():
    meta = {"url": "https://web.arbeitsagentur.de/berufenet/beruf/1", "role": "independent"}
    assert [f["key"] for f in fields_for_source(meta, FIELDS, CFG)] == ["career_fields"]


def test_iu_page_gets_every_field():
    """An IU hub page: the LLM extractor gets every field except the job statistics, which only
    official statistics prove (Phase B), and the structured basics fields (value_shape), which
    are read by rule only (pipeline/basics.py, 2026-12-04)."""
    meta = {"url": "https://www.iu.de/bachelor/x/", "programme": "x"}
    got = [f["key"] for f in fields_for_source(meta, FIELDS, CFG)]
    assert got == [f["key"] for f in FIELDS
                   if not f.get("needs_named_job") and not f.get("value_shape")]


def test_independent_prompt_exists_and_names_the_rules():
    text = (Path(__file__).resolve().parent.parent / "prompts" / "extractor_independent.md"
            ).read_text(encoding="utf-8")
    assert "word for word" in text and "never" in text.lower()
