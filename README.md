# IU Programme Page Workbench

An AI pipeline that **researches, writes, checks and personalises** university programme pages
from public iu.de sources, without inventing facts, plus a local **Workbench** to run and review
it. Built as a case study for IU.

**What's inside:** five programme pages the pipeline built, all checks passed and released:
Soziale Arbeit, Psychologie, Betriebswirtschaftslehre, Gesundheitsmanagement,
Wirtschaftspsychologie.

> Case study only. Every page carries the banner „Fallstudie – nicht die offizielle IU-Seite".
> Texts and images come from public iu.de pages.

---

## 1. Run it on your machine (about 5 minutes)

You need **git** and **Python 3.11 or newer**. Check with `python3 --version`.
No account, API key or payment is needed to look at everything.

**macOS / Linux**

```bash
git clone https://github.com/stefankoehle94/iu-programme-page-workbench.git
cd iu-programme-page-workbench
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app/main.py
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/stefankoehle94/iu-programme-page-workbench.git
cd iu-programme-page-workbench
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\streamlit run app/main.py
```

Your browser opens the Workbench at **http://localhost:8501**. Stop it with `Ctrl+C`.

## 2. See the five pages exactly as they were approved

The repository holds the finished pages together with everything that made them: sources,
facts, every AI answer, and the check results. You see exactly what was released; nothing is
rebuilt.

| What | How |
|---|---|
| All programmes and their status | Workbench → **Overview**: 5 programmes, each `RELEASED` with its score |
| A page with its checks next to it | Workbench → **Page workspace**, pick a programme |
| The page alone in a browser | open `data/pages/<programme>/default.html`, e.g. `data/pages/soziale-arbeit/default.html` |
| Every check and its result | `data/pages/<programme>/report.json` |
| Why each sentence says what it says | `data/pages/<programme>/rationale.md` |
| How the system works | Workbench → **How it works** (7 short slides, then the details) |

**Personalised versions** (how the page changes per visitor) need the local page server:

```bash
.venv/bin/python -m pipeline.run serve          # Windows: .venv\Scripts\python -m pipeline.run serve
```

Then open http://127.0.0.1:8520/p/soziale-arbeit/. In the Workbench, the journey map shows every
version and the link that picks it (e.g. `?intent=cost&stage=comparing`). An interest serves the
default page until someone clicks *Mark live (local test only)* for it. More:
[docs/personalisation.md](docs/personalisation.md).

## 3. Add a page or improve one

Building or changing pages calls AI models. They run through
[Claude Code](https://claude.com/claude-code), not an API key: install it, run `claude` once
and log in with `/login`. The pipeline then uses that login.

**Add a programme**
- In the Workbench: **Overview** → *Add a programme or improve a page*. Describe it in your own
  words, e.g. „New page about Informatik". The agent asks for what's missing.
- Or by hand: add one entry to [config/programmes.yaml](config/programmes.yaml) (slug, name,
  degree, iu.de URL). Then run:

  ```bash
  .venv/bin/python -m pipeline.run create --programme <slug>
  ```

The run saves the sources, extracts the facts, writes the page and runs the checks. It either
releases the page or stops with one card that says what a person must decide. No code change is
needed for a new programme.

**Improve a page**
- In the Workbench, open the page → **Improve with the agent**, and say what's wrong.
- Or change the rules every page follows, then rebuild with the `create` command above:
  - writing rules: [docs/style_guide.md](docs/style_guide.md)
  - what a page must contain: [config/page_types.yaml](config/page_types.yaml)
  - check limits: [config/build.yaml](config/build.yaml)

**Cost and repeat runs:** every AI answer is stored in `data/cache/llm/`. Rebuilding the five
existing pages therefore needs no new AI call; a new programme or a changed prompt does.
Keyword search volumes (DataForSEO) are optional and paid. They only run with your own login in
`.env` (copy `.env.example`) and an explicit cap: `--volume live --approve-usd 0.50`.

## 4. Contribute

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q -n 8            # the full suite, about 5 minutes
```

Ground rules (details in [CLAUDE.md](CLAUDE.md)):
- **Never invent a fact.** A missing fact is a gap and shows up in the Workbench.
- **A new check needs a planted error first:** a test input that must make it fail
  (`tests/planted_errors/`).
- **No programme names in the code.** Everything programme-specific lives in `config/` or `data/`.
- **Pages come only from a pipeline run,** never edited by hand.
- **Optional full setup:** `make setup` adds the browser for script-built official pages and
  Lighthouse page-speed checks (needs Node.js).

---

## The case deliverables

| # | Asked for | Where |
|---|---|---|
| 1 | The pipeline and the five pages | Code in `pipeline/`, Workbench in `app/`; pages in `data/pages/` (see section 2) |
| 2 | The journey: how visitors arrive and where they go next | [docs/journey_v2.png](docs/journey_v2.png) |
| 3 | Personalisation, with reasoning | [docs/personalisation.md](docs/personalisation.md), full design in [docs/superpowers/specs/2026-12-06-personalisation-design.md](docs/superpowers/specs/2026-12-06-personalisation-design.md) |
| 4 | A readme so someone else can run it | this file |
| 5 | How I worked | [transcripts/HOW_I_WORKED.md](transcripts/HOW_I_WORKED.md), then one log per session in [transcripts/](transcripts/README.md) and the decisions in [docs/decision_log.md](docs/decision_log.md) |

## How the pipeline works

1. **Research:** save the programme's iu.de pages and allowed official sources.
2. **Facts:** an AI extracts each fact with a word-for-word quote. Code checks the quote, the
   source and any conflicts.
3. **Keywords and FAQ:** search intents and real questions, answered only from facts.
4. **Write and check:** a writer AI drafts the page. Coded checks and a judge AI test it, and a
   reviser AI fixes only what failed, in up to 10 rounds. A guard undoes any fix that breaks
   something else.
5. **Personalise:** a hook, tool and second button per visitor interest and stage, each checked
   in its own page context.
6. **Release:** all hard checks pass and the score reaches the target. Otherwise the page stops
   with one card naming the single thing a person must do.

Rules the checks enforce: [docs/principles.md](docs/principles.md),
[docs/checks.md](docs/checks.md). Model per agent: [config/models.yaml](config/models.yaml)
(writer and reviser Sonnet, judge Opus).

## Folders

| Folder | Contents |
|---|---|
| `app/` | The Workbench (Streamlit) |
| `pipeline/` | Pipeline steps, checks, personalisation, local page server |
| `config/` | Programmes, sources, models, check limits, personalisation rules |
| `prompts/` | One prompt per AI agent |
| `templates/` | Page HTML and CSS |
| `data/` | Saved sources, facts, AI answer cache, built pages, decisions |
| `tests/` | Tests, planted errors, golden files |
| `docs/` | Rules, design, diagrams, decisions; `docs/process/` holds working notes |
| `transcripts/` | Session logs: how this was built |
| `.claude/` | The helper agents used while building (reviewers, test writer, spec guard) |
| `HANDOVER_ClaudeCode.md` | The build brief the AI sessions worked from |

## Limits

- Prototype, local only: no CMS, no real visitors, no emails sent. "Publish" only marks a
  version inside the Workbench.
- Visitor tracking and running the A/B tests are designed ([docs/experiment_plan.md](docs/experiment_plan.md)) but not built.
- `python -m pipeline.run recheck` does not load glossary terms yet. On a page that cites a term
  (e.g. ECTS) it reports `facts_allowed` and `numbers_in_facts` as failed, although the release
  run passed them. Trust `report.json` and the Workbench.
