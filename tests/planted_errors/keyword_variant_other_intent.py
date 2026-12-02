# PLANTS: "x-kurs studium" has the same words as the primary "x-kurs studieren" but another
# search_intent (informational vs commercial). A service that ignores intent makes it a variant.
EXTRA = [{"pattern": "{name} studium", "topic": "basics", "search_intent": "informational",
          "target": "heading", "needs": [{"field": "study_models"}]}]
KEYWORD = "x-kurs studium"
