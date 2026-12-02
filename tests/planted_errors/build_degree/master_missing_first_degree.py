# PLANTS: a Master programme with no admission_first_degree fact. Must be a top-fact gap (admission_first_degree), not admission_abitur.
from tests.planted_errors.build_degree import fixtures as fd


def scenario():
    return {"programme": fd.MASTER, "doc": fd.doc("none")}
