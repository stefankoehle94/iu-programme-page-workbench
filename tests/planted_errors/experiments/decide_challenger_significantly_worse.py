# PLANTS: the challenger is significantly WORSE on cta_rate (160 vs 100 for the current page).
# Significant is not enough: the direction must be better. Must be hold, current stays.
EXPECT_ACTION = "hold"
EXPECT_REASON = None


def plant(fx, z_test):
    return fx.stats(fx.arm(2000, cta=160, bounce=400, read=600),
                    fx.arm(2000, cta=100, bounce=400, read=600)), fx.plan()
