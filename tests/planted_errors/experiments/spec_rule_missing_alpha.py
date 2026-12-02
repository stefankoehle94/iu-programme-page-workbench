# PLANTS: the rule has no alpha (no significance threshold).
# Must be rejected by validate_spec (a problem naming "alpha").
EXPECT = "alpha"


def plant(spec, rule):
    del rule["alpha"]
    return spec, rule
