# PLANTS: arms without the "challenger" key.
# Must be rejected by validate_spec (a problem naming "arms").
EXPECT = "arms"


def plant(spec, rule):
    spec["arms"] = {"current": "control", "other": "default"}
    return spec, rule
