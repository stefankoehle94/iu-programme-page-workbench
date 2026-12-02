# PLANTS: the variant changes the meta description.
# Must fail same_core_facts with an issue naming the meta description.
EXPECT = ["meta"]


def plant(page):
    page["meta_description"] = "Eine ganz andere Beschreibung."
    return page
