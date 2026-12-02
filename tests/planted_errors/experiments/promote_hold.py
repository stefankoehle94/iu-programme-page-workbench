# PLANTS: the test made no clear winner (action "hold"); the flow variant is still waiting.
# Must give status "not_promoted" (reason: no clear winner), write nothing, never go live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = []


def plant(s):
    s["result"]["decision"] = {"action": "hold", "winner": None, "reason": "no winner",
                               "evidence": {}}
