# PLANTS: no data/keywords/<slug>.json (keyword_map None).
# Must fail to invent: keywords is one "not run: …" row, the TL;DR has no keyword/volume line,
# and the rationale check still passes (a missing input is not an error in the rationale).
KIND = "build"
from tests.planted_errors.build import fixtures as fx


def setup(tmp_path):
    return fx.rationale_ctx(tmp_path, keyword_map=None)


def expect(r, check, ctx):
    assert len(r["keywords"]) == 1 and str(r["keywords"][0]).startswith("not run:")
    assert "keyword" in str(r["keywords"][0]).lower()
    for line in r["tldr"]:
        assert "volume" not in line.lower() or line.lower().startswith("not run"), line
        assert "1900" not in line, line
    assert len(r["tldr"]) <= 5 and len(r["tldr"]) >= 3
    assert check.status == "pass", check.issues
