# PLANTS: the stats have no row for the challenger arm.
# Must be not_run, never a winner.
EXPECT_ACTION = "not_run"
EXPECT_REASON = None


def plant(fx, z_test):
    return {fx.CURRENT: fx.arm(2000, cta=100)}, fx.plan()
