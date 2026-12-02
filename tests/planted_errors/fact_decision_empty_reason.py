# PLANTS: a fact file whose entries would tempt a log writer into an empty reason:
# a rejected raw with an empty problems list, and a gap with an empty reason.
# The decision log refuses empty reasons, so log_decisions must fill in a plain-words reason
# itself and never produce a line with an empty reason (and must not crash).
DOC = {
    "programme": "x",
    "facts": [],
    "conflicts": [],
    "variants": [],
    "gaps": [{"field": "price", "label": "Preis je Studien- und Zeitmodell", "question": "cost",
              "authority": "iu", "reason": ""}],
    "rejected": [{"raw": {"field": "price", "value": "1 €", "quote": "x", "source_id": "src_a"},
                  "problems": []}],
}
