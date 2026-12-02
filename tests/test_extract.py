"""Offline checks for pipeline/extract.py (Handover section 3.3, Phase 2).

The model runner is faked. No network, no login.
"""
import json
from pathlib import Path
import pytest
import yaml

from pipeline.extract import Extractor

ROOT = Path(__file__).parent.parent
PLANTED = Path(__file__).parent / "planted_errors"
FIELDS = [
    {"key": "price", "question": "cost", "risk": "high", "scope": "model", "label": "Preis"},
    {"key": "ects", "question": "recognition", "risk": "high", "scope": "model", "label": "ECTS"},
]
GOOD = [{"field": "price", "value": "359 €", "quote": "monatlich 359 €", "model": "vollzeit"}]


def tool_block(facts):
    return {"facts": facts}


class FakeClient:
    """Fake model runner: returns the queued answers in order; the last one repeats.
    Records every call (system, user, schema, model)."""

    def __init__(self, *responses):
        self.responses = list(responses) or [tool_block(GOOD)]
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        i = min(len(self.calls) - 1, len(self.responses) - 1)
        return self.responses[i]


def make(client, tmp_path, model="m-1", prompt="Extract facts.", name="p.md"):
    p = tmp_path / name
    p.write_text(prompt, encoding="utf-8")
    return Extractor(client, model, tmp_path / "cache", prompt_path=p)


def test_extract_returns_raws_with_source_id(tmp_path):
    ex = make(FakeClient(), tmp_path)
    out = ex.extract("src_x", "Text monatlich 359 €", FIELDS)
    assert out == [dict(GOOD[0], source_id="src_x")]


def test_empty_facts_list_is_valid(tmp_path):
    client = FakeClient(tool_block([]))
    assert make(client, tmp_path).extract("src_x", "t", FIELDS) == []
    assert len(client.calls) == 1


# ---- cache ----

def test_cache_second_call_skips_client(tmp_path):
    client = FakeClient()
    ex = make(client, tmp_path)
    a = ex.extract("src_x", "same text", FIELDS)
    b = ex.extract("src_x", "same text", FIELDS)
    assert a == b and len(client.calls) == 1
    files = list((tmp_path / "cache").rglob("*.json"))
    assert files
    for f in files:
        json.loads(f.read_text(encoding="utf-8"))


def test_cache_survives_new_extractor_instance(tmp_path):
    client = FakeClient()
    make(client, tmp_path).extract("src_x", "same text", FIELDS)
    make(client, tmp_path).extract("src_x", "same text", FIELDS)
    assert len(client.calls) == 1


def test_cache_miss_on_different_text(tmp_path):
    client = FakeClient()
    ex = make(client, tmp_path)
    ex.extract("src_x", "text one", FIELDS)
    ex.extract("src_x", "text two", FIELDS)
    assert len(client.calls) == 2


def test_cache_miss_on_different_model(tmp_path):
    client = FakeClient()
    make(client, tmp_path, model="m-1").extract("src_x", "t", FIELDS)
    make(client, tmp_path, model="m-2").extract("src_x", "t", FIELDS)
    assert len(client.calls) == 2


def test_cache_miss_on_different_prompt(tmp_path):
    client = FakeClient()
    make(client, tmp_path, prompt="Prompt A").extract("src_x", "t", FIELDS)
    make(client, tmp_path, prompt="Prompt B").extract("src_x", "t", FIELDS)
    assert len(client.calls) == 2


def test_cache_miss_on_different_fields(tmp_path):
    client = FakeClient()
    ex = make(client, tmp_path)
    ex.extract("src_x", "t", FIELDS)
    ex.extract("src_x", "t", FIELDS[:1])
    assert len(client.calls) == 2


# ---- invalid output ----

def _garbage():
    import runpy
    g = runpy.run_path(str(PLANTED / "extractor_garbage_output.py"))
    return [g["NO_TOOL_USE"], g["FACTS_NOT_LIST"], g["ITEM_MISSING_KEYS"]]


@pytest.mark.parametrize("idx", [0, 1, 2])
def test_garbage_twice_raises_after_one_retry(tmp_path, idx):
    """PLANT: invalid model output twice -> ValueError, exactly 2 calls."""
    bad = _garbage()[idx]
    client = FakeClient(bad, bad)
    with pytest.raises(ValueError):
        make(client, tmp_path).extract("src_x", "t", FIELDS)
    assert len(client.calls) == 2


