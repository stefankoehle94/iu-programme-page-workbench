# PLANTS: a search rule with the old/unknown pick value "title_starts_with_name". Must be rejected.
YAML = """rules:
  - id: old_pick_rule
    fields: [career_fields]
    kind: search
    search_url: "https://web.arbeitsagentur.de/berufenet/ergebnisseite?suchwoerter={name}"
    result_link: "^/berufenet/beruf/\\\\d+$"
    pick: title_starts_with_name
"""
