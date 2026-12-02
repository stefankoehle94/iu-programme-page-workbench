# Assumptions

| Assumption | Why | How to test | What changes if wrong |
|---|---|---|---|
| A programme's study-model pages are direct child pages of its hub URL (`<hub>/<model>/`) | Seen on all 5 demo hubs (Phase 1) | Run fetch for a new programme (e.g. a Master) and compare models found with the hub's "Wie möchtest Du … studieren" section | Discovery misses models; add a second rule (e.g. read the model-choice section) |
| FAQ answers are in the static HTML, so no browser rendering (Playwright) is needed | Phase 1: answers found in `text.txt` for hubs and the 3 IU-wide FAQ pages (about 31–33 answers each) | Compare a Playwright render with `text.txt` for one page | Add Playwright as a fallback fetch method |
| FAQ structured data (JSON-LD) matches the visible FAQ text | Phase 1: all 27 JSON-LD answers on 5 pages also appear word for word in the visible text | Re-check after every re-fetch | Quotes must come from visible text only |
| The 14 IU-wide pages in `config/iu_wide_pages.yaml` cover admission, cost, time model and recognition for all programmes | Picked from hub links, grouped by deciding question | Phase 2: list fields still missing after extraction | Add pages to the config (no code change) |
| `www.iu.de` (exact host) is the only tier-1 domain needed for Phase 1–2 | Stefan approved it on 2026-12-01 | Phase 2: count facts that need another domain | Stefan adds domains to `config/sources.yaml` |
| A snapshot from 2026-12-01 is fresh enough for the case | Prices and promos change often | Phase 10: scheduled re-fetch compares hashes | Facts and pages get flagged `needs_update` |
| Simulated visitor behaviour (Phase 7–8) reflects nothing real | No IU traffic data in the case | n/a: always labelled "simulated" | Swap in real tracking later |
| Simulated visitors: 4 visitor types (none 40 %, ohne-abitur / berufsbegleitend / quereinstieg 20 % each), their scroll and CTA chances per page (`config/simulation.yaml`) | Needed to show the tracking loop works; no IU traffic data | n/a: made-up numbers, always labelled "simulated" | Replace with real tracking data; the numbers decide nothing real |
| Sections sit evenly along the page, so scrolling to d % means every section in the first d % was reached (simulator only) | Simple, and real browsers send the real event | Compare simulated with real section_reached events once real visits exist | Weight sections by their real height |
| Control page = today's iu.de hub snapshot; links whose text is in `control_cta_labels` (`config/tracking.yaml`) count as its CTAs | Today's page has no CTA markers; the labels are the ones seen on the hub snapshots | Count labels on the other hub snapshots | Add labels to the config (no code change) |
| "Section reached" cannot be measured on the control page (no section markers) | Guessing sections from headings would be inventing | n/a | Reports compare scroll depth instead; marked as a gap |
