# PLANTS: shape 'stacked' that is not layered or dynamic. Must give a validation error naming shape.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "shape"


def plant(req):
    req["shape"] = "stacked"
    return req
