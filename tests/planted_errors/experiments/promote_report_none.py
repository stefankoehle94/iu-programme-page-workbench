# PLANTS: there is no build report for the page at all.
# Must fail check page_released with a detail starting "not run" (never a pass).
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["page_released"]


def plant(s):
    s["page_report"] = None
