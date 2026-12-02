# PLANTS: top_facts [admission_ohne_abitur] is empty for a Master once filtered. The top_facts gate must be not_run, never a pass; page never auto_released.
from tests.planted_errors.build_degree import fixtures as fd
from tests.planted_errors.build import fixtures as fx


def scenario():
    return {"programme": fd.MASTER, "doc": fd.doc("first_degree"),
            "settings": fx.settings(top_facts=["admission_ohne_abitur"])}
