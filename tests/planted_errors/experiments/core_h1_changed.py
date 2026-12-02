# PLANTS: the variant changes the h1.
# Must fail same_core_facts with an issue naming h1.
EXPECT = ["h1"]


def plant(page):
    page["h1"] = "Ganz anderer Titel"
    return page
