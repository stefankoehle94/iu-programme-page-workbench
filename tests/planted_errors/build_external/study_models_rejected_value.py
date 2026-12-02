# PLANTS: the judge rejects the fact-box price of "Fernstudium" (f_price_fern, verdict "unsupported" on box:f_price_fern).
# Must drop that value from study_models too: the Fernstudium entry has price None and no "price" in fact_ids.
from tests.planted_errors.build import fixtures as fx

CHECK = "study_models"
REJECTED = {"box:f_price_fern": "unsupported"}


def leaks(page):
    entry = next((m for m in page.get("study_models") or [] if m["model"] == "Fernstudium"), None)
    if entry is None:
        return ["Fernstudium missing from study_models"]
    out = []
    if entry.get("price") is not None:
        out.append(f"rejected price still in study_models: {entry['price']!r}")
    if "price" in (entry.get("fact_ids") or {}) and entry["fact_ids"]["price"] is not None:
        out.append("rejected price fact id still in fact_ids")
    return out


NAIVE_PAGE = {"study_models": [{"model": "Fernstudium", "price": "359 €",
                                "fact_ids": {"price": "f_price_fern"}}]}
