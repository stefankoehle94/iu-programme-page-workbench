"""Phase 7: event cleaning, personal-data guard, event file read/write."""
import json

import pytest

from pipeline.tracking.events import (
    EventRejected,
    append_events,
    clean_event,
    load_tracking_config,
    read_events,
)

SLUGS = {"test-prog", "other-prog"}
TS = "2026-12-01T09:00:00Z"


@pytest.fixture(scope="module")
def cfg():
    return load_tracking_config()


def view(**extra):
    base = {"event": "page_view", "page": "test-prog", "variant": "default", "view_id": "abc-123"}
    base.update(extra)
    return base


def clean(raw, cfg, **kw):
    kw.setdefault("simulated", False)
    return clean_event(raw, cfg, known_slugs=SLUGS, ts=TS, **kw)


def test_load_config_has_event_types(cfg):
    """The default config loads and lists the four event types."""
    assert set(cfg["event_types"]) == {"page_view", "scroll_depth", "section_reached", "cta_click"}


def test_event_rejected_is_value_error():
    """EventRejected can be caught as ValueError."""
    assert issubclass(EventRejected, ValueError)


def test_good_page_view_passes(cfg):
    """A plain page_view is accepted and gets ts, simulated and intent none."""
    out = clean(view(), cfg)
    assert out["ts"] == TS and out["simulated"] is False and out["intent"] == "none"


def test_output_has_only_allowed_keys(cfg):
    """The cleaned event contains no key outside the allowed set."""
    out = clean(view(intent="budget"), cfg)
    assert set(out) == {"event", "page", "variant", "intent", "view_id", "ts", "simulated"}


def test_run_id_only_when_given(cfg):
    """run_id appears in the output only if the caller passes one."""
    assert "run_id" not in clean(view(), cfg)
    assert clean(view(), cfg, run_id="sim-x-seed1", simulated=True)["run_id"] == "sim-x-seed1"


def test_simulated_flag_is_bool_from_caller(cfg):
    """The simulated flag comes from the caller, as a real bool."""
    assert clean(view(), cfg, simulated=True)["simulated"] is True


@pytest.mark.parametrize("raw", [None, [], "page_view", 5, ["event"]])
def test_non_dict_rejected(cfg, raw):
    """Anything that is not a dict is rejected."""
    with pytest.raises(EventRejected):
        clean(raw, cfg)


@pytest.mark.parametrize(
    "key", ["email", "ip", "user_agent", "referrer", "name", "simulated", "ts", "run_id", "extra"]
)
def test_unknown_or_server_keys_rejected(cfg, key):
    """Personal-data keys and server-only keys sent by the browser are rejected."""
    with pytest.raises(EventRejected):
        clean(view(**{key: "x"}), cfg)


def test_extra_field_of_other_event_rejected(cfg):
    """A page_view may not carry the depth field of another event type."""
    with pytest.raises(EventRejected):
        clean(view(depth=50), cfg)


@pytest.mark.parametrize("missing", ["event", "page", "variant", "view_id"])
def test_missing_required_common_field_rejected(cfg, missing):
    """Each required common field must be present."""
    raw = view()
    del raw[missing]
    with pytest.raises(EventRejected):
        clean(raw, cfg)


def test_unknown_event_type_rejected(cfg):
    """An event type outside the config is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="mouse_move"), cfg)


def test_unknown_page_rejected(cfg):
    """A page slug that is not known is rejected."""
    with pytest.raises(EventRejected):
        clean(view(page="nope"), cfg)


@pytest.mark.parametrize("variant", ["Default", "a b", "", "x" * 41, "a/b", "ä"])
def test_bad_variant_rejected(cfg, variant):
    """A variant outside the allowed pattern is rejected."""
    with pytest.raises(EventRejected):
        clean(view(variant=variant), cfg)


@pytest.mark.parametrize("variant", ["default", "control"])
def test_good_variant_passes(cfg, variant):
    """Variants listed in config/tracking.yaml pass."""
    assert clean(view(variant=variant), cfg)["variant"] == variant


@pytest.mark.parametrize("variant", ["v_1-b", "max_mustermann"])
def test_unlisted_variant_rejected(cfg, variant):
    """Planted: a well-formed but unlisted variant (free text) is rejected."""
    with pytest.raises(EventRejected):
        clean(view(variant=variant), cfg)


@pytest.mark.parametrize("view_id", ["", "a b", "x" * 65, "a_b", "a@b"])
def test_bad_view_id_rejected(cfg, view_id):
    """A view_id outside the allowed pattern is rejected."""
    with pytest.raises(EventRejected):
        clean(view(view_id=view_id), cfg)


def test_good_view_id_64_chars_passes(cfg):
    """A view_id of exactly 64 allowed characters passes."""
    assert clean(view(view_id="A" * 64), cfg)["view_id"] == "A" * 64


def scroll(depth):
    return view(event="scroll_depth", depth=depth)


@pytest.mark.parametrize("depth", [25, 50, 75, 100])
def test_good_scroll_depths_pass(cfg, depth):
    """Each configured scroll depth is accepted."""
    assert clean(scroll(depth), cfg)["depth"] == depth


@pytest.mark.parametrize("depth", [33, 0, 101, "50", 50.5, None, True])
def test_bad_scroll_depths_rejected(cfg, depth):
    """Depths outside the config, or not an int, are rejected."""
    with pytest.raises(EventRejected):
        clean(scroll(depth), cfg)


def test_scroll_depth_without_depth_rejected(cfg):
    """A scroll_depth event with no depth is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="scroll_depth"), cfg)


