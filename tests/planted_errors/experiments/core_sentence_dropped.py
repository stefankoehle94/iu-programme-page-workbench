# PLANTS: the variant drops one sentence (s4).
# Must fail same_core_facts with an issue naming the dropped sentence (its id or its text).
EXPECT = ["s4", "Das Fernstudium kostet"]


def plant(page):
    for sec in page["sections"]:
        sec["sentences"] = [s for s in sec["sentences"] if s["id"] != "s4"]
    return page
