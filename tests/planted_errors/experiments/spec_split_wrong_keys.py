# PLANTS: the split is about a variant that is not one of the two arms.
# Must be rejected by validate_spec (a problem naming "split").
EXPECT = "split"


def plant(spec, rule):
    spec["split"] = {spec["arms"]["current"]: 0.5, "other-variant": 0.5}
    return spec, rule
