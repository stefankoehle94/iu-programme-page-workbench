# Golden baseline updates

Every regeneration of tests/golden/ adds one line here (python -m tests.golden.snapshot --reason "…").
tests/test_hygiene.py fails when the golden files don't match the last line's hash.

- 2026-12-05 · sha256 13f3adb0902e03c46cfa0e92bb7c6325d29135d537ee0d4f8524bc31bec96fcd · baseline: the offline demo build frozen as the behaviour-unchanged proof (Control, e308ccf)
