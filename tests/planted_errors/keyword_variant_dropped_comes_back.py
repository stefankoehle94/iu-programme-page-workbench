# PLANTS: the user drops the variant "x-kurs studien"; the next run ignores the drop and
# it is back in the file as primary_variant (and the other variant is not promoted to h1).
def _t(pattern):
    return {"pattern": pattern, "topic": "basics", "search_intent": "commercial",
            "target": "heading", "needs": [{"field": "study_models"}]}


EXTRA = [_t("{name} studium"), _t("{name} studien")]
DROPPED = "x-kurs studien"
REMAINING = "x-kurs studium"
