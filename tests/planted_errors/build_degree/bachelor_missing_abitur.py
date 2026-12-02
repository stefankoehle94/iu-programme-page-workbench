# PLANTS: a Bachelor programme with no admission_abitur fact (it only has admission_first_degree). Must stay a top-fact gap.
from tests.planted_errors.build_degree import fixtures as fd


def scenario():
    return {"programme": fd.BACHELOR, "doc": fd.doc("first_degree")}
