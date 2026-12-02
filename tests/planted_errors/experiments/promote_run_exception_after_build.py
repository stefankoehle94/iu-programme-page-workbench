# PLANTS: a release_blocked run exception logged AFTER the current build.
# Must fail check no_blocking_exceptions; status "not_promoted", never live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["no_blocking_exceptions"]


def plant(s):
    s["pre"].append(dict(step="write", subject="run:write", action="exception",
                         exception_kind="release_blocked", reason="Not released.", evidence={},
                         at="2026-12-02T11:30:00Z"))
