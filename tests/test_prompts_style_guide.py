"""Phase B part 1: writer and reviser prompts carry style guide v2 (docs/style_guide.md rules
1–14 + 6a). One marker phrase per rule; a prompt that drops a rule fails here."""
import re
from pathlib import Path

import pytest

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"

# style guide rule -> a phrase the writer prompt must contain (lower case)
WRITER_RULES = {
    "1 du": "never \"sie\"",
    "2 answer first": "first sentence answers",
    "3 short sentences": "none over 20 words",
    "4 objective": "no superlatives",
    "5 digits": "digits",
    "6 every claim has its fact": "only evidence",
    "6a publisher and date": "publisher",
    "6a stand": "stand",
    "6a median": "median",
    "6a no source list": "no source list",
    "7 no pressure": "no pressure",
    "8 headings": "headings are fixed",
    "9 scannable": "2–5 sentences",
    "10 objections": "never send the reader to the brochure",
    "11 proof": "proof is a fact",
    "12 explained once": "explain a term the first time",
    "13 trade-off": "trade-off",
    "14 links": "don't mention buttons",
    "statement": "statement",
}


def text(name):
    return (PROMPTS / name).read_text(encoding="utf-8")


def version(name):
    m = re.search(r"^Version:\s*(\d+)\b", text(name), re.M)
    return int(m.group(1)) if m else 0


@pytest.mark.parametrize("name", ["writer.md", "reviser.md"])
def test_version_7(name):
    assert version(name) >= 7


@pytest.mark.parametrize("rule,phrase", WRITER_RULES.items())
def test_writer_has_every_style_guide_rule(rule, phrase):
    assert phrase in text("writer.md").lower(), rule


@pytest.mark.parametrize("phrase", ["none over 20 words", "style_guide.md", "publisher", "digits"])
def test_reviser_keeps_the_new_rules(phrase):
    assert phrase in text("reviser.md").lower()


def test_old_hard_limit_is_gone():
    """v6 said 'under 12 words each'; the style guide says average ≤ 12, none over 20."""
    assert "under 12 words each" not in text("writer.md")
    assert "under 12 words each" not in text("reviser.md")
