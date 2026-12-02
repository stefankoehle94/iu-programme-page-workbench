# PLANTS: the variant rewrites one sentence (s2 gets a different wording).
# Must fail same_core_facts with an issue naming the sentence (its id or its old text).
EXPECT = ["s2", "Du kannst mit Abitur oder Fachabitur starten."]


def plant(page):
    for sec in page["sections"]:
        for s in sec["sentences"]:
            if s["id"] == "s2":
                s["text"] = "Mit Abitur geht es auf jeden Fall los."
    return page
