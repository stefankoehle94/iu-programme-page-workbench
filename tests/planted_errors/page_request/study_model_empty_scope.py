# PLANTS: a study_model request with empty scope. Must give a validation error naming scope.
# Not a test (name does not start with "test_").
EXPECT_IN_ERROR = "scope"


def plant(req):
    req["page_type"] = "study_model"
    req["scope"] = ""
    return req
