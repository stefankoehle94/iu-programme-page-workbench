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
