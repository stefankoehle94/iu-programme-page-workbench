# PLANTS: a rule that claims a field not in config/fact_fields.yaml (typo). Must be rejected.
YAML = """rules:
  - id: typo_field_rule
    fields: [career_fieldz]
    kind: topic
    urls: ["https://www.kmk.org/"]
"""
