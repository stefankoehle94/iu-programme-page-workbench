"""A/B tests and learning loop (Handover §6.2, §6.3; Phase 8). Docs: docs/experiment_plan.md.

plan.py freezes an experiment before it starts · analyse.py counts arms and applies the fixed
winner rule · report.py writes the report (SIMULATED on top) · propose.py proposes a flow from
verified blocks and re-runs the gates · run.py ties them together · __main__.py is the CLI.
"""
