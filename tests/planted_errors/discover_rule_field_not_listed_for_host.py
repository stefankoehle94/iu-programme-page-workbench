# PLANTS: a search rule on web.arbeitsagentur.de claiming next_degree; that host is listed in
# config/sources.yaml independent_fields only for career_fields. Must be rejected.
YAML = """rules:
  - id: field_not_listed_rule
    fields: [career_fields, next_degree]
    kind: search
    search_url: "https://web.arbeitsagentur.de/berufenet/ergebnisseite?suchwoerter={name}"
    result_link: "^/berufenet/beruf/\\\\d+$"
    pick: title_equals_name
"""
