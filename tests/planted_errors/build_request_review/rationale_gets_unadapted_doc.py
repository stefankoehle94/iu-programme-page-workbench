# PLANTS: a build of the Fernstudium page where the rationale is fed the whole fact doc (command.build passes fact_doc, not the adapted doc). The rationale input must hold no sibling fact (f_price_dual, f_dur_dual) and no sibling gap.
SIBLING_FACT_IDS = {"f_price_dual", "f_dur_dual"}
SIBLING_VALUES = ["699 €", "48 Monate"]
MODEL_GAPS = [{"model": "Fernstudium", "field": "price"}, {"model": "Duales Studium", "field": "duration"}]
