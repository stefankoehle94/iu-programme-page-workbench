# PLANTS: the test was not run (action "not_run", no winner).
# Must give status "not_promoted", write nothing, never go live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = []


def plant(s):
    s["result"]["decision"] = {"action": "not_run", "winner": None, "reason": "not run",
                               "evidence": {}}
