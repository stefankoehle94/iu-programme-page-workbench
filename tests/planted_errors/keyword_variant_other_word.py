# PLANTS: "x-kurs bachelor" shares topic and intent with the primary but is a different word
# (stems differ). A service that treats every same-topic keyword as variant makes it one.
EXTRA = [{"pattern": "{name} bachelor", "topic": "basics", "search_intent": "commercial",
          "target": "heading", "needs": [{"field": "study_models"}]}]
KEYWORD = "x-kurs bachelor"
