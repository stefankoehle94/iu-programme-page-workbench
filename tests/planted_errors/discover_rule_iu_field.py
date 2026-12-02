# PLANTS: a rule for a field with authority "iu" (price). Independent sources may only
# back external fields, so load_rules must reject the file.
YAML = """rules:
  - id: iu_field_rule
    fields: [price]
    kind: topic
    urls: ["https://www.kmk.org/"]
"""
