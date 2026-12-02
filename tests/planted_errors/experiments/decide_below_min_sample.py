# PLANTS: the challenger looks far better, but each arm has only 50 visitors and the plan
# needs 100. Must NOT be a winner: action not_run.
EXPECT_ACTION = "not_run"
EXPECT_REASON = None


def plant(fx, z_test):
    return fx.stats(fx.arm(50, cta=5), fx.arm(50, cta=25)), fx.plan(min_per_arm=100)
