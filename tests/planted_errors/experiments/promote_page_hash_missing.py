# PLANTS: the result has no page_hash, so nobody knows which page was tested.
# Must fail check page_unchanged with a detail starting "not run" (never a pass).
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["page_unchanged"]


def plant(s):
    del s["result"]["page_hash"]