def test_good_section_passes(cfg):
    """A section key from config/build.yaml is accepted."""
    out = clean(view(event="section_reached", section="cost"), cfg)
    assert out["section"] == "cost"


def test_unlisted_section_rejected(cfg):
    """Planted: a well-formed key that is not a page section (free text) is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="section_reached", section="max_mustermann"), cfg)


@pytest.mark.parametrize("section", ["", "Fees", "a-b", "x" * 41, "a b", 5])
def test_bad_section_rejected(cfg, section):
    """A malformed section key is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="section_reached", section=section), cfg)


def test_section_missing_rejected(cfg):
    """A section_reached event with no section is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="section_reached"), cfg)


def test_good_cta_label_passes(cfg):
    """A normal CTA label is accepted."""
    out = clean(view(event="cta_click", cta_label="Infomaterial anfordern"), cfg)
    assert out["cta_label"] == "Infomaterial anfordern"


def test_cta_label_80_chars_passes_81_rejected(cfg):
    """A CTA label may have 80 characters but not 81."""
    assert clean(view(event="cta_click", cta_label="a" * 80), cfg)
    with pytest.raises(EventRejected):
        clean(view(event="cta_click", cta_label="a" * 81), cfg)


@pytest.mark.parametrize("label", [None, 5, ["x"]])
def test_cta_label_not_string_rejected(cfg, label):
    """A CTA label that is not a string is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="cta_click", cta_label=label), cfg)


def test_cta_label_missing_rejected(cfg):
    """A cta_click with no label is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="cta_click"), cfg)


@pytest.mark.parametrize("label", ["max@example.com", "01711234567", "Call 123456 now", "a@b"])
def test_personal_data_in_string_rejected(cfg, label):
    """A string with an at-sign or six digits in a row is rejected."""
    with pytest.raises(EventRejected):
        clean(view(event="cta_click", cta_label=label), cfg)


def test_five_digits_are_fine(cfg):
    """Five digits in a row are not treated as personal data."""
    assert clean(view(event="cta_click", cta_label="Top 12345"), cfg)


def test_personal_data_in_intent_rejected(cfg):
    """An at-sign in the intent field is rejected, not mapped to other."""
    with pytest.raises(EventRejected):
        clean(view(intent="max@example.com"), cfg)


def test_intent_missing_or_empty_is_none(cfg):
    """No intent, or an empty one, becomes none."""
    assert clean(view(), cfg)["intent"] == "none"
    assert clean(view(intent=""), cfg)["intent"] == "none"


def test_intent_unknown_is_other(cfg):
    """An intent not on the list is stored as other."""
    assert clean(view(intent="something-new"), cfg)["intent"] == "other"


def test_intent_known_is_kept(cfg):
    """Each configured intent is kept as is."""
    for intent in cfg["intents"]:
        assert clean(view(intent=intent), cfg)["intent"] == intent


def test_append_and_read_roundtrip(tmp_path, cfg):
    """Appended events come back from read_events in order."""
    path = tmp_path / "deep" / "dir" / "events.jsonl"
    evs = [clean(view(view_id=f"v{i}"), cfg) for i in range(3)]
    append_events(path, evs[:2])
    append_events(path, evs[2:])
    assert read_events(path) == evs


def test_append_writes_one_json_line_per_event(tmp_path, cfg):
    """The file has exactly one JSON object per line."""
    path = tmp_path / "e.jsonl"
    append_events(path, [clean(view(), cfg), clean(view(view_id="z"), cfg)])
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and all(isinstance(json.loads(x), dict) for x in lines)


def test_read_missing_file_is_empty(tmp_path):
    """A missing events file reads as an empty list."""
    assert read_events(tmp_path / "nope.jsonl") == []


def test_unknown_cta_label_stored_as_other(cfg):
    """Planted: a free-text label (e.g. a name) never reaches the log; it becomes 'other'."""
    out = clean(view(event="cta_click", cta_label="Max Mustermann"), cfg)
    assert out["cta_label"] == "other"
