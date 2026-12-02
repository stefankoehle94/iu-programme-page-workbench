# PLANTS: journey_stage 'sleeping' outside the allowed values. Must give a validation error naming journey_stage.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "journey_stage"


def plant(req):
    req["journey_stage"] = "sleeping"
    return req
