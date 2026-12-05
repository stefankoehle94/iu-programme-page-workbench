Site assets fixture (audit 2026-12-05): a frozen copy of the committed data/images/_site (IU
logo, fonts, manifest). Tests use it instead of the live data/. When data/images/_site changes,
copy it here again; tests/test_page_design.py::test_generated_assets_are_in_sync then checks the
templates against it.
