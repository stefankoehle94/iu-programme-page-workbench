# PLANTS: a request with the goal input removed. Must give a validation error naming goal.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "goal"


def plant(req):
    del req["goal"]
    return req
