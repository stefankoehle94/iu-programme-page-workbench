# PLANTS: no data/decisions/<slug>.jsonl (decisions []).
# Must fail to invent: every keyword reason is "not run: no decision log"; the check still passes.
KIND = "build"
from tests.planted_errors.build import fixtures as fx


def setup(tmp_path):
    return fx.rationale_ctx(tmp_path, decisions=[])


def expect(r, check, ctx):
    assert r["keywords"], "keywords rows are still there"
    for row in r["keywords"]:
        assert "not run: no decision log" in str(row["reason"]), row
    assert check.status == "pass", check.issues
