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

Scoring: 5 items × 20 points (`seo.points_per_item`, DRAFT). Not checked yet (later phases): near-duplicates.

## Guideline update A (2026-12-04, approved "Yes, send all")

| Rule | Source | Check | Last checked |
|---|---|---|---|
| S1 Links are real `<a href>` with text that says where they go; study model pages and the IU pages for admission, financing and trial month are linked from the section that talks about them | Google link best practices | `internal_links` | 2026-12-04 |
| S3 A visible line „Stand der Angaben: <Monat Jahr> · IU Internationale Hochschule" from the newest check date of the facts the page cites; publisher IU, no person names | Google: creating helpful, people-first content („Who"): https://developers.google.com/search/docs/fundamentals/creating-helpful-content | `stand_line` (code) | 2026-12-04 |
| S4 An outside-world number keeps its publisher and „Stand" in the sentence | GEO paper (KDD 2024), effect disputed | writer rule 5g, `external_framing` | 2026-12-04 |
| S6 Important content is text: every fact the finder uses also shows outside it (cards, table, text) | Google AI features docs | `finder_text` (code) | 2026-12-04 |
| S2, S5 | see the SEO checks below | `structured_data`, `heading_order`, `title_meta_length` | 2026-12-04 |

## SEO checks the agents fix themselves (2026-12-04)

Approved by the user 2026-12-04 ("Yes"), via Control. Code: `pipeline/build/seo.py`; catalogue group "SEO & keywords". Limits live in `config/text_rules.yaml` `seo` and `config/build.yaml` (`internal_links`, `structured_data`), so a later research round can change them without code.

