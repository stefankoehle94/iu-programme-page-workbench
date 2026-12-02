# PLANTS: a topic rule on the bafög.de host claiming career_fields; that host is listed only
# for public_funding. Must be rejected.
YAML = """rules:
  - id: topic_field_not_listed_rule
    fields: [career_fields]
    kind: topic
    urls: ["https://www.xn--bafg-7qa.de/bafoeg/de/was-wird-gefoerdert.html"]
"""
