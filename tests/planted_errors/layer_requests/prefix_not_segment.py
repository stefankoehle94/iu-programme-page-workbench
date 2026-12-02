# PLANTS: scope "fern" is a string prefix of "fernstudium" but not a parent segment. Must be dropped.
FACTS = [{"id": "ok", "scope": "fernstudium"}, {"id": "bad", "scope": "fern"}]
SCOPE, MODEL, FORBIDDEN = "fernstudium", None, {"bad"}
