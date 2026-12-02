# PLANTS: the real bug. Recognition has usable degree + ects, state_recognition is only a rejected fact, and the must_appear keyword "Testprogramm staatlich anerkannt" is backed by f_sr (only named in its pick decision's evidence; entry fact_ids is null).
# Must be skipped by keyword_plan (a skipped row, reason starting "no fact:"), not put into the recognition section.
from tests.planted_errors.build import fixtures_headings as hx

CHECK = "keyword_plan"
KEYWORD = hx.KW_RECOGNITION


def plan():
    decisions = [hx.pick("d_kw_sr", KEYWORD, ["f_sr"])]
    return hx.plan_for([hx.recognition_entry()], decisions=decisions)
