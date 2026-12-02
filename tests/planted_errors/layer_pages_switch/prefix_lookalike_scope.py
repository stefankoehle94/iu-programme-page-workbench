# PLANTS: a scope that only starts with the same letters ("fernstudium-plus/x") next to "fernstudium". children=True must compare whole segments and never treat it as a child.
FACTS = [
    {"id": "f_fern", "field": "price", "model": None, "scope": "fernstudium"},
    {"id": "f_child", "field": "price", "model": None, "scope": "fernstudium/180-ects-de"},
    {"id": "f_lookalike", "field": "price", "model": None, "scope": "fernstudium-plus/x"},
]
LEAK = "f_lookalike"
