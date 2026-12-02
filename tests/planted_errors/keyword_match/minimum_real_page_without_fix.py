# PLANTS: a keyword map of two must_appear keywords on the real Soziale Arbeit page where the second
# ("soziale arbeit handelsrecht") is not on the page: fit 50 %. Must fail keyword_minimum (75).
# result() is True when the check passes.
import json
from pathlib import Path

from pipeline.build.gates import check_keyword_fit, check_keyword_minimum, status

ROOT = Path(__file__).resolve().parents[3]


def result(tmp_path):
    html = (ROOT / "tests/fixtures/real/data/pages/soziale-arbeit/default.html").read_text(encoding="utf-8")
    page = json.loads((ROOT / "tests/fixtures/real/data/pages/soziale-arbeit/page.json").read_text(encoding="utf-8"))
    entry = {"topic": "t", "search_intent": "x", "volume": None, "volume_source": None, "priority": "secondary",
             "source": "test", "must_appear": True, "decision_id": "d_test", "target": "section"}
    km = {"programme": "soziale-arbeit", "keywords": [
        {**entry, "keyword": "soziale arbeit duales studium", "section": "hero"},
        {**entry, "keyword": "soziale arbeit handelsrecht", "section": "hero"}]}
    return status(check_keyword_minimum(check_keyword_fit(page, html, km), 75)) == "pass"
