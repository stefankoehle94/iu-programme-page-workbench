# PLANTS: "Fernstudium Vollzeit" has a price gap (model_gaps row) while its family "Fernstudium" has a price (359 €); "Duales Studium" has an ects gap while "Fernstudium" has ects.
# Must keep the gap tiles empty: price/ects stay null, the field is listed in gaps, and no value is borrowed from another model or from the family.
from tests.planted_errors.build import fixtures as fx

CHECK = "study_models"


def fact_box():
    return [fx.box_entry("price", "Fernstudium", "359 €"),
            fx.box_entry("ects", "Fernstudium", "180 ECTS"),
            fx.box_entry("duration", "Fernstudium Vollzeit", "36 Monate"),
            fx.box_entry("duration", "Duales Studium", "7 Semester")]


def model_gaps():
    return [fx.model_gap("price", "Fernstudium Vollzeit"), fx.model_gap("ects", "Duales Studium")]


def leaks(models):
    got = {m["model"]: m for m in models}
    out = []
    for model, field in (("Fernstudium Vollzeit", "price"), ("Duales Studium", "ects")):
        m = got.get(model)
        if m is None:
            out.append(f"{model} missing")
            continue
        if m.get(field) is not None:
            out.append(f"{model}: {field} borrowed: {m[field]!r}")
        if field not in (m.get("gaps") or []):
            out.append(f"{model}: {field} not listed in gaps")
        if (m.get("fact_ids") or {}).get(field):
            out.append(f"{model}: fact id for the gap field {field}")
    return out


NAIVE_MODELS = [{"model": "Fernstudium Vollzeit", "price": "359 €", "gaps": [], "fact_ids": {}},
                {"model": "Duales Studium", "ects": "180 ECTS", "gaps": [], "fact_ids": {}}]
