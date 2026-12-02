# PLANTS: the hypothesis is an empty string.
# Must be rejected by validate_spec (a problem naming "hypothesis").
EXPECT = "hypothesis"


def plant(spec, rule):
    spec["hypothesis"] = ""
    return spec, rule
