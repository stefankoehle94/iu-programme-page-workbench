# PLANTS: a rule without "kind". load_rules must reject the file (ValueError).
YAML = """rules:
  - id: no_kind_rule
    fields: [career_fields]
    urls: ["https://web.arbeitsagentur.de/berufenet/"]
"""
