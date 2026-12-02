# PLANTS: the user already overruled an earlier promotion of this variant for this experiment.
# Must give status "not_promoted" with "overruled" in the reason; never go live again.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = []


def plant(s):
    s["pre"].append(dict(step="tracking", subject="promote:exp-cta-1:flow-quereinstieg",
                         action="restore", who="user", reason="I do not want this order.", evidence={}))
