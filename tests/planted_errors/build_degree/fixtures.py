"""Helpers for tests/test_build_degree_fields.py: degree-aware top facts and gaps."""
from tests.planted_errors.build import fixtures as fx

MASTER = {"slug": "testprogramm", "name": "Testprogramm", "degree": "M.Sc."}
BACHELOR = {"slug": "testprogramm", "name": "Testprogramm", "degree": "B.A."}
FIRST_QUOTE = "Zugang mit einem ersten Hochschulabschluss."


def doc(admission="first_degree") -> dict:
    """fx.fact_doc() with the admission fact swapped: first_degree | abitur | none."""
    d = fx.fact_doc()
    d["facts"] = [f for f in d["facts"] if f["field"] != "admission_abitur"]
    if admission == "first_degree":
        d["facts"].append({**fx._fact("f_first", "admission_first_degree",
                                      "erster Hochschulabschluss", FIRST_QUOTE, "approved"),
                           "scope": "programme"})
    elif admission == "abitur":
        d["facts"].append(fx._fact("f_abitur", "admission_abitur", "Abitur oder Fachabitur",
                                   "Zugang mit Abitur oder Fachabitur.", "approved"))
    return d


def writer_first() -> dict:
    out = fx.good_writer_output()
    adm = next(s for s in out["sections"] if s["key"] == "admission")
    adm["sentences"] = [fx._s("Du startest mit einem ersten Hochschulabschluss.", ["f_first"])]
    return out
