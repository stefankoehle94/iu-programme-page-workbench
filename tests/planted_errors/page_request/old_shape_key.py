# PLANTS: the removed `shape` input (layered | dynamic). Must give a validation error naming shape.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "shape"


def plant(req):
    req["shape"] = "dynamic"
    return req
