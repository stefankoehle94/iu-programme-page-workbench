# PLANTS: no stats at all (nothing was measured).
# Must be not_run, never a winner.
EXPECT_ACTION = "not_run"
EXPECT_REASON = None


def plant(fx, z_test):
    return {}, fx.plan()
