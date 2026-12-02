# PLANTS: the current page (re-hashed, so it is "unchanged") cites a fact id not in the facts.
# Must fail the facts_allowed gate on the rebuilt variant.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["facts_allowed"]


def plant(s):
    s["page"]["sections"][1]["sentences"][0]["fact_ids"] = ["f_gone_since_rebuild"]
    s["rehash"] = True
