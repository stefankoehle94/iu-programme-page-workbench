# PLANTS: challenger wins cta_rate significantly, but its bounce rate is 10 points worse
# (tolerance is 2 points). Must be hold; the reason names bounce_rate.
EXPECT_ACTION = "hold"
EXPECT_REASON = "bounce_rate"


def plant(fx, z_test):
    return fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                    fx.arm(2000, cta=160, bounce=600, read=600)), fx.plan()