| Rule | Source | Check | Last checked |
|---|---|---|---|
| A link to every study model page and to the IU pages our facts come from (admission without Abitur, financing, trial month). Only URLs that are a fact's own source or a model link, never invented | Ours. Google: links help find pages and understand them (https://developers.google.com/search/docs/crawling-indexing/links-crawlable) | `internal_links` (code) | 2026-12-04 |
| Link text says where the link goes, never „hier" or „mehr" (`seo.vague_anchors`) | Google: anchor text (same page as above) | `internal_links` | 2026-12-04 |
| No broken links: every target is a saved source page or a known study model page | Ours | `internal_links` | 2026-12-04 |
| Exactly one H1; headings go H2 → H3 without skipping a level | Ours (accessibility, clear structure). Google has no heading-order rule | `heading_order` (code) | 2026-12-04 |
| Title at most 60 characters, meta description at most 155 (`seo.title_max_chars`, `seo.meta_description_max_chars`) | Ours. Google sets no length limit; it truncates in results (title-link, snippet docs above) | `title_meta_length` (writer; the reviser shortens) | 2026-12-04 |
| JSON-LD built in code from facts: EducationalOccupationalProgram (name, provider, educationalCredentialAwarded, timeToComplete, programPrerequisites from admission facts, offers only from regular price facts) and BreadcrumbList. No Course markup: Google's course info markup excludes degree overview pages | Google: https://developers.google.com/search/docs/appearance/structured-data/course-info; schema.org/EducationalOccupationalProgram | `structured_data` (code) | 2026-12-04 |
| FAQPage only word for word from the visible FAQ (`structured_data.faq_page`); optional, since FAQ rich results stopped. Nothing in the markup promises a rich result | Google changelog (above) | `structured_data` | 2026-12-04 |
| Every value in the structured data equals a fact the page cites (or the visible FAQ, the H1, the institution in config); no other property | Google: structured data must match the visible content (https://developers.google.com/search/docs/appearance/structured-data/sd-policies) | `structured_data` | 2026-12-04 |
| Every picture has alt text: IU's own alt when there is one; a picture without it is marked decorative with alt="" | Google: https://developers.google.com/search/docs/appearance/google-images (alt text); WCAG 1.1.1 | `image_alt` (code) | 2026-12-04 |

## Content structure for search and AI answers (SEO + AIEO)

Added 2026-12-02 by the keyword session. Google's own position: AI Overviews / AI Mode have
**no extra requirements**; optimising for them is ordinary SEO. So most rows below are "Ours"
(house rules that help visitors and make facts easy to quote), each with its reason.
"Check" says which coded check enforces the rule, or that it is still to be built.

| Rule | Source | Check | Last checked |
|---|---|---|---|
| No special AI files or markup (llms.txt, "AI text files", special schema). Don't chunk text for AI, no "AEO/GEO" tricks | Google: https://developers.google.com/search/docs/fundamentals/ai-optimization-guide, https://developers.google.com/search/docs/appearance/ai-features | none (we don't build them) | 2026-12-02 |
| Clear structure: sections with headings that describe them | Google: ai-optimization-guide (above) | page builder (sections from `config/build.yaml`) | 2026-12-02 |
| Visitor-question headings where the section answers a question ("Was kostet das Studium?") | Ours. Matches how people search and ask AI assistants; builds on Google's "clear headings" | `build.yaml` `question: true`; to build: heading ends with "?" | 2026-12-02 |
| Direct answer first: the first sentence under a question heading answers it with a fact | Ours. A visitor (or an AI answer) gets the answer without reading the whole section | to build: first sentence has ≥1 fact reference | 2026-12-02 |
| Important content is text, not only images | Google: ai-features (above) | to build | 2026-12-02 |
| Structured data matches the visible text | Google: ai-features (above) | planned (`schema = visible text`, §3) | 2026-12-02 |
| FAQ section is for visitors and AI answers, not for a rich result: FAQ rich results stopped showing in Google on 2026-05-07 and the docs were removed 2026-06-15. FAQPage markup is optional and, if used, matches the visible FAQ | Google changelog: https://developers.google.com/search/updates/search_docs_updates | covered by "schema = visible text" | 2026-12-02 |
| Every FAQ answer and every number is a fact from the facts file (citable) | Principle 1 (`docs/principles.md`) | existing claim checks | 2026-12-02 |
| Entity clarity: title and H1 name the programme and degree in full (e.g. "Soziale Arbeit (B.A.)"); study model names as in `docs/glossary.yaml` | Ours. One unambiguous name per thing, for people and machines | to build | 2026-12-02 |
| Primary keyword in `<title>`. The H1 holds the primary or, if there is one, its first close variant (`priority: primary_variant`, target h1), never both. A second variant goes into one heading. Each `must_appear` keyword appears in its target (title, h1, meta, heading, section, faq, cta) | Ours; variants decided by the user 2026-12-02. Close variant = same topic, same search intent, same word stems in the same order (`pipeline/keywords/pick.py` `is_close_variant`), max 2 per page. Source: `data/keywords/<slug>.json` | keyword fit (page builder, 20 points) | 2026-12-02 |
| No keyword stuffing: no keyword lists, no unnatural repetition. Google: stuffing is about unnatural patterns, not a count | Google: https://developers.google.com/search/docs/essentials/spam-policies | to build (flag: keyword lists, same keyword > 3× in one section — threshold DRAFT) | 2026-12-02 |
| One page per programme. Never a separate page per keyword or long-tail variant (scaled content abuse) | Google: spam-policies (above) | design rule (keyword map targets sections, not pages) | 2026-12-02 |
| Long-tail keywords only where they help a visitor decide (cost, without Abitur, part-time, recognition, start) and a fact answers them. Google says there is no need to chase long-tail variants for AI; we use them for conversion, inside existing sections and the FAQ | Ours, with Google ai-optimization-guide | keyword service: no fact → no keyword (`pipeline/keywords/`) | 2026-12-02 |
| Content stays current: facts and keywords are re-checked on a schedule | Google: ai-optimization-guide (above) | keyword loop (Phase 10, see `docs/keyword_loop.md`) | 2026-12-02 |
