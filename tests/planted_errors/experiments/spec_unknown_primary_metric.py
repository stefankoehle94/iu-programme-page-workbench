# PLANTS: a primary metric we do not measure.
# Must be rejected by validate_spec (a problem naming "primary_metric").
EXPECT = "primary_metric"


def plant(spec, rule):
    spec["primary_metric"] = "revenue"
    return spec, rule
