# PLANTS: alpha is set to exactly the p-value of the data. "p < alpha" is false.
# Must be hold, not winner.
EXPECT_ACTION = "hold"
EXPECT_REASON = None


def plant(fx, z_test):
    _, p = z_test(100, 2000, 130, 2000)
    return (fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                     fx.arm(2000, cta=130, bounce=400, read=600)),
            fx.plan(rule_override={"alpha": p}))
