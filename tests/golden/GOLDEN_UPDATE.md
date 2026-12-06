# Golden baseline updates

Every regeneration of tests/golden/ adds one line here (python -m tests.golden.snapshot --reason "…").
tests/test_hygiene.py fails when the golden files don't match the last line's hash.

- 2026-12-05 · sha256 13f3adb0902e03c46cfa0e92bb7c6325d29135d537ee0d4f8524bc31bec96fcd · baseline: the offline demo build frozen as the behaviour-unchanged proof (Control, e308ccf)
- 2026-12-06 · sha256 d2aa08b1a4f087569b3114cf52e39cff06a874fe28bd8a2d61adb53e186e2446 · job 1: one reviser per round, regression guard (the user 2026-12-06)
- 2026-12-06 · sha256 f70ee084121143902252eef35495f315e08a56a8304c258a63f3752d79494d80 · job 1 review fixes: config/build.yaml hash changed (score declared cost llm); page unchanged (the user 2026-12-06)
