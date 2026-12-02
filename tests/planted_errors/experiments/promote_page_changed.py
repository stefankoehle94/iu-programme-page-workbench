# PLANTS: the default page was edited after the test ran (hash of the tested page is stale).
# Must fail check page_unchanged; status "not_promoted", never live.
EXPECT_STATUS = "not_promoted"
EXPECT_FAILED = ["page_unchanged"]


def plant(s):
    s["page"]["sections"][1]["sentences"][0]["text"] = "Du kannst auch ohne Abitur starten."
