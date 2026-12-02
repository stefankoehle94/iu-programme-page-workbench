# PLANTS: the experiment spec has no hypothesis.
# Must be rejected by validate_spec (a problem naming "hypothesis").
EXPECT = "hypothesis"


def plant(spec, rule):
    del spec["hypothesis"]
    return spec, rule
