# PLANTS: a search rule whose search_url has no {name} placeholder (every programme would get
# the same page). Must be rejected.
YAML = """rules:
  - id: no_placeholder_rule
    fields: [career_fields]
    kind: search
    search_url: "https://web.arbeitsagentur.de/berufenet/ergebnisseite?page=0"
    render: true
    result_link: "^/berufenet/beruf/\\\\d+$"
    pick: title_starts_with_name
"""
