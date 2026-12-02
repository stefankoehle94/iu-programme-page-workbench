# PLANTS: the variant changes one table value (the price).
# Must fail same_core_facts with an issue naming the table (or the value).
EXPECT = ["table", "399 €"]


def plant(page):
    for sec in page["sections"]:
        for row in sec["table"]:
            row["value"] = "399 €"
            return page
    raise AssertionError("fixture page has no table row")
