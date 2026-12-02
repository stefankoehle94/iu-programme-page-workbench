# PLANTS: current arm has enough visitors, the challenger arm has not.
# Must NOT be a winner: action not_run.
EXPECT_ACTION = "not_run"
EXPECT_REASON = None


def plant(fx, z_test):
    return fx.stats(fx.arm(2000, cta=100), fx.arm(99, cta=40)), fx.plan(min_per_arm=100)
