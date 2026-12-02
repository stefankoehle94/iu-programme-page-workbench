# PLANTS: no seed, so the run could not be repeated.
# Must be rejected by validate_spec (a problem naming "seed").
EXPECT = "seed"


def plant(spec, rule):
    del spec["seed"]
    return spec, rule
