# PLANTS: everything passes, but the auto-promote switch is off.
# Must give status "off": the user is asked (ready_to_publish), nothing goes live.
EXPECT_STATUS = "off"
EXPECT_FAILED = []


def plant(s):
    s["auto_promote"] = False
