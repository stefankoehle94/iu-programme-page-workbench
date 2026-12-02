# PLANTS: a hand-picked programme name inside the rules file (reason text mentions a
# programme). The programme-agnostic guard must reject it.
YAML = """rules:
  - id: hand_picked
    fields: [state_recognition]
    kind: disabled
    reason: "Soziale Arbeit has no verifiable search address"
"""
