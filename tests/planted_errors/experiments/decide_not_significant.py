# PLANTS: challenger is slightly higher (105 vs 100 clicks of 2000), far from significant.
# Must be hold, not winner.
EXPECT_ACTION = "hold"
EXPECT_REASON = None


def plant(fx, z_test):
    return fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                    fx.arm(2000, cta=105, bounce=400, read=600)), fx.plan()
