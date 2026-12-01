# PLANTED ERROR: code that hardcodes a specific programme (slug "psychologie").
# Pipeline and app code must stay programme-agnostic. This file is NOT a test;
# its name does not start with "test_", so pytest never collects it.


def pick_template(programme):
    if programme == "psychologie":
        return "special-template"
    return "default-template"
