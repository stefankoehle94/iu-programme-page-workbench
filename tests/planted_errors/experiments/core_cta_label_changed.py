# PLANTS: the variant changes the CTA label.
# Must fail same_core_facts with an issue naming the CTA.
EXPECT = ["cta"]


def plant(page):
    page["cta"]["label"] = "Jetzt Broschüre sichern"
    return page
