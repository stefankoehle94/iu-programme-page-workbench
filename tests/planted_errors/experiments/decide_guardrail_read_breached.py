# PLANTS: challenger wins cta_rate significantly, but fewer visitors read to the end
# (10 points lower, tolerance 2 points). Must be hold; the reason names read_to_end_rate.
EXPECT_ACTION = "hold"
EXPECT_REASON = "read_to_end_rate"


def plant(fx, z_test):
    return fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                    fx.arm(2000, cta=160, bounce=400, read=400)), fx.plan()
