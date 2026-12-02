# PLANTS: the variant changes the page title.
# Must fail same_core_facts with an issue naming the title.
EXPECT = ["title"]


def plant(page):
    page["title"] = "Ein anderer Seitentitel"
    return page
