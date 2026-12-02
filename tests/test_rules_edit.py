"""app.rules: logged edits of rule files and rule examples."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from app.rules import EDITABLE, add_rule_example, save_rule_file

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "root"
    for rel in EDITABLE.values():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, root / rel)
    return root, tmp_path / "log.jsonl"


def test_editable_keys():
    want = {"style_guide": "docs/style_guide.md", "glossary": "docs/glossary.yaml",
            "text_rules": "config/text_rules.yaml", "keywords": "config/keywords.yaml",
            "page_blueprint": "docs/page_blueprint.md", "seo_rules": "docs/seo_rules.md"}
    for k, v in want.items():
        assert EDITABLE[k] == v


def test_save_ok_writes_and_logs(env):
    root, log = env
    old = (root / "docs/style_guide.md").read_text(encoding="utf-8")
    rec = save_rule_file(root, "style_guide", old + "\nNeue Zeile\n", "why", log)
    assert "Neue Zeile" in (root / "docs/style_guide.md").read_text(encoding="utf-8")
    line = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert {"at", "who", "key", "path", "reason", "diff"} <= set(line)
    assert line["who"] == "user" and line["key"] == "style_guide"
    assert "+Neue Zeile" in line["diff"] and isinstance(rec, dict)


def test_save_valid_yaml_glossary_ok(env):
    root, log = env
    save_rule_file(root, "glossary", "forbidden:\n  - {term: A, use_instead: B}\n", "r", log)
    assert yaml.safe_load((root / "docs/glossary.yaml").read_text())["forbidden"][0]["term"] == "A"


def _rejects(env, key, text, reason="because"):
    root, log = env
    path = root / EDITABLE.get(key, "docs/style_guide.md")
    before = path.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        save_rule_file(root, key, text, reason, log)
    assert path.read_text(encoding="utf-8") == before
    assert not log.exists() or log.read_text(encoding="utf-8") == ""


def test_plant_unknown_key(env):
    """PLANT: key not in EDITABLE."""
    _rejects(env, "../../etc/passwd", "x")


@pytest.mark.parametrize("reason", ["", "   ", None])
def test_blank_reason_allowed_and_still_logged(env, reason):
    """Stefan 2026-12-02: no "why this change?" field. Who and the diff are still logged."""
    root, log = env
    save_rule_file(root, "style_guide", "changed\n", reason, log)
    line = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert line["who"] == "user" and "+changed" in line["diff"] and line["reason"] == ""


def test_plant_invalid_yaml(env):
    """PLANT: broken YAML in a .yaml file."""
    _rejects(env, "keywords", "pages: [unclosed\n  - : :")


@pytest.mark.parametrize("missing", ["formal_address", "pressure_phrases", "banned_phrases",
                                     "cta", "readability", "seo"])
def test_plant_text_rules_missing_section(env, missing):
    """PLANT: text_rules without one required section."""
    root, _ = env
    d = yaml.safe_load((root / "config/text_rules.yaml").read_text(encoding="utf-8"))
    del d[missing]
    _rejects(env, "text_rules", yaml.safe_dump(d, allow_unicode=True))


def test_plant_glossary_entry_without_term(env):
    """PLANT: forbidden entry lacks 'term'."""
    _rejects(env, "glossary", "forbidden:\n  - {use_instead: B}\n")


def test_plant_no_change(env):
    """PLANT: new text equals the old text."""
    root, _ = env
    _rejects(env, "style_guide", (root / "docs/style_guide.md").read_text(encoding="utf-8"))


# ---------- examples ----------

def test_add_example_creates_file(tmp_path):
    p = tmp_path / "ex.yaml"
    rec = add_rule_example(p, "du", "Wir beraten Sie gern.", "fail", "mid-sentence Sie")
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert len(data) == 1 and data[0]["check"] == "du" and data[0]["who"] == "user"
    assert {"check", "text", "expect", "reason", "who", "at"} <= set(rec)


def test_add_example_appends(tmp_path):
    p = tmp_path / "ex.yaml"
    add_rule_example(p, "du", "a b", "pass", "r")
    add_rule_example(p, "glossary", "c d", "warn", "r")
    assert len(yaml.safe_load(p.read_text(encoding="utf-8"))) == 2


@pytest.mark.parametrize("args", [
    ("sie", "t", "fail", "r"),     # PLANT: unknown check
    ("du", "t", "maybe", "r"),     # PLANT: unknown expect
    ("du", "  ", "fail", "r"),     # PLANT: empty text
])
def test_plant_bad_example(tmp_path, args):
    """PLANT: bad check, bad expect, empty text."""
    p = tmp_path / "ex.yaml"
    with pytest.raises(ValueError):
        add_rule_example(p, *args)
    assert not p.exists()


# ---------- fixes from code review (written before the fix) ----------
from app.rules import update_word_list


def wl(env, **kw):
    root, log = env
    args = dict(list_name="pressure_phrases", action="add", phrase="sofort zuschlagen",
                example="Jetzt sofort zuschlagen!", expect="fail", reason="new pressure phrase")
    args.update(kw)
    return update_word_list(root, log, root / "examples.yaml", **args)


def test_word_list_add_keeps_comments(env):
    """Adding a phrase keeps every comment in text_rules.yaml."""
    root, _ = env
    before = (root / "config/text_rules.yaml").read_text(encoding="utf-8")
    wl(env)
    after = (root / "config/text_rules.yaml").read_text(encoding="utf-8")
    comments = [l for l in before.splitlines() if l.strip().startswith("#")]
    assert all(c in after for c in comments)
    assert "sofort zuschlagen" in yaml.safe_load(after)["pressure_phrases"]
    assert len(yaml.safe_load((root / "examples.yaml").read_text())) == 1


def test_word_list_remove(env):
    root, _ = env
    wl(env, action="remove", phrase="limitiert", example="Das Angebot ist limitiert.",
       expect="pass")
    assert "limitiert" not in yaml.safe_load(
        (root / "config/text_rules.yaml").read_text())["pressure_phrases"]


@pytest.mark.parametrize("kw", [
    {"phrase": "  "},                                   # PLANT: empty phrase
    {"phrase": "limitiert"},                            # PLANT: add a phrase already there
    {"action": "remove", "phrase": "gibt es nicht"},    # PLANT: remove a missing phrase
    {"list_name": "abbreviations"},                     # PLANT: not an editable block list
    {"expect": "pass"},                                 # PLANT: example contradicts the new rule
])
def test_plant_word_list_rejected_nothing_written(env, kw):
    """PLANT: any failed word-list change writes neither rule file, example nor log."""
    root, log = env
    rules_before = (root / "config/text_rules.yaml").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        wl(env, **kw)
    assert (root / "config/text_rules.yaml").read_text(encoding="utf-8") == rules_before
    assert not (root / "examples.yaml").exists()
    assert not log.exists()


def test_plant_keywords_wrong_shape(env):
    """PLANT: keywords.yaml pages must map slug -> list of strings."""
    _rejects(env, "keywords", "pages:\n  x: just-a-string\n")


def test_plant_text_rules_list_not_strings(env):
    """PLANT: a word list holding a non-string entry."""
    root, _ = env
    d = yaml.safe_load((root / "config/text_rules.yaml").read_text(encoding="utf-8"))
    d["pressure_phrases"] = [{"a": 1}]
    _rejects(env, "text_rules", yaml.safe_dump(d, allow_unicode=True))



def test_example_without_reason_is_fine(tmp_path):
    rec = add_rule_example(tmp_path / "ex.yaml", "du", "Du kannst starten.", "pass", "")
    assert rec["reason"] == ""


def test_glossary_text_edit_keeps_sources_and_notes(env):
    """PLANT (earlier bug): saving the glossary must not drop source, note, status, comments."""
    root, log = env
    real = (Path(__file__).parent.parent / "docs" / "glossary.yaml").read_text(encoding="utf-8")
    (root / "docs" / "glossary.yaml").write_text(real, encoding="utf-8")
    edited = real.replace("status:", "status:", 1) + "\n# one more comment\n"
    save_rule_file(root, "glossary", edited, "", log)
    saved = (root / "docs" / "glossary.yaml").read_text(encoding="utf-8")
    for token in ("source", "status", "#"):
        assert saved.count(token) >= real.count(token)
