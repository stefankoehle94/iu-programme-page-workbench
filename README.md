# IU Programme Page Workbench

A small local tool that creates, reviews and fixes programme pages for IU from public
iu.de sources, without inventing facts. Built for the IU interview case
(`IU-Programme-Page-Challenge.pdf`); the build brief is `HANDOVER_ClaudeCode.md`.

**Status:** see `transcripts/README.md` for the phase log.

## Setup

Needs Python 3.11 or newer and [Claude Code](https://claude.com/claude-code) logged in: model
calls use that login, no API key.

```bash
make setup          # venv, packages, the browser for script-built official pages
make test           # all tests, incl. the planted errors
make create-all     # Create page for every programme in config/programmes.yaml
make reproduce      # run it twice in a temporary copy: only run times may differ
make workbench      # the local Workbench (localhost only)
```

Every model answer is cached in `data/cache/llm/` (in git), so a fresh clone rebuilds the pages
without new model calls. What still needs a person, and why the runs are reproducible:
`docs/reproducibility.md`.

## Where things are

| Folder | What's in it |
|---|---|
| `config/` | Settings, the programme list, model per agent, source allowlist |
| `docs/` | Principles (the rules), style and SEO docs, diagrams |
| `pipeline/` | The pipeline code (empty until Phase 1) |
| `prompts/` | One prompt file per agent |
| `data/` | Snapshots, facts, pages, reviews, baseline scores |
| `tests/` | Tests, incl. `planted_errors/` that prove each check fails when it should |
| `transcripts/` | Session logs: how this was built |

## Local test pages and tracking (Phase 7)

```bash
python -m pipeline.serve                                   # http://127.0.0.1:8765/
python -m pipeline.tracking.simulate --slug soziale-arbeit # simulated visitors, seed 42
```

Pages get `noindex` and a "Fallstudie" banner; every CTA leads to `/danke`. Events land in
`data/tracking/events.jsonl` (not in git). Details: `docs/tracking.md`.

## Add a programme

Add one entry to `config/programmes.yaml` (slug, name, degree, hub URL). No code changes.
A test fails if any programme name is written into the code.

## Limits

- Image rights for reused iu.de images are unconfirmed.
- The source allowlist is still empty; it is filled in Phase 2.
- `Fragen_an_Fabian.md` (open questions to IU, Handover §12) is referenced but not in the repo yet.
