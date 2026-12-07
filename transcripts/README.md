# Session logs

One file per session: `YYYY-MM-DD_phaseN.md` with goal, what was built, what the user
decided or corrected, open issues, time spent.

| Date | Phase | File | Outcome |
|---|---|---|---|
| 2026-12-01 | 0 | [2026-12-01_phase0.md](2026-12-01_phase0.md) | Setup ready for review |
| 2026-12-01 | 1 | [2026-12-01_phase1.md](2026-12-01_phase1.md) | 28 snapshots, findings, handover widened; ready for review |
| 2026-12-01 | 3a | [2026-12-01_phase3a.md](2026-12-01_phase3a.md) | 5 text checks with planted errors; word lists DRAFT |
| 2026-12-02 | 2 | [2026-12-02_phase2.md](2026-12-02_phase2.md) | facts for Soziale Arbeit via Claude Code login; gates, 92 facts, review queue open |
| 2026-12-01 | UI v1 | [2026-12-01_workbench_v1.md](2026-12-01_workbench_v1.md) | Workbench v1 with full page preview and review; ready for review |
| 2026-12-01 | UI v2 | [2026-12-01_workbench_v2.md](2026-12-01_workbench_v2.md) | Page journey, checks on the page, editable rules; ready for review |
| 2026-12-02 | 4 | [2026-12-02_phase4.md](2026-12-02_phase4.md) | page build code + 16 planted errors; real page blocked (CLI too old, 1 usable fact) |
| 2026-12-02 | 7 | [2026-12-02_phase7.md](2026-12-02_phase7.md) | local server, own tracker, seeded visitor simulator; ready for review |
| 2026-12-02 | 4 (step 4) | [2026-12-02_step4_keywords.md](2026-12-02_step4_keywords.md) | keyword service + map for Soziale Arbeit; no volume source yet |
| 2026-12-02 | 2b | [2026-12-02_phase2b_factcheck.md](2026-12-02_phase2b_factcheck.md) | authority rule: IU proves only its own offer; 57 → 38 facts, outside-world claims are gaps |
| 2026-12-02 | 8 | [2026-12-02_phase8.md](2026-12-02_phase8.md) | A/B test 1 on simulated visitors (hold), auto report, flow proposal blocked by stale default page |
| 2026-12-02 | 2c | [2026-12-02_phase2c_sources.md](2026-12-02_phase2c_sources.md) | browser + hand-saved independent sources; 37 → 45 facts; accreditation waits for a hand-saved page |
| 2026-12-02 | refresh | [2026-12-02_refresh_loop.md](2026-12-02_refresh_loop.md) | freshness loop: off by default, rebuild only what changed, released page kept |
| 2026-12-02 | 2d | [2026-12-02_phase2d_discovery.md](2026-12-02_phase2d_discovery.md) | rule-based source discovery for any programme; clean-state proof for all 5; price evidence + study models by rule |
| 2026-12-02 | 2e | [2026-12-02_phase2e_brief_source.md](2026-12-02_phase2e_brief_source.md) | programme brief as an IU source: snapshot, facts by rule, IU fields only |
| 2026-12-02 | 2f | [2026-12-02_phase2f_master_admission.md](2026-12-02_phase2f_master_admission.md) | fields per degree; admission_first_degree for Master programmes |
| 2026-12-02 | 2g | [2026-12-02_phase2g_page_layers.md](2026-12-02_phase2g_page_layers.md) | hub → study model → variant; facts keep layer/scope/variant; SEA baseline only; prices per variant |
| 2026-12-02 | 2h | [2026-12-02_phase2h_variant_sections.md](2026-12-02_phase2h_variant_sections.md) | course-plan modules and career roles per variant by rule; coverage per page; promo-elsewhere price fix |
| 2026-12-02 | lighthouse | [2026-12-02_lighthouse.md](2026-12-02_lighthouse.md) | Lighthouse per page + iu.de copies, local, lab note, check "not run" if stale |
| 2026-12-02 | reset | [2026-12-02_reset_facts.md](2026-12-02_reset_facts.md) | overview-only facts: module/career reader removed, one variant page per model (4 fields), overview_max per field |
| 2026-12-02 | | [2026-12-02_part1_workbench.md](2026-12-02_part1_workbench.md) | Part 1 Workbench: Overview, page tree, request chat, 6th programme (IU · 1–3) |
| 2026-12-02 | | [2026-12-02_phase2d_clean_state_summary.md](2026-12-02_phase2d_clean_state_summary.md) | Clean-state proof, 2026-12-02 |
| 2026-12-02 | | [2026-12-02_phase4b.md](2026-12-02_phase4b.md) | Phase 4b: richer, referenced, IU-styled pages (in progress) |
| 2026-12-02 | | [2026-12-02_phase5.md](2026-12-02_phase5.md) | Phase 5: five pages, comparison, sixth programme (2026-12-02) |
| 2026-12-02 | | [2026-12-02_workbench_exception_cards.md](2026-12-02_workbench_exception_cards.md) | Workbench: spend card, publish gating, exception cards |
| 2026-12-03 | | [2026-12-03_faq_questions.md](2026-12-03_faq_questions.md) | FAQ question research |
| 2026-12-03 | | [2026-12-03_loop-steps.md](2026-12-03_loop-steps.md) | Build loop steps + "How the agents work" diagram (from the LangGraph trial) |
| 2026-12-03 | | [2026-12-03_phaseA_copy_cta_checks.md](2026-12-03_phaseA_copy_cta_checks.md) | Phase A (page builder): copy rules, CTA placement, check catalogue, image sources |
| 2026-12-03 | | [2026-12-03_phaseB_fact_model.md](2026-12-03_phaseB_fact_model.md) | Phase B: fact model in code (fact record, owner pages, career sources, fact count) |
| 2026-12-03 | | [2026-12-03_phaseB_parts1-3.md](2026-12-03_phaseB_parts1-3.md) | Phase B, parts 1–3 (+ part 4 reader) · Build pages |
| 2026-12-03 | | [2026-12-03_phaseB_workbench.md](2026-12-03_phaseB_workbench.md) | Phase B · Workbench design system (iu13) |
| 2026-12-03 | | [2026-12-03_state_recognition.md](2026-12-03_state_recognition.md) | state_recognition research (after the first real soziale-arbeit run) |
| 2026-12-04 | | [2026-12-04_basics_facts.md](2026-12-04_basics_facts.md) | Facts: overview-page basics (F1, F2) |
| 2026-12-04 | | [2026-12-04_core_evals_facts.md](2026-12-04_core_evals_facts.md) | Core evals for facts: E3, E4, E5, E9 (Control task; the user approved "All core evals") |
| 2026-12-04 | | [2026-12-04_source_evals.md](2026-12-04_source_evals.md) | Source evals (Control task, the user's decision) |
| 2026-12-05 | | [2026-12-05_audit_facts_area.md](2026-12-05_audit_facts_area.md) | Code audit: fact-stage area (Control task, the user approved) |
| 2026-12-06 | | [2026-12-06_job1_loop.md](2026-12-06_job1_loop.md) | Job 1: the check/fix loop (coder session, branch claude/per-check-fix-loop-4cc557) |
| 2026-12-06 | | [2026-12-06_personalisation-A.md](2026-12-06_personalisation-A.md) | Personalisation Part A: spec, variants, hooks, resolve (branch claude/personalisation-build) |
| 2026-12-06 | | [2026-12-06_personalisation-B.md](2026-12-06_personalisation-B.md) | Personalisation Part B: checks per resolved view (branch claude/personalisation-checks) |
| 2026-12-06 | | [2026-12-06_simplify.md](2026-12-06_simplify.md) | Simplify job (before job 1) |
| 2026-12-07 | | [2026-12-07_personalisation-C.md](2026-12-07_personalisation-C.md) | Personalisation Part C (serve, consent) + Workbench journey map and How it works (branch claude/personalisation-serve) |

Start with [HOW_I_WORKED.md](HOW_I_WORKED.md) for the overview.
