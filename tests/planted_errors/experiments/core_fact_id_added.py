# PLANTS: the variant cites one extra fact id on a sentence.
# Must fail same_core_facts with an issue naming the new fact id.
EXPECT = ["f_extra_fact"]


def plant(page):
    page["sections"][1]["sentences"][0]["fact_ids"].append("f_extra_fact")
    return page
