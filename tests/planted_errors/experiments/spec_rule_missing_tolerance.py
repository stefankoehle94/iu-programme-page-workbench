# PLANTS: the rule has no guardrail_tolerance.
# Must be rejected by validate_spec (a problem naming "guardrail_tolerance").
EXPECT = "guardrail_tolerance"


def plant(spec, rule):
    del rule["guardrail_tolerance"]
    return spec, rule
