# PLANTS: the current page build is not released (status "exception").
# Must fail check page_released; status "not_promoted", never live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["page_released"]


def plant(s):
    s["page_report"]["status"] = "exception"
