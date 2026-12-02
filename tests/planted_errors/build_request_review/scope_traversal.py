# PLANTS: scopes that are unsafe or malformed as path segments, each with the page type it has the right segment count for. validate() must name "scope" in an error; a request built from them could write outside data/pages/.
CASES = [
    ("variant", "../.."), ("study_model", ".."), ("study_model", "A"), ("study_model", "Fern studium"),
    ("study_model", "a--b"), ("study_model", "-a"), ("study_model", "a-"), ("study_model", "a_b"),
    ("variant", "fernstudium/.."), ("variant", "fernstudium//x"), ("variant", "fernstudium/Ü"),
    ("variant", "fernstudium/ x"),
    ("variant", "fernstudium/../.."), ("study_model", "fernstudium/../.."),
]
