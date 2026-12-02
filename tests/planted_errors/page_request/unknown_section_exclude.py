# PLANTS: sections.exclude naming a section that does not exist. Must give a validation error naming sections.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "sections"


def plant(req):
    req["sections"] = {"include": [], "exclude": ["no_such_section"]}
    return req