@pytest.mark.parametrize("idx", [0, 1, 2])
def test_garbage_then_good_returns_result(tmp_path, idx):
    client = FakeClient(_garbage()[idx], tool_block(GOOD))
    out = make(client, tmp_path).extract("src_x", "t", FIELDS)
    assert out == [dict(GOOD[0], source_id="src_x")]
    assert len(client.calls) == 2


def test_failed_extraction_is_not_cached(tmp_path):
    bad = _garbage()[0]
    with pytest.raises(ValueError):
        make(FakeClient(bad, bad), tmp_path).extract("src_x", "t", FIELDS)
    good = FakeClient()
    make(good, tmp_path).extract("src_x", "t", FIELDS)
    assert len(good.calls) == 1


# ---- request shape ----

def test_request_has_model_and_tool_schema(tmp_path):
    client = FakeClient()
    make(client, tmp_path, model="model-abc").extract("src_x", "t", FIELDS)
    req = client.calls[0]
    assert req["model"] == "model-abc"
    assert "facts" in req["schema"]["required"]


def test_request_contains_source_text_and_field_keys(tmp_path):
    client = FakeClient()
    make(client, tmp_path).extract("src_x", "UNIQUE-SOURCE-TEXT", FIELDS)
    blob = json.dumps(client.calls[0], ensure_ascii=False, default=str)
    assert "UNIQUE-SOURCE-TEXT" in blob
    assert "price" in blob and "ects" in blob


# ---- prompt guard ----

def _names():
    cfg = yaml.safe_load((ROOT / "config" / "programmes.yaml").read_text(encoding="utf-8"))
    out = []
    for p in cfg["programmes"]:
        out += [p["name"], p["slug"]]
    return out


def test_prompt_file_exists_is_written_and_agnostic():
    p = ROOT / "prompts" / "extractor.md"
    assert p.exists()
    text = p.read_text(encoding="utf-8")
    assert "TODO" not in text and len(text.strip()) > 200, "extractor prompt is still a stub"
    low = text.lower()
    for name in _names():
        assert name.lower() not in low, f"programme name in prompt: {name}"


def test_default_prompt_sent_to_client_has_no_programme_name(tmp_path):
    client = FakeClient()
    ex = Extractor(client, "m-1", tmp_path / "cache")  # default prompt_path
    ex.extract("src_x", "generic text", FIELDS)
    blob = json.dumps(client.calls[0], ensure_ascii=False, default=str).lower()
    for name in _names():
        assert name.lower() not in blob


# ---- retryable runner errors ----

def test_retryable_error_is_retried_once(tmp_path):
    from pipeline.llm import ClaudeRetryable

    class Flaky(FakeClient):
        def __call__(self, **kw):
            self.calls.append(kw)
            if len(self.calls) == 1:
                raise ClaudeRetryable("overloaded")
            return tool_block(GOOD)
    client = Flaky()
    ex = make(client, tmp_path)
    ex.pause_s = 0
    assert ex.extract("src_x", "t", FIELDS) == [dict(GOOD[0], source_id="src_x")]
    assert len(client.calls) == 2


def test_fatal_error_is_not_retried(tmp_path):
    from pipeline.llm import ClaudeUnavailable

    class Dead(FakeClient):
        def __call__(self, **kw):
            self.calls.append(kw)
            raise ClaudeUnavailable("not logged in")
    client = Dead()
    with pytest.raises(ClaudeUnavailable):
        make(client, tmp_path).extract("src_x", "t", FIELDS)
    assert len(client.calls) == 1


def test_cache_miss_when_request_text_changes(tmp_path, monkeypatch):
    """PLANT: the model list in the request changed -> old saved answer must not be reused."""
    client = FakeClient()
    make(client, tmp_path).extract("src_x", "t", FIELDS)
    import pipeline.extract as E
    monkeypatch.setattr(E, "MODEL_NAMES", ["Nur ein Modell"])
    make(client, tmp_path).extract("src_x", "t", FIELDS)
    assert len(client.calls) == 2
