"""Behaviour unchanged (Control 2026-12-05, code audit step 0): the offline demo build gives
byte-identical page.json, report.json, rationale and rendered HTML as tests/golden/ (build time
and temp root normalised). A planted change must fail it. Update on purpose only:
python -m tests.golden.snapshot (and review the diff)."""
import pytest

from tests.golden import snapshot as S


@pytest.fixture(scope="module")
def built():
    return S.build()


@pytest.mark.parametrize("name", sorted(S.FILES.values()))
def test_output_is_byte_identical_to_the_golden_baseline(built, name):
    want = (S.HERE / name).read_text(encoding="utf-8")
    assert built[name] == want, f"{name} changed: run python -m tests.golden.snapshot only for a deliberate change"


def test_plant_a_one_character_change_fails(built):
    want = (S.HERE / "page.json").read_text(encoding="utf-8")
    assert built["page.json"].replace("studieren", "studiren", 1) != want


def test_normalising_hides_only_time_and_root(tmp_path):
    text = '{"built_at": "2026-12-05T13:51:18+00:00", "path": "%s/x", "value": "2026-12-05"}' % tmp_path
    assert S.normalise(text, tmp_path) == '{"built_at": "<TIME>", "path": "<ROOT>/x", "value": "2026-12-05"}'
