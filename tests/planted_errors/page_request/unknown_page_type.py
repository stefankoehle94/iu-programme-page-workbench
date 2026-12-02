# PLANTS: page_type 'variant', removed with the scope reduction (overview only). Must give a validation error naming page_type.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "page_type"


def plant(req):
    req["page_type"] = "variant"
    return req
