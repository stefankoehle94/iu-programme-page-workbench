# PLANTS: primary metric is bounce_rate (lower is better); the challenger bounces
# significantly MORE. Must be hold, not winner.
EXPECT_ACTION = "hold"
EXPECT_REASON = None


def plant(fx, z_test):
    return (fx.stats(fx.arm(2000, cta=100, bounce=400, read=600),
                     fx.arm(2000, cta=100, bounce=600, read=600)),
            fx.plan(spec_override={"primary_metric": "bounce_rate",
                                   "guardrails": ["read_to_end_rate"]}))
