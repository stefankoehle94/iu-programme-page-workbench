# PLANTS: a disabled rule with two fields. discover() must give one decision per field, each
# with fields == [its field]; a duplicated reason per field is the error.
RULE = {"id": "two_field_disabled", "fields": ["state_recognition", "accreditation"],
        "kind": "disabled", "reason": "no reproducible source yet"}
