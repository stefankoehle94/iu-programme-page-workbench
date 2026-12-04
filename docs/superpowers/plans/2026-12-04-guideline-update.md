# Guideline update A–E: plan (Build pages, 2026-12-04)

Source: docs/reviews/2026-12-04_guideline-update-proposal.md, approved by the user 2026-12-04
("Yes, send all"), relayed by Control. Every countable rule gets a check, with a planted error
and a known-good case. Wording rules also go into the writer, reviser and judge prompts.

## Control's call (2026-12-04): two approved rules reconciled
- **C5 vs fact_once (R1).** A section's first sentence may repeat exactly ONE value from its own
  section's table or block, the most decisive one, and then say what it means. fact_once
  allows that one lead-sentence repeat and still fails any further repeat.
- **C6.** A code-built table or block counts as the section's hard fact. C6 applies to prose
  paragraphs in why, why_iu, admission, content, recognition and FAQ answers. lead and
  contact are exempt.

## Checks (pipeline/build/guide_checks.py)
| Rule | Check | Owner |
|---|---|---|
| S3 | `stand_line`: one line "Stand der Angaben: <Monat Jahr> · <institution>". The month is the newest `source.retrieved_at` of the facts cited on the page. No other words, so no person names | code |
| S6 | `finder_text`: every fact the finder uses also shows outside the finder | code |
| U1 | `lead_form`: required fields ≤ config `lead_form.max_required`; email has type=email; first name, last name and email are `required`; one column; inline validation only on leaving a field, and the error clears once fixed | code |
| U3 | `deciding_open`: no collapsed `<details>` in a deciding section, unless marked as extra detail (`data-extra`: job role details) | code |
| U4 | `continue_cue`: the element right after the hero links to the next section; the hero is not full screen height | code |
| D3 | `model_equal_weight`: model cards share one link style and carry no badge word (config list) | code |
| D7/K4 | `sticky_bars`: at most one sticky or fixed bar; the mobile CTA bar only behind `cta.sticky_bar` (off) | code |
| D10 | `finder_rules`: ≤ 4 questions, the result is on the page at once, and no name or email field | code |
| C5 | `hard_fact_first`: a fact section's first sentence cites a fact | writer |
| C6 | `fact_density`: every prose paragraph in the C6 sections cites at least one fact | writer |
| C7 | `vague_filler`: no word from text_rules.yaml `vague_filler` | writer |
| C8 | `hook_chips`: the hook is followed directly by the chips, never alone | code |
| C9 | `tradeoff_numbers`: a sentence with a trade-off word (flexibel …) also carries a number | writer |
| E, K1–K3 | `cta_roles`: only primary and secondary button types; secondary is outline; never two filled buttons side by side; no button inside model cards, finder or contact | code |

Code-owned checks are `hidden_unless_fail` catalogue rows: only a pipeline bug breaks them.
Writer-owned checks are visible rows with reviser instructions.

## Not counted (documented only)
- **D1** (5 deciding facts in the first two screens): needs a browser to measure. With the
  approved section order, admission sits in section 6. Raised to Control.
- **D6**: covered by the Lighthouse accessibility audit (contrast, target size) and image_alt.
- **C1, C2, C4, S4**: wording rules in the prompts and the style guide; the judge reads them.

## A/B ideas (not built): docs/experiment_plan.md
- U2: 2-step vs 1-step lead form.
- The CTA swap: primary and secondary trade places.
