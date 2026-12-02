# PLANTS: an empty guardrail list (a win could hide damage).
# Must be rejected by validate_spec (a problem naming "guardrails").
EXPECT = "guardrails"


def plant(spec, rule):
    spec["guardrails"] = []
    return spec, rule
