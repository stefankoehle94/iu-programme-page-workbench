# Style guide

Status: lists approved by Stefan 2026-12-01 as a starting point. They change only via the rule-improvement loop (Handover §3.5).
Word lists and thresholds live in `config/text_rules.yaml`; `pipeline/checks/text.py` reads them. If this page and the code disagree, the code wins and this page gets fixed.

## Address: Du, never Sie (gate)
- Write "Du/Dein" (capitalised, as iu.de does).
- A capitalised "Sie/Ihnen/Ihr/Ihre…" in the middle of a sentence fails the page.
- At the start of a sentence it may mean "they", so it is only a warning for the judge.

## No pressure (gate, principle 4)
- No fake urgency or scarcity: see `pressure_phrases`.
- No promises no source can back: see `banned_phrases` (e.g. "absolut krisensicher", "100 % flexibel").
- Some phrases are only sometimes pressure ("nur noch", "nur bis", "garantiert"): they give a warning for the judge, not a fail (`warning_phrases`).
- Abbreviations like "z. B." don't end a sentence (`abbreviations`).

## One next step (gate, principle 3)
- Exactly one primary CTA per page, marked `data-cta="primary"`. Other links are secondary.

## Plain German (score)
- Flesch-Amstad readability score (the handover also names Wiener Sachtextformel; Flesch-Amstad picked as a DRAFT); target in `readability.target_min` (draft: 60).
- Short sentences, everyday words, explain terms on first use (glossary: later).

---

## DRAFT – Design and interaction rules (proposal 2026-12-02, NOT approved)

> Status: **DRAFT, waiting for Stefan's approval.** Not enforced by any check yet. Not added through the rule-improvement loop (§3.5); if Stefan wants these rules, they go through that loop like any other change. Numbers marked *(ours)* are our own proposals, not taken from a source. Evidence, source keys (R-…) and strength ratings are in `docs/design_system.md` (Parts 2–3). If approved, rules that can be counted should move to `config/` and get a planted-error test.

Layout and content order
- D1. The 5 deciding facts (admission, cost, time model/duration, recognition, career) are visible in the first two screens *(ours, based on NN/g's 74 % viewing-time figure)*, as text, not inside a brochure. (G1, G3; R-NNG-SCROLL, R-RNL-2025)
- D2. Deciding answers are never collapsed. Accordions only for secondary, independent detail (e.g. single modules, extra FAQ). (G2; R-NNG-ACC)
- D3. Study models are compared with the same visual weight: same button style, no badge like "Beliebt" unless a source backs it. (G9; principle 4)

Calls to action
- D4. Exactly one primary CTA per page, as in the gate above (principle 3). Header, floating contact and banners must not add a second primary button. (G4)
- D5. No promotions, discount codes or deadlines in the hero or next to the CTA. A deadline shown anywhere must be true and carry a year *(year: ours, from Handover §1 finding)*. (G5; R-UCPD Annex I.7, R-NNG-DECEPT)

Accessibility and mobile
- D6. Text contrast at least 4.5:1, interactive targets at least 24×24 CSS px, visible focus, informative images have alt text. (WCAG 2.2 SC 1.4.3, 2.5.8, 1.1.1; R-WCAG)
- D7. At most one fixed/sticky bar on small screens *(ours)*, and it must never cover a focused element. (G6; R-NNG-STICKY, WCAG 2.2 SC 2.4.11)
- D8. No render-blocking third-party scripts on our pages. (G7; R-WEBDEV-3P)

Interactivity and personalisation
- D9. Steering is chosen by the visitor and visible ("Was ist Dir wichtig?"), and it reorders blocks; it never hides a fact. (R-SUNDAR, R-AGUIRRE; Handover §5.4)
- D10. Interactive tools ask only essential inputs (≤ 4 *(ours)*; Handover §5.2 C needs one), show the result on the page at once, explain how it is worked out, and never ask for an email or name to show a result. (R-NNG-CALC1, R-NNG-CALC2; principle 5)
- D11. Steering state lives in the URL (`?intent=`), not in cookies or local storage. (R-TDDDG § 25 — legal check still open)
- D12. Don't claim an interactive feature raises conversion until our own test shows it; current outside evidence for quizzes is weak. (R-YANG, R-ASU)
