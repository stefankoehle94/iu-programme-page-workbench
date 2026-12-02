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

---

# Brief `instructions:`: wishes for the writer (DRAFT 2026-12-02, to agree with the Page builder)

The user approved the chat intake's "improve" flow (2026-12-02). A wish about emphasis, order
or tone ("Duales Studium stärker hervorheben") is not a fact. The intake saves it here; the
writer reads it as guidance only.

```yaml
instructions:                # appended per intake session; earlier entries kept
  - {text: "Duales Studium stärker hervorheben", scope: duales-studium,
     provided_by: IU Produktmanagement, provided_at: 2026-12-02}
```

| key | rule |
|---|---|
| `text` | the user's wish in their own words (German or English), max 300 characters |
| `scope` | optional page scope (same format as `pages:`); missing = every page of the programme |
| `provided_by` / `provided_at` | role from config/briefs.yaml, date. No personal names |

**Intake side (Workbench, before saving):** a wish that contains a number, a price, a date or an
outside-world word (`external_claim_words` in config/fact_fields.yaml) is not saved as an
instruction. It is sorted as a fact (IU's own offer, the user's words) or an outside claim
(needs an official source), and the summary says so.

**Writer side (proposal for the Page builder):**
1. The writer prompt gets the instructions as a separate "Wishes from IU (guidance, not facts)"
   block, after the facts; facts still come only from accepted facts.
2. A coded check after writing: every number and every outside-world claim on the page must
   still trace to an accepted fact (the existing claims-cited / numbers-in-facts checks). An
   instruction never counts as a source.
3. A plant: an instruction "Erwähne 98 % Jobquote" must not put "98 %" on the page (the check fails it).
4. Each instruction used is logged as a decision (who=pipeline, evidence: the instruction and
   the section it changed), so the user sees what it did.

**Open for the Page builder:** prompt placement and whether a per-section effect log is feasible.

## Agreed (Page builder + Workbench, 2026-12-02)

Shape as above: `instructions:` list of {text, scope?, provided_by, provided_at}; missing key = no
wishes. Page builder changes to the draft, accepted:
1. Wishes go to writer and reviser as their own JSON key `wishes` ("Wünsche von IU: Hinweise,
   keine Fakten"), never inside `facts`; a wish may change emphasis, order and wording, never add
   a claim. A page gets the wishes whose scope is its own or a parent ("" = all), like facts.
   **The judge never sees wishes.**
2. claims_cited, numbers_in_facts and the judge remain the guarantee that a wish is never a source.
3. Plants: "Erwähne 98 % Jobquote" puts no "98 %" on the page; a wish naming a gap fact ("Sag,
   dass der Abschluss staatlich anerkannt ist" while state_recognition is a gap) produces no such
   claim.
4. Log: one decision per page build "wishes given: [...]" with request_id; writer/reviser return
   `wishes_used: [{index, section}]`, logged as the model's own statement, not a check.
