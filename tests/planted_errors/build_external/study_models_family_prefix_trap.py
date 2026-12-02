# PLANTS: a fact box whose models look like prefixes but are not families: "Fernstudiumplus" (no space after "Fernstudium"), "Duales myStudium" next to "Duales Studium", plus a real child "Fernstudium Teilzeit I".
# Must give "Fernstudiumplus" family "Fernstudiumplus", "Duales myStudium" family "Duales myStudium", and "Fernstudium Teilzeit I" family "Fernstudium".
from tests.planted_errors.build import fixtures as fx

CHECK = "study_models"
EXPECTED_FAMILY = {"Fernstudium": "Fernstudium", "Fernstudiumplus": "Fernstudiumplus",
                   "Fernstudium Teilzeit I": "Fernstudium", "Duales Studium": "Duales Studium",
                   "Duales myStudium": "Duales myStudium"}


def fact_box():
    return [fx.box_entry("duration", m, "36 Monate") for m in EXPECTED_FAMILY]


def leaks(models):
    got = {m["model"]: m["family"] for m in models}
    return [f"{k}: family {got.get(k)!r}, expected {v!r}" for k, v in EXPECTED_FAMILY.items()
            if got.get(k) != v]


NAIVE_MODELS = [{"model": k, "family": "Fernstudium" if k.startswith("Fernstudium") else k}
                for k in EXPECTED_FAMILY]
