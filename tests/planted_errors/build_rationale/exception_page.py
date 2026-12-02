# PLANTS: an exception build with no usable facts: page None, no rounds, no trace.
# Must fail to invent a page: sections is a "not run: …" row, but tldr (with the exception
# reason) and checks are still written, and the rationale check passes.
KIND = "build"
from tests.planted_errors.build import fixtures as fx


def setup(tmp_path):
    ctx = fx.rationale_ctx(tmp_path, doc=fx.facts_all_unusable())
    assert ctx["page"] is None
    return ctx


def expect(r, check, ctx):
    assert len(r["sections"]) == 1 and str(r["sections"][0]).startswith("not run:")
    assert r["tldr"] and len(r["tldr"]) <= 5
    assert any("no facts with an allowed status" in line for line in r["tldr"]), r["tldr"]
    assert r["checks"], "checks are written even without a page"
    assert check.status == "pass", check.issues
