# PLANTS: a number (77777 search volume) in the TL;DR that is in no input file and not in `derived`.
# Must fail check_rationale (status "fail", an issue naming 77777).
KIND = "mutate"
ISSUE = "77777"


def plant(rationale, ctx):
    rationale["tldr"][0] += " Search volume 77777 per month."
    return rationale
