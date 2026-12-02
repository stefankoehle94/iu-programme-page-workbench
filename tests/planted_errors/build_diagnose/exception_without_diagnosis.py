# PLANTS: a writer and a reviser that both return an invented number (299 € against the quote's 359 €) in every round, so the page ends as an exception. Must carry the kept round's diagnosis in report["decision"]["diagnosis"] as {name, cause} items, not an empty list.
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "exception_diagnosis"
PRICE = "Regulär kostet das Fernstudium 359 € im Monat."
INVENTED = "Regulär kostet das Studium 299 € im Monat."


def writer_output():
    out = fx.good_writer_output()
    next(s for sec in out["sections"] for s in sec["sentences"] if s["text"] == PRICE)["text"] = INVENTED
    return out


def result(tmp_path):
    from tests.test_build_loop import FakeRunner
    runner = FakeRunner(writer_outputs=[writer_output()], reviser_outputs=[writer_output()])
    return runner, fd.run_loop(runner, tmp_path)
