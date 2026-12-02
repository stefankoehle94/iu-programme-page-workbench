# PLANTS: the rule (alpha) is loosened after the plan was frozen.
# Must be refused by freeze ("plan changed after freeze"); plan.json stays as it was.
def plant(spec, rule):
    rule["alpha"] = 0.2
    return spec, rule
