# SEO rules

Machine-readable settings: `config/text_rules.yaml` (`seo:`). Code: `pipeline/checks/text.py` (`check_seo`).
Each rule says where it comes from. "Ours" = a house rule, not a Google requirement.

| Rule | Source | Last checked |
|---|---|---|
| Every page has a `<title>`, distinct and descriptive. No fixed length limit (Google truncates in results) | Google: https://developers.google.com/search/docs/appearance/title-link | 2026-12-01 |
| A meta description describes this specific page; identical descriptions across pages don't help. Not required, no length limit | Google: https://developers.google.com/search/docs/appearance/snippet | 2026-12-01 |
| `noindex` (meta `robots` or `googlebot`) removes a page from Google results; it must not be blocked by robots.txt or Google never sees it | Google: https://developers.google.com/search/docs/crawling-indexing/block-indexing | 2026-12-01 |
| Every page has a meta description | Ours. Google does not require one (see row above); we want control over the snippet | 2026-12-01 |
| Meta description is in German on a German page. Unclear language = warning only (the check is a guess) | Ours (found an English one on an iu.de hub, Phase 1) | 2026-12-01 |
| Exactly one H1 holding the main title | Ours. Google has no "one H1" rule; heading order and count don't matter to Google (https://developers.google.com/search/docs/fundamentals/seo-starter-guide) | 2026-12-01 |
| `<html lang="de">` | Ours (accessibility, screen readers). Google does **not** use `lang` to detect language (https://developers.google.com/search/docs/specialty/international/localized-versions) | 2026-12-01 |

Scoring: 5 items × 20 points (`seo.points_per_item`, DRAFT). Not checked yet (later phases): near-duplicates, schema matches visible text, internal links.
