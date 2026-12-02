# PLANTS: a guardrail metric we do not measure.
# Must be rejected by validate_spec (a problem naming "guardrail").
EXPECT = "guardrail"


def plant(spec, rule):
    spec["guardrails"] = ["bounce_rate", "happiness"]
    return spec, rule
