# PLANTS: a clear winner, but measured with SIMULATED visitors (option A).
# Must give status "would_promote": logged, the variant status is NOT changed to live.
EXPECT_STATUS = "would_promote"
EXPECT_FAILED = []


def plant(s):
    s["result"]["simulated"] = True
