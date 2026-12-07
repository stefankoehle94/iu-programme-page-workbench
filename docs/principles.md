# Principles

The rules every part of the pipeline follows. HANDOVER_ClaudeCode.md is the spec
(what to build); this file holds the rules the code enforces. When a coded check
and this file disagree, the coded check wins and this file gets fixed.

## IU's principles

Quoted word for word from the case brief ("Our principles"; the brief PDF is IU's and not in the public repo):

1. We never invent a fact. Every claim on a page can be traced to a source.
2. We speak to prospects in German, informally (Du), in plain words.
3. Every page has one clear next step.
4. Personalisation helps the visitor decide. It never pressures or misleads.
5. Use only public data. No real personal data.

## Our rules (Handover §1, §11)

- Never fill a missing fact. Mark it as a gap.
- Checks before features: a check we haven't seen fail can't be trusted (planted errors).
- Every rule lives in one place (`docs/` or `config/`). Code checks are the source of truth when both exist.
- The pipeline is programme-agnostic: programmes and their URLs are data in
  `config/programmes.yaml`; study models are discovered from the sources. No programme
  name appears in code (guarded by `tests/test_programme_agnostic.py`).
- Unknown source domains are blocked until a human adds them to `config/sources.yaml`.
- Product decisions belong to Stefan. Don't decide silently.
- Keep the UI plain. Polish is not valued.
