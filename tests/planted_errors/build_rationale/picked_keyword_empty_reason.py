# PLANTS: a picked keyword (Zugang) whose reason is empty, as if its decision were not in the log.
# Must fail check_rationale (status "fail", an issue naming the keyword).
KIND = "mutate"
ISSUE = "Zugang"


def plant(rationale, ctx):
    row = next(r for r in rationale["keywords"] if r["keyword"] == "Zugang")
    row["reason"] = ""
    return rationale
