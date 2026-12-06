# Golden baseline updates

Every regeneration of tests/golden/ adds one line here (python -m tests.golden.snapshot --reason "…").
tests/test_hygiene.py fails when the golden files don't match the last line's hash.

- 2026-12-05 · sha256 13f3adb0902e03c46cfa0e92bb7c6325d29135d537ee0d4f8524bc31bec96fcd · baseline: the offline demo build frozen as the behaviour-unchanged proof (Control, e308ccf)
- 2026-12-06 · sha256 d2aa08b1a4f087569b3114cf52e39cff06a874fe28bd8a2d61adb53e186e2446 · job 1: one reviser per round, regression guard (the user 2026-12-06)
- 2026-12-06 · sha256 f70ee084121143902252eef35495f315e08a56a8304c258a63f3752d79494d80 · job 1 review fixes: config/build.yaml hash changed (score declared cost llm); page unchanged (the user 2026-12-06)
- 2026-12-06 · sha256 b3f994a6d59e8fa7cdb53c8177af6f4a4c43ceea707304fdc7dd7c6a2d8bb4e0 · Personalisation A2: variants block on page.json (spec §6.4)
- 2026-12-06 · sha256 773df20eee698484fcd0293b6e77f5358a52485f0e1ea951842e7d8d7d84fa54 · Personalisation A4: full interactive block per slot_tool alternative
- 2026-12-06 · sha256 59115ec6248b114bee3a8cb2db6ee284e3a2508a5da096f94be56d0731e0c56b · How it works v2: config/build.yaml (why per check) and config/settings.yaml (how_it_works) changed; the report records their hashes, nothing else differs
- 2026-12-06 · sha256 90193157226b40741d8b6d93cf2bc022cc26c14c5f29f07b28d789290c7215b3 · How it works v2 fixes: why texts moved to config/check_why.yaml; build.yaml only the one_primary_cta ui_line changed; the report records the config hashes, nothing else differs
