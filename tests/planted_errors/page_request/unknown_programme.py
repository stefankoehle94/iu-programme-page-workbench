# PLANTS: a programme slug that is not in the programme list. Must give a validation error naming programme.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "programme"


def plant(req):
    req["programme"] = "gibtesnicht"
    return req
