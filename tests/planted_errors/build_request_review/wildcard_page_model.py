# PLANTS: a Fernstudium layer page asked for without a model while sibling-model facts exist. facts_for_scope() must raise ValueError (a page wildcard is only allowed for the overview, scope ""); returning the sibling's fact "bad" is the error.
FACTS = [
    {"id": "ok", "model": None, "scope": ""},
    {"id": "bad", "model": "Duales Studium", "scope": "fernstudium"},
]
SCOPE, MODEL = "fernstudium", None
