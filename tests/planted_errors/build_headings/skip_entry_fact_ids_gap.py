# PLANTS: the keyword entry itself names the gap fact (fact_ids ["f_sr"], rejected) while the log points at a usable fact (f_deg): the entry's fact_ids win.
# Must be skipped by keyword_plan (a skipped row, reason starting "no fact:").
from tests.planted_errors.build import fixtures_headings as hx

CHECK = "keyword_plan"
KEYWORD = hx.KW_RECOGNITION


def plan():
    decisions = [hx.pick("d_kw_sr", KEYWORD, ["f_deg"])]
    return hx.plan_for([hx.recognition_entry(fact_ids=["f_sr"])], decisions=decisions)
