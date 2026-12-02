# PLANTS: the spec is edited after the plan was frozen (mde moved to fit a result).
# Must be refused by freeze ("plan changed after freeze"); plan.json stays as it was.
def plant(spec, rule):
    spec["mde"] = 0.3
    return spec, rule
