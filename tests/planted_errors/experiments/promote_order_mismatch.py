# PLANTS: the stored section_order no longer matches the page sections (one was added since).
# Must fail check order_applies; never live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["order_applies"]


def plant(s):
    s["variant"]["section_order"] = [k for k in s["variant"]["section_order"] if k != "cost"]
