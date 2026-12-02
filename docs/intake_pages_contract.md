# Brief `pages:`: the page tree from the chat intake (2026-12-02)

**Status:** shape proposed by the Page builder, accepted by the Workbench session (writer of
the key via the chat intake). One addition requested: an optional `label`. Fact checking still
to confirm. Plan approved by the user 2026-12-02 (chat intake, Sonnet).

## Why

A new programme has no iu.de pages, so Fact checking can't discover its layers. The intake
asks the user for the page tree and writes it into the brief. The Page builder reads `pages:`
to build one page per entry when the programme has no layers file.

## Shape (in `data/briefs/<slug>.yaml`)

```yaml
pages:                       # the page tree; programme entry optional
  - {layer: programme,   scope: "",                      model: null}
  - {layer: study_model, scope: fernstudium,             model: Fernstudium}
  - {layer: variant,     scope: fernstudium/180-ects-de, model: Fernstudium, label: "180 ECTS"}
```

| key | rule |
|---|---|
| `layer` | `programme`, `study_model` or `variant` |
| `scope` | lowercase URL slugs (a-z, 0-9, single hyphens) joined by `/`; `""` for programme. Same as Fact checking's `fact["scope"]` and `data/sources/layers_<slug>.json` |
| `model` | the study model's display name; required for study_model; a variant without one inherits its parent study model's |
| `label` | optional, requested by the Workbench: the name people read for a variant (e.g. "180 ECTS", "Duales myStudium"); link label on pages, scope label in the Workbench. Not a fact |

**Page builder rules:** the layers file wins when it exists (iu.de pages exist). A brief
without `pages:` = layer pages "not run" (never guessed); only the overview builds. `pages:`
that isn't a list of mappings is an error.

**Intake rules (Workbench, checked by code before saving):** `model` from `study_models` in
`config/fact_fields.yaml`; first scope segment a key of `model_url_segments`; each scope once;
a variant's parent study_model is listed. No URLs, no facts, no personal data. Values only from
what the user said or picked from the fixed lists. `app/briefs.py` is not changed until the
intake is built (Control).

## Open

- Fact checking: confirm the scope format matches the layers file, and whether variant labels
  for discovered programmes (today "ds", "dms") also come from `label` or from config.

## Decisions on the open engineering questions (Page builder, 2026-12-02; Fact checking to confirm b and c)

- **a) Per-programme `own_page` override: no.** Which pages exist is the tree itself: the iu.de pages (layers file) or the brief's `pages:`. A second switch per programme could disagree with the tree. config/page_types.yaml `layer_pages` stays the one global switch, already used for the user's earlier "study models only" choice. Add an override only if the user asks for one.
- **b) The Page builder reads `pages:` directly. Fact checking does not copy it into a layers file.** One reader of one source, so there is no copy that can go stale. Fact checking reads the same key if it needs scopes for brief facts. `pipeline/build/request.load_layers`: layers file if present, else brief `pages:`, else None ("not run").
- **c) Variant labels are data, never config.** For brief programmes they come from `label` in `pages:`. For discovered programmes, Fact checking writes `label` into the layers file entries, taken from the variant page's own heading (e.g. "Duales myStudium"). If no label is given, the page falls back to the scope slug with hyphens as spaces. Not config/fact_fields.yaml: it holds field rules, not per-programme names, and it would need an edit for every new variant (against "no per-programme hand look-ups").
