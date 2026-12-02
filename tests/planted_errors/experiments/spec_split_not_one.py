# PLANTS: the split adds up to 0.9, not 1.
# Must be rejected by validate_spec (a problem naming "split").
EXPECT = "split"


def plant(spec, rule):
    spec["split"] = {spec["arms"]["current"]: 0.5, spec["arms"]["challenger"]: 0.4}
    return spec, rule
