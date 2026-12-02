# PLANTS: a search rule on web.arbeitsagentur.de claiming accreditation; that host is listed in
# config/sources.yaml independent_fields for career_fields and next_degree, never accreditation. Must be rejected.
YAML = """rules:
  - id: field_not_listed_rule
    fields: [career_fields, accreditation]
    kind: search
    search_url: "https://web.arbeitsagentur.de/berufenet/ergebnisseite?suchwoerter={name}"
    result_link: "^/berufenet/beruf/\\\\d+$"
    pick: title_equals_name
"""
