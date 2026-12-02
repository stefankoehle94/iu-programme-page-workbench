# PLANTS: three close variants of the primary exist ("x-kurs studium", "x-kurs studien",
# "studieren x-kurs"); a service without the limit puts all three in the file as
# primary_variant. At most 2 are allowed; the lowest-volume one must be left out.
def _t(pattern):
    return {"pattern": pattern, "topic": "basics", "search_intent": "commercial",
            "target": "heading", "needs": [{"field": "study_models"}]}


EXTRA = [_t("{name} studium"), _t("{name} studien"), _t("studieren {name}")]
VOLUMES = {"x-kurs studien": 500, "x-kurs studium": 100, "studieren x-kurs": 10}
VARIANTS = ["x-kurs studien", "x-kurs studium"]      # expected, in this order
LEFT_OUT = "studieren x-kurs"
