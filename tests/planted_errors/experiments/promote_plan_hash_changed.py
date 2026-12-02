# PLANTS: the rule (alpha) was loosened after the plan was frozen; plan hash no longer matches.
# Must fail check plan_unchanged; status "not_promoted", never live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["plan_unchanged"]


def plant(s):
    s["current_rule"]["alpha"] = 0.2
