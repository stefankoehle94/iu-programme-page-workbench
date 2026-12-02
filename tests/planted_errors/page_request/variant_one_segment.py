# PLANTS: a variant request whose scope has one segment. Must give a validation error naming scope.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "scope"


def plant(req):
    req["page_type"] = "variant"
    req["scope"] = "fernstudium"
    return req
