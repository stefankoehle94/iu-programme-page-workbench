# IU Programme Page Workbench

A local pipeline that researches, writes, checks and personalises IU programme overview pages
from public iu.de sources, without inventing facts. Built for the IU case
(`IU-Programme-Page-Challenge.pdf`); the build brief for the agents is `HANDOVER_ClaudeCode.md`.

**State at hand-in (2026-12-07):** five bachelor programme pages built by the pipeline, all
checks green, all auto-released: Soziale Arbeit, Psychologie, Betriebswirtschaftslehre,
Gesundheitsmanagement, Wirtschaftspsychologie.

## What you asked for, and where it is

| # | Deliverable | Where |
|---|---|---|
| 1 | The pipeline and the five pages | Code: `pipeline/` (steps), `app/` (Workbench), `config/`, `prompts/`. Pages: `data/pages/<slug>/default.html` (open in a browser), with `report.json` (every check and its result) and `rationale.md` (why each part of the page says what it says). |
| 2 | The journey | `docs/journey_v2.png` (one picture). The Workbench's *How it works* screen shows the same journey with the live configuration. |
| 3 | Personalisation | `docs/personalisation.md` (short summary and reasoning), full design `docs/superpowers/specs/2026-12-06-personalisation-design.md`. Every page carries its versions in `data/pages/<slug>/page.json` → `variants`; see them in the Workbench's journey map. |
| 4 | How to run it | This file, below. |
| 5 | How I worked | `transcripts/HOW_I_WORKED.md` (one page), then one log per session in `transcripts/`, the decisions in `docs/decision_log.md`, lessons in `LEARNINGS.md`. |

## Run it

Needs Python 3.11+, macOS or Linux. Node.js only for the optional Lighthouse page-speed check.

```bash
git clone <this repo> && cd <repo>
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app/main.py        # the Workbench: http://localhost:8501
```

The five pages, their facts, sources and every model answer are in the repository, so the
Workbench shows everything **without any account or API key**.

- **Look at a page:** open `data/pages/soziale-arbeit/default.html`, or pick the programme in the
  Workbench (preview with its checks next to it).
- **Personalised versions:** `.venv/bin/python -m pipeline.run serve` starts a local page server on
  `http://127.0.0.1:8520/p/<slug>/`. The Workbench's journey map previews every version and
  shows which link picks it, e.g. `?intent=cost&stage=comparing`. By design the server keeps
  serving the default page for an interest until someone clicks *Mark live (local test only)*
  for it in the journey map. Details: `docs/personalisation.md`.
- **Tests:** `.venv/bin/pip install -r requirements-dev.txt`, then `.venv/bin/pytest -q -n 8`.
  Every check has a planted error that must make it fail (`tests/planted_errors/`).

### Run the pipeline yourself

```bash
make setup                                                 # venv, packages, browser, Lighthouse
.venv/bin/python -m pipeline.run create --programme soziale-arbeit   # one programme
make create-all                                            # every programme in config/programmes.yaml
make reproduce                                             # runs twice in a temp copy; only run times may differ
```

- **Model calls** go through a logged-in [Claude Code](https://claude.com/claude-code) CLI
  (`claude`, then `/login`), not an API key. Every answer is cached in `data/cache/llm/`, so
  re-running the five programmes needs no new model call. A new programme or a changed prompt
  does. Model per agent: `config/models.yaml` (writer and reviser Sonnet, judge Opus).
- **Search volumes** (optional, paid): DataForSEO. Copy `.env.example` to `.env` and fill in
  your own login. Without it the pipeline uses the cached volumes in `data/keywords/`; a paid call
  only happens with `--volume live --approve-usd N`.
- **Add a programme:** one entry in `config/programmes.yaml` (slug, name, degree, iu.de URL), or
  the request chat in the Workbench. No code changes; a test fails if a programme name is written
  into the code.
- What still needs a person, and why runs are reproducible: `docs/reproducibility.md`.

## How the pipeline works (short)

1. **Research:** save the programme's iu.de pages and allowed official sources (`config/sources.yaml`).
2. **Facts:** an AI extracts each fact with a word-for-word quote; code gates check the quote,
   the source and conflicts. A missing fact is a gap, never a guess.
3. **Keywords and FAQ:** search intents and questions, answered only from facts.
4. **Write and check loop:** writer → coded checks + judge → reviser, for a limited number of rounds,
   with a guard that undoes any fix that breaks something else.
5. **Personalised versions:** a hook, tool and secondary button per visitor interest and stage,
   each checked in its own page context.
6. **Release:** all hard checks pass and the score reaches the target, or the page stops with one
   card naming the person's single action.

The rules the checks enforce: `docs/principles.md`, `docs/checks.md`, `docs/style_guide.md`.

## Where things are

| Folder | What's in it |
|---|---|
| `pipeline/` | The pipeline steps, checks, personalisation and the local page server |
| `app/` | The Workbench (Streamlit) |
| `config/` | Programmes, models per agent, sources, check thresholds, personalisation rules |
| `prompts/` | One prompt per agent |
| `data/` | Saved sources, facts, model cache, pages, decisions |
| `tests/` | Tests, incl. planted errors and golden files |
| `docs/` | Rules, design, diagrams, decision log |
| `transcripts/` | Session logs: how this was built |
| `.claude/` | The helper agents used during the build (reviewers, test writer, spec guard) |

## Limits

- Prototype, local only: no CMS, no real visitors, no real emails. "Publish" marks a version
  locally.
- Images and text excerpts come from public iu.de pages, used for this case only.
- Tracking and A/B experiments are designed (`docs/experiment_plan.md`) but not built.
