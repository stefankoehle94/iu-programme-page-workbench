# PLANTS: the page has an open top_fact_gap exception.
# Must fail check no_blocking_exceptions; status "not_promoted", never live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["no_blocking_exceptions"]


def plant(s):
    s["pre"].append(dict(step="facts", subject="state_recognition", action="exception",
                         exception_kind="top_fact_gap", reason="No verified fact.",
                         evidence={}))
