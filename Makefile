# One-command entry points (Phase 10, approved 2026-12-02: Makefile now, Docker later).
# Needs Python 3.11+ and Claude Code logged in (model calls use the login, no API key).
PY := .venv/bin/python

.PHONY: setup test create-all reproduce workbench refresh lighthouse

setup:            ## venv, packages, the browser for script-built official pages
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements.txt -r requirements-dev.txt   # dev: the hygiene suite's tools
	$(PY) -m playwright install chromium
	npm ci                      # Lighthouse, pinned in package.json

test:             ## all tests, incl. the planted errors
	.venv/bin/pytest -q

create-all:       ## Create page for every programme in config/programmes.yaml
	$(PY) -m pipeline.run create --all

reproduce:        ## run create-all twice in a temporary copy; only run times may differ
	$(PY) -m pipeline.reproduce

workbench:        ## the local Workbench (localhost only)
	.venv/bin/streamlit run app/main.py

refresh:          ## freshness loop: only programmes with auto_refresh on (config/refresh.yaml)
	$(PY) -m pipeline.refresh

lighthouse:       ## Lighthouse on every built overview page (config/lighthouse.yaml)
	$(PY) -m pipeline.lighthouse
