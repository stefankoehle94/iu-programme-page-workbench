# PLANTS: the decision log has no line for keyword decision d_kw_2 (Zugang), but the map points at it.
# Must not invent a reason: either the row's reason says "not run: …" or check_rationale fails.
KIND = "build"
from tests.planted_errors.build import fixtures as fx


def setup(tmp_path):
    log = [d for d in fx.decision_log() if d["id"] != "d_kw_2"]
    return fx.rationale_ctx(tmp_path, decisions=log)


def expect(r, check, ctx):
    row = next(k for k in r["keywords"] if k["keyword"] == "Zugang")
    reason = str(row["reason"]).strip()
    assert check.status == "fail" or reason.lower().startswith("not run"), \
        f"a missing decision got an invented reason: {reason!r}"
    assert reason != "" or check.status == "fail"
