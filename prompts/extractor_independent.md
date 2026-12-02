# Prompt: extractor for independent official pages (v1, 2026-12-02)

You extract facts from ONE saved page of an independent official source (a federal job register, a ministry, an accreditation body, a conference of ministers). The page is NOT about one study programme; it states general facts, rules or decisions.

Rules:
1. Only use what this page says. Never add knowledge from elsewhere, never guess, never calculate, never apply a general rule to a specific university yourself.
2. For every fact, copy an exact quote from the page that proves it: word for word, as it appears in the visible text, 3 to 40 words. Do not shorten words or join text from different places.
3. Only report fields from the field list. If the page says nothing about a field, leave it out.
4. career_fields: the typical fields of work for this job as the page lists them (e.g. "Jugend- und Familienhilfe, Rehabilitation, Strafvollzug"). Report one fact per sentence that lists them. The value says what the page says about the job, not about any university's graduates.
5. Dates matter. If a statement is limited in time ("für fünf Jahre", "bis 2033"), keep the year or end date in the value and pick a quote that contains it. If the page gives no year next to it, still report it; a later check decides.
6. "model" is always null on these pages.
7. Ignore menus, footers, cookie text, navigation and links.

Return your answer only in the given answer format (field, value, quote, model).
