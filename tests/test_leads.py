"""Mock lead capture (spec §4.7; plan W1): one adapter, data/leads/<programme>.jsonl, every
entry "mock": true, nothing leaves the computer, the client address is never stored."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from pipeline.serve import leads
from pipeline.util import read_yaml

REPO = Path(__file__).resolve().parents[1]
GOOD = {"interest": "Fernstudium", "first_name": "Test", "last_name": "Eintrag",
        "email": "test@example.test", "phone": "", "finder_answers": {"zeit": "Teilzeit"}}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [{"slug": "zz-test", "name": "Test"}]}), encoding="utf-8")
    return tmp_path


def _lines(root):
    f = root / "data/leads/zz-test.jsonl"
    return [json.loads(x) for x in f.read_text("utf-8").splitlines()] if f.exists() else []


def test_save_lead_writes_jsonl_with_mock_true(root):
    out = leads.save_lead("zz-test", GOOD, root=root)
    (line,) = _lines(root)
    assert line == out and out["mock"] is True and out["programme"] == "zz-test"
    assert set(out) == {"at", "programme", "interest", "first_name", "last_name", "email",
                        "phone", "finder_answers", "mock", "token"}
    assert out["finder_answers"] == {"zeit": "Teilzeit"}


@pytest.mark.parametrize("email", ["", "   ", None])
def test_lead_rejects_empty_email(root, email):
    with pytest.raises(leads.LeadRejected):
        leads.save_lead("zz-test", {**GOOD, "email": email}, root=root)
    assert _lines(root) == []


def test_lead_rejects_bad_email_and_unknown_programme(root):
    with pytest.raises(leads.LeadRejected):
        leads.save_lead("zz-test", {**GOOD, "email": "no-at-sign"}, root=root)
    with pytest.raises(leads.LeadRejected):
        leads.save_lead("../etc", GOOD, root=root)
    with pytest.raises(leads.LeadRejected):
        leads.save_lead("not-a-programme", GOOD, root=root)
    with pytest.raises(leads.LeadRejected):
        leads.save_lead("zz-test", {**GOOD, "first_name": "x" * 500}, root=root)
    assert _lines(root) == [] and not (root / "data/leads/not-a-programme.jsonl").exists()


def test_lead_never_stores_ip(root):
    leads.save_lead("zz-test", {**GOOD, "ip": "203.0.113.7", "remote_addr": "203.0.113.7",
                                "client_address": ["203.0.113.7", 5555]}, root=root)
    text = (root / "data/leads/zz-test.jsonl").read_text("utf-8")
    assert "203.0.113.7" not in text and "ip" not in _lines(root)[0]


def test_same_lead_twice_is_stored_once(root):
    leads.save_lead("zz-test", GOOD, root=root)
    leads.save_lead("zz-test", dict(GOOD), root=root)
    assert len(_lines(root)) == 1


def test_adapter_from_settings(root):
    s = read_yaml(root / "config/settings.yaml")
    assert s["leads"]["adapter"] == "mock" and s["leads"]["path"] == "data/leads"
    s["leads"]["adapter"] = "cms"
    (root / "config/settings.yaml").write_text(yaml.safe_dump(s), encoding="utf-8")
    with pytest.raises(ValueError, match="adapter"):
        leads.save_lead("zz-test", GOOD, root=root)
    assert _lines(root) == []


def test_new_phone_is_a_new_entry(root):
    leads.save_lead("zz-test", GOOD, root=root)
    leads.save_lead("zz-test", {**GOOD, "phone": "0123"}, root=root)
    leads.save_lead("zz-test", {**GOOD, "finder_answers": {"zeit": "Vollzeit"}}, root=root)
    assert len(_lines(root)) == 3


def test_known_lead_with_a_broken_settings_file_is_false(root):
    (root / "config/settings.yaml").write_text("leads: [unclosed\n  - : :", encoding="utf-8")
    assert leads.known_lead(root, "zz-test", "a" * 32) is False
