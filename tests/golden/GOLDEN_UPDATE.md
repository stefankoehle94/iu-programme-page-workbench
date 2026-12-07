# Golden baseline updates

Every regeneration of tests/golden/ adds one line here (python -m tests.golden.snapshot --reason "…").
tests/test_hygiene.py fails when the golden files don't match the last line's hash.

- 2026-12-05 · sha256 13f3adb0902e03c46cfa0e92bb7c6325d29135d537ee0d4f8524bc31bec96fcd · baseline: the offline demo build frozen as the behaviour-unchanged proof (Control, e308ccf)
- 2026-12-06 · sha256 d2aa08b1a4f087569b3114cf52e39cff06a874fe28bd8a2d61adb53e186e2446 · job 1: one reviser per round, regression guard (the user 2026-12-06)
- 2026-12-06 · sha256 f70ee084121143902252eef35495f315e08a56a8304c258a63f3752d79494d80 · job 1 review fixes: config/build.yaml hash changed (score declared cost llm); page unchanged (the user 2026-12-06)
- 2026-12-06 · sha256 b3f994a6d59e8fa7cdb53c8177af6f4a4c43ceea707304fdc7dd7c6a2d8bb4e0 · Personalisation A2: variants block on page.json (spec §6.4)
- 2026-12-06 · sha256 773df20eee698484fcd0293b6e77f5358a52485f0e1ea951842e7d8d7d84fa54 · Personalisation A4: full interactive block per slot_tool alternative
- 2026-12-06 · sha256 5437878f81ea2183a78b0aff1862e5694749d7bcef1c5f9f9ac3ee224ccf23b9 · Personalisation B1: checks run per resolved view (merged results show the view count)
- 2026-12-06 · sha256 fac1704e67875e7a4538115455912067812dc6049c4e23c7e0135c8b020989e0 · Personalisation B1 fix round 1: no empty test arms, not-run stays not-run across views
- 2026-12-06 · sha256 1508817640bb99c61230fc682263a22540e9c217dd96f5a03da682291fdf6105 · B2: variation checks same_facts_every_view, variant_spec_fits, primary_cta_label join the catalogue (group Variations); build.yaml hash changes
- 2026-12-06 · sha256 4cf40af93b994e5dd32b26757cd7668471921ded75dd23c2d1301f20801994e6 · B2 fix: Variations group status comes from its hidden members (pass, not not_run)
- 2026-12-06 · sha256 cffcaa7198a17a98e3d5e375c5373fa8eb21784567225c0f19a6835736652309 · B3: no_layout_shift catalogue row in config/build.yaml (config hash only)
- 2026-12-06 · sha256 416b2af912c0e1e34941c80196de7a97ab91327125588fedc40e9aa6badcca2b · B3 fix round 1: no_layout_shift owner/action in config/build.yaml (config hash only)
- 2026-12-06 · sha256 25649a2610eaaa10b103212cb2cc057b0bba6c7613a17c20ff4594e2f1990753 · Part B final review: a variants page with no per-view Lighthouse result shows no_layout_shift as not run, so its Variations group is not_run (was a hidden pass); build.yaml hash moved by the variant_spec_fits action
- 2026-12-06 · sha256 59115ec6248b114bee3a8cb2db6ee284e3a2508a5da096f94be56d0731e0c56b · How it works v2: config/build.yaml (why per check) and config/settings.yaml (how_it_works) changed; the report records their hashes, nothing else differs
- 2026-12-06 · sha256 90193157226b40741d8b6d93cf2bc022cc26c14c5f29f07b28d789290c7215b3 · How it works v2 fixes: why texts moved to config/check_why.yaml; build.yaml only the one_primary_cta ui_line changed; the report records the config hashes, nothing else differs
- 2026-12-06 · sha256 fcae727a07f9288bf5baeb35613727ec17bcec805ea68ff3dd02e6c9962ea5f4 · Merge main 223a100 (How it works v2: config/build.yaml why texts, check_why.yaml) into Personalisation Part B: config hash only
- 2026-12-07 · sha256 d6ad4903daadb51e62e18636eb6d29045364eefb05ebed976f6d395d0aec7aac · Page script: consent CSS and view-only script hooks moved page.html (static pages gain only the consent-bar CSS and a newline change)
- 2026-12-07 · sha256 bf01ed5512740b82c65fd9ff31626e61817dca973ece4f24e99194c4981c92f4 · settings.yaml comment now names docs/case_slides.md (config hash in report.json only)
- 2026-12-07 · sha256 8ac5d1a3d4262fdebba7457d82dc61728305239c0ff029f5d99efb70b2bd19e0 · Merge main ed4a15a (case slides, settings.yaml comment) into Personalisation Part C: config hash
- 2026-12-07 · sha256 086e4eed007ec05acc93bfdc7d9d93f40bb94b132c2a03e64bbf960920357238 · report.json gate entries of variants pages carry view_labels (the views each check looked at; map ticks need it)
- 2026-12-07 · sha256 086e4eed007ec05acc93bfdc7d9d93f40bb94b132c2a03e64bbf960920357238 · Consent bar text shortened for phones (user 2026-12-07)
- 2026-12-07 · sha256 7847992788fb262a0527ea762ce51d0f697937c6fddda0fc1dc81615fa9cd41c · V1: new check hook_matches_interest in the catalogue; demo writer gives sample alternative hooks (reviewed diff)
- 2026-12-07 · sha256 cc7f5af7b184232c7e1332df5732e6c244f13dc741f8c277f866842aece55da9 · F8 hero reading order (user feedback 2026-12-07): eyebrow above H1, buttons before fact sentences, degree chip not repeated, hero list styles; page_score moves with the visible page text
- 2026-12-07 · sha256 b6d3de73eaf222ce012b9c4dce810ba153288c9a90eb0ff3db7d7a8a3abd80e4 · F8 review fix: two blank lines in the hero from the degree-chip rule; no visible change
- 2026-12-07 · sha256 1b5de63e07377685f3aaf9933306f85cd598ce77c34a409d4aa12a8aada34ceb · 2026-12-07 tone & voice and readability: four heading templates keep the programme name verbatim (no preposition before it), readability target 60 to 50 (threshold text), tone findings carry a kind with advisory and ignored lists in the report; the diff was reviewed
- 2026-12-07 · sha256 1bc14f3784be321476c642128a2321ab32a08be66bed9b3c92f57e54fd04c5ef · 2026-12-07 review fixes: config/build.yaml comment only (headings exempt from the noun-chain rule), so the config hash changed; no other diff
- 2026-12-07 · sha256 920f0b111050d054e9e6d6b0bd03891b2e47162432e51049e62b9adff4c623b4 · F9: hero facts and proof as plain left-aligned text, no pills (user feedback); CSS only
- 2026-12-07 · sha256 459561c8b98711a917bc672eca71a42d0cdd1a36a5b7057cb5916b875724060c · new check no_visitor_age (a person's age on a page) joins the catalogue
- 2026-12-07 · sha256 2caa516ab7c6058512fd2ff2fc5430131d3dbb228595cb4e8f5a5c9448aa65ee · merge of main (F9 hero, no_visitor_age) with the tone & voice / readability 50 change: both re-snapshotted, re-taken on the merged code
- 2026-12-07 · sha256 920f0b111050d054e9e6d6b0bd03891b2e47162432e51049e62b9adff4c623b4 · F9: hero facts and proof as plain left-aligned text, no pills (user feedback); CSS only
- 2026-12-07 · sha256 7bc845d496d3c59d996c75745579506405c5492f57629dad757aba523bced2dd · Lighthouse and the layout-shift gate switched off (the user 2026-12-07): report.json has no Performance group and no no_layout_shift/lighthouse rows; diff reviewed, only those catalogue rows differ
- 2026-12-07 · sha256 d127296f8e46f331656c20535881b210e8818ef2a977e41f9ac3dbba8360d636 · merge of the Lighthouse switch-off (enabled: false) with the tone & voice / readability change: both re-snapshotted, re-taken on the merged code
- 2026-12-07 · sha256 dd44677bf15a9dc017a7747e248b8c2e113921e07935bc4c1888c9f4d53a7462 · settings.yaml step_gates rework (record_only, no gate stops the run): report.json carries the settings hash
- 2026-12-07 · sha256 ebfc1ef2ab7bd19454bf23c9c2bb825e59a0f6c9a2e3fe4d002f66c6c08ace38 · settings.yaml never_accept list added: report.json carries the settings hash
- 2026-12-07 · sha256 6a3c97c9bb3f03a953463769e55872a387ee516dc6edd916621b0d06c3e7462c · New hard gate models_offered (fact check 2026-12-07): adds one passing row to report/rationale
- 2026-12-07 · sha256 6ae078962aa4360491e2285c6e5b8491564374375a1093764202fc622932d2ce · Content facts from every own page + variant pages (the user 2026-12-07): only config input hashes change
