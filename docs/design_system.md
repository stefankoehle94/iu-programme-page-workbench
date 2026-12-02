# IU design system (as found) + gaps + interactivity evidence

Status: **DRAFT research note, 2026-12-02.** Nothing here is a decision. Recommendations are proposals for Stefan.
Scope: what today's iu.de programme pages look like and how they are built, whether that is best practice, and whether more interactivity is worth it.

How to read this file
- Every value cites where it came from (source key below + selector, class or section id).
- Missing or unverified things are written as **GAP**.
- Research claims carry **source + date + evidence strength**:
  - **Strong** = law/standard text, peer-reviewed meta-analysis or peer-reviewed experiments
  - **Medium** = NN/g user research, large surveys, a controlled A/B test published by Google
  - **Weak** = vendor or agency case study, single-institution self-report, expert opinion

---

## Source key

| Key | What | Where / when |
|---|---|---|
| **S-HUB** | Hub page Soziale Arbeit | `data/sources/src_iu-de_bachelor_soziale-arbeit/snapshot.html` (fetched 2026-12-01T20:17Z) |
| **S-FS** | Model page Fernstudium | `data/sources/src_iu-de_bachelor_soziale-arbeit_fernstudium/snapshot.html` |
| **S-DS** | Model page Duales Studium | `data/sources/src_iu-de_bachelor_soziale-arbeit_duales-studium/snapshot.html` |
| **S-ALL** | All 14 programme snapshots | `data/sources/src_iu-de_bachelor_*/snapshot.html` (section ids compared) |
| **CSS-APP** | Main stylesheet (Tailwind v4.3.5 build) | `https://www.iu.de/build/assets/app-Ytm5Iq1Y.css`, fetched 2026-12-01T23:44Z (191,678 bytes). **Limit:** the copy sits in a scratch folder, not in the repo, so Part 1 CSS values can only be re-checked by fetching this URL again (it is content-hashed, so the same URL should give the same file) |
| **CSS-CARD** | Card/slope styles | `https://www.iu.de/build/assets/card-Dhas-fQt.css` (same fetch) |
| **CSS-NAV** | Navigation menu | `https://www.iu.de/build/assets/navigation-menu-BrpFT_CH.css` (same fetch) |
| **CSS-USP** | USP headline | `https://www.iu.de/build/assets/app-7Sxvl8nW.css` (same fetch) |
| **INLINE** | Only inline `<style>` on S-HUB | sets `html{background-color:oklch(1 0 0)}`, `html.dark{…oklch(0.145 0 0)}` |

All four stylesheets are linked identically from all 56 `<link>` references across the snapshots (S-ALL). Only www.iu.de was fetched (tier 1). Nothing else was fetched from other domains for part 1.

---

## Part 1 — The extracted system

### 1.1 Tech base
| Item | Value | Source |
|---|---|---|
| CSS framework | Tailwind CSS v4.3.5 (utility classes) | CSS-APP header comment |
| Component framework | Vue (Vue runtime, pinia, reka-ui primitives) rendered from Storyblok | S-HUB `<link rel=modulepreload>`: `runtime-dom.esm-bundler…js`, `pinia…js`, `storyblok…js`, `IuStoryblokComponent…js`; ids like `reka-accordion-trigger-v-4` |
| Page language | `<html lang="de">` | S-HUB |
| Viewport | `width=device-width, initial-scale=1` | S-HUB `<meta name=viewport>` |
| Images | Cloudinary (`res.cloudinary.com/iugroup/…`, `q_auto:eco`, `f_jpg`/webp) | S-HUB hero `<img>` |
| Third-party scripts in `<head>` | AB Tasty (`try.abtasty.com`), Varify (`app.varify.io`, gated by Usercentrics `data-usercentrics="Varify.io"`) | S-HUB `<script src>`; both are A/B-testing tools |
| Structured data | `Course`, `Offer`, `Organization` on all three pages; `FAQPage` + `Question`/`Answer` on S-HUB and S-FS (not on S-DS) | `"@type"` counts in S-HUB, S-FS, S-DS |

### 1.2 Colours
Brand palette (CSS-APP `:root`):

| Token | Value | Notes |
|---|---|---|
| `--app-color-blue` (default accent base) | `#00f9ff` | Default accent: `:root,[data-color-accent=blue]` sets `--app-color-accent-base: var(--app-color-blue)` |
| `--app-color-blue-light` / `-dark` | `#d2fafb` / `#02e7ed` | accent light / dark |
| Other accents | pink `#ff6aff`, yellow `#fffe00`, green `#59ff00` (+ light/dark each) | `[data-color-accent=pink|yellow|green]` |
| `--color-gray-1000` (text, button borders) | `#1d1d1f` | `@theme` `:root,:host` |
| Gray scale | 50 `#f3f3f5`, 100 `#e7e7ea`, 200 `#d9d9dd`, 300 `#cacacf`, 400 `#b8b8be`, 500 `#a5a5ab`, 600 `#8e8e95`, 700 `#75757b`, 800 `#59595e`, 900 `#3b3b3f` | `:root,:host`; 500 from `.text-gray-500` |
| Success | `#1c9b1a` (dark `#066a06`, light `#78cd77`, lighter `#edf8ed`) | `--app-color-green-success*` |
| Error | `#ff4757` (dark `#e63d4b`, light `#ffb5bc`, lighter `#fff0f2`) | `--app-color-red-error*` |

Section themes (CSS-APP `[data-theme=…]`): each section sets a theme that remaps the semantic tokens.

| Theme | Section background (`--app-color-block`) | Used on S-HUB |
|---|---|---|
| `white` | white | 5× |
| `gray` | gray-50 `#f3f3f5` | 4× |
| `scheme-light` | accent light `#d2fafb` | 1× (`#studienmodell`) |
| `scheme` | accent base `#00f9ff`; primary button turns gray-1000 with white text | not on S-HUB |
| `dark` | gray-1000; text white | not on S-HUB |
| `pink/yellow/green/blue` | the accent's light colour | not on S-HUB |

Semantic tokens in theme `white` (CSS-APP `:root,[data-theme=white]`): text `--app-color-foreground-default` = gray-1000; cards `--app-color-component` = gray-50; card/section strokes = gray-200; focus stroke = gray-1000.

Measured contrast (WCAG formula, computed by us from the hex values above):

| Pair | Ratio | WCAG 2.2 SC 1.4.3 (4.5:1 text) |
|---|---|---|
| Body text gray-1000 on white | 16.8:1 | passes |
| Primary button text gray-1000 on accent `#00f9ff` | 12.8:1 | passes |
| Text gray-1000 on scheme-light `#d2fafb` | 15.1:1 | passes |
| Accent `#00f9ff` on white (if used as text or icon) | 1.3:1 | fails; not seen used as text on white in S-HUB |

### 1.3 Fonts
| Item | Value | Source |
|---|---|---|
| Body + headings | **Source Sans Pro**, fallback `ui-sans-serif, system-ui, sans-serif` | CSS-APP `--default-font-family`, `.font-sans` |
| Loaded weights | 400 and 700 only (`.woff2`, `font-display:swap`) | CSS-APP `@font-face` |
| Serif | Source Serif Pro 400/700 is loaded via `@font-face`, but `.font-serif` maps to `ui-serif, Georgia…`, and `font-serif` appears 0× in S-HUB | CSS-APP; grep S-HUB. **GAP:** whether Source Serif is used anywhere else on iu.de was not checked |
| Weight 600 | Headings use `font-weight: var(--font-weight-semibold)` (600), but no 600 file is loaded, so the browser substitutes the nearest available weight | CSS-APP `.rich-text h1/h2/h3` |

### 1.4 Type scale
Tailwind scale (CSS-APP `:root,:host`): xs 0.75rem · sm 0.875rem · base 1rem · lg 1.125rem · xl 1.25rem · 2xl 1.5rem · 3xl 1.875rem · 4xl 2.25rem · 5xl 3rem · 6xl 3.75rem. Base line height 1.5 (`html,:host{line-height:1.5}`).

Body copy (`.rich-text`, CSS-APP):
| Element | Mobile | ≥ 48rem | ≥ 64rem | Weight |
|---|---|---|---|---|
| h1 / h2 in rich text | 2xl (1.5rem) | 3xl (1.875rem) | 4xl (2.25rem), max-width 48rem | 600 |
| h2 directly before h3 ("eyebrow") | xs, uppercase, letter-spacing 0.1em, **mono font** | — | — | 500 |
| h3 | xl (1.25rem), line height 1.556 | — | — | 600 |
| h4 | sm (0.875rem) | — | — | 600 |
| Links in text | bold, underlined; underline removed on hover | — | — | 700 |
| Lists | custom check-mark icon as bullet (SVG mask) | — | — | — |

Page H1: `<h1 class="md:w-[65%]">` inside the hero (S-HUB). **GAP:** the H1's font size comes from a parent class that was not resolved; not measured.
Hyphenation: rich-text blocks carry `hyphens-auto` (S-HUB, 21 blocks).

### 1.5 Spacing, layout, radius
| Item | Value | Source |
|---|---|---|
| Spacing unit | `--spacing: .25rem` (4px) | CSS-APP |
| Page width | `max-w-7xl` (80rem) with side padding `px-4 sm:px-6 lg:px-8` | S-HUB hero container classes |
| `.container` steps | 40rem → 48rem → 64rem | CSS-APP `.container` |
| Breakpoints used | 40rem, 48rem, 64rem, 80rem, 96rem | CSS-APP `@media (width>=…)` |
| Section padding | Most frequent vertical utilities: `py-12` (8×) and `md:py-16` (8×). **GAP:** not confirmed per section element | S-HUB class attributes (counted) |
| Back-to-back same-theme sections | top padding removed (`[data-theme=white]+[data-component=content-section][data-theme=white]{padding-top:0}`) | CSS-APP |
| Radius | buttons `rounded-full`; scale xs .125rem … 4xl 2rem | S-HUB button classes; CSS-APP |
| "Slope" section edge | `.slope{padding-bottom:calc(7% + 1rem)}` (diagonal cut via clip-path) | CSS-CARD |
| Header height | `--header-height: 120px` and `82px` (two values, one per breakpoint) | CSS-APP `body{…}`. **GAP:** which breakpoint gets which was not checked |

### 1.6 Buttons / CTAs
All buttons share: `inline-flex`, bold, `uppercase`, `rounded-full`, `border-2` in gray-1000, focus = `focus-visible:ring-2 ring-stroke-focus ring-offset-2` (S-HUB button classes).

| Variant | Look | Sizes seen | Example labels | Source |
|---|---|---|---|---|
| **Primary** | accent fill `#00f9ff`, dark text, 2px dark border; hover → accent light | `h-10 px-3 text-xs` (header), `h-13 py-4 px-6 text-sm` (in page) | "Studienplatz sichern" (`/obw/fs/`), "Weiter mit Fernstudium", "Studienbroschüre anfordern" (in `#intro`) | S-HUB `bg-button-default` |
| **Secondary** | white fill, 2px dark border + 2px inset accent ring | same | "Studienbroschüre anfordern" (header), "Weiter mit Duales Studium" | S-HUB `bg-button-secondary-default inset-ring-2` |
| **Text link button** | transparent, underlined, uppercase | `h-13` | "Studienbroschüre anfordern" in `#studienmodell` | S-HUB `bg-transparent underline` |

Observations
- On S-HUB the two study-model cards are styled differently: Fernstudium gets a **primary** button and a "Beliebt" badge, Duales Studium a **secondary** button (S-HUB `#studienmodell`). That is a visual nudge, not a neutral choice.
- Fixed header carries two CTAs at once: secondary "Studienbroschüre anfordern" + primary "Studienplatz sichern" (S-HUB, first two button entries).
- On S-FS, the time-model price cards each have their own CTA ("Vollzeit studieren", "Teilzeit I studieren", "Teilzeit II studieren" → `/obw/fs/?duration=36|48|72…`) (S-FS `#zeitmodell-&-gebühren`).

### 1.7 Components
| Component | What it does | Source |
|---|---|---|
| **Fixed header** | logo, search, EN switch, login, mega menu, 2 CTAs; `fixed top-0 z-40` | S-HUB |
| **Sticky sub-navigation** | anchor links "Studienmodell · FAQ · Kontakt · Details", `sticky top-(--header-height)`, drop shadow | S-HUB |
| **Floating contact button** | bottom right, `fixed`; opens Rückruf vereinbaren · E-Mail · Anrufen · WhatsApp | S-HUB fixed `div` |
| **Hero** | eyebrow "Fernstudium / Duales Studium", H1 "Bachelor Soziale Arbeit (B.A.)", one-line pitch, "Sprache: Deutsch", trust seals, full-width image | S-HUB (H1's parent `div[data-theme=gray]`) |
| **Trust seals in hero** | "staatlich anerkannte Hochschule" sticker, "1. Platz Fernhochschulen" seal (**empty alt text**), "Award Top Hochschule 2026" | S-HUB hero `<img alt>` |
| **AI image label** | hero image alt ends "AI-generated" plus an `ai-label` overlay image | S-HUB hero `<img>` |
| **Hero fact ribbon** (model pages) | `#hero-info-ribbon`: Dauer · Start · Studiengebühren "Ab 235,- €/Monat" + "Zur Rabattaktion →" · Akkreditierung + ZFU number | S-FS |
| **Fact box "kurz und knapp"** (model pages) | `#zusammenfassung`, 5 icon tiles: Studienmodell & Abschluss, Start, Dauer, Standorte, Gebühren | S-FS, S-DS |
| **Read-more** | intro text cut with "… Mehr anzeigen" | S-HUB `#intro`, `data-component="read-more"` |
| **Accordion** | careers and FAQ; answers collapsed by default (reka-ui collapsible) | S-HUB `#v-3`, `#faq` |
| **Study-model cards** | `unit-compare-card` ×2 with 3 USPs, CTA each | S-HUB `#studienmodell` |
| **Banner "teste uns 1 Monat"** | `#obw-banner`, theme scheme-light, primary CTA "Studienplatz sichern" | S-FS, S-DS (twice per page) |
| **Brochure form** | `#info-material`, heading "Jetzt Studienbroschüre kostenlos anfordern" + 3 benefits | S-HUB. **GAP:** no `<form>` or `<input>` in the snapshot; the form renders client-side, so its fields are unknown |
| **Semester plan** | accordion per semester + PDF downloads "Studienablaufplan", "Modulhandbuch" | S-FS `#inhalte` |
| **Price/time-model cards** | Vollzeit / Teilzeit I / Teilzeit II with own CTAs | S-FS `#zeitmodell-&-gebühren` |
| **Finanzierungs-Check** | an existing **quiz**: "verrät Dir nach einem kurzen Quiz, über welche Optionen Du Dein Studium am besten finanzieren kannst" | S-FS `#finanzierungs-check` |
| **Testimonials** | "Stimmen zu unserem Fernstudium", linking to fernstudiumcheck.de reviews | S-FS `#v-42` |
| **Cross-sell** | "Diese Studiengänge könnten Dich auch interessieren" (3 cards) | S-FS `#v-43`, S-DS `#v-13` |
| **Contact block** | "Du hast noch offene Fragen?" → Studienberatung | S-HUB `#kontakt` |
| **Lecturer profiles** | "Lerne Deine Studiengangsleitungen kennen", links to profile pages | S-FS `#v-10` |

### 1.8 Page structure / section order
Hub template is **identical on all 5 hubs** (S-ALL, named section ids in order):
`hero → #intro → (careers accordion) → #studienmodell → #info-material → #faq → #kontakt → #details`

Model-page template (S-ALL, small variations):
- Fernstudium (S-FS): `hero + fact ribbon → #usps → #zusammenfassung → #obw-banner → #inhalte → recognition note → tracks → support → lecturers → #karriere (employers) → #karriere → services → #zeitmodell-&-gebühren → #finanzierungs-check → contact → #anerkennung → #zulassung → #obw-banner → #faq → #info-material → testimonials → cross-sell → awards`
- Duales Studium (S-DS): `hero → #zusammenfassung → #obw-banner → #studienmodelle → #inhalte → contact → #obw-banner → #usps → #info-material → #karriere → cross-sell → partners`

Where the 5 deciding questions (Handover §2) sit today:
| Question | Hub (S-HUB) | Fernstudium (S-FS) |
|---|---|---|
| Can I get in? | only as collapsed FAQ questions (NC, ohne Abitur) | `#zulassung`, near the end |
| Can I afford it? | not on page; promised inside the brochure ("Preise im Detail") | hero ribbon + `#zusammenfassung` + `#zeitmodell-&-gebühren` |
| Can I manage it? | collapsed FAQ ("Wie lange dauert…") | hero ribbon + `#zusammenfassung` |
| Is it recognised? | hero seal only | hero ribbon "Staatlich anerkannt" + recognition note |
| Where does it lead? | careers accordion (collapsed) | `#karriere` |

---

## Part 2 — Gaps vs best practice

Evidence sources (all accessed 2026-12-02):

| Key | Source | Date | Type → strength |
|---|---|---|---|
| R-NNG-UNI | NN/g, K. Sherwin, "University Websites: Top 10 Design Guidelines", https://www.nngroup.com/articles/university-sites/ — 57 university sites, 33 users (US, CA, UK, TW), prospective students and parents | updated 2016-04-24 | user research → **Medium** (old) |
| R-NNG-ACC | NN/g, H. Wang, "Accordions on Desktop: When and How to Use", https://www.nngroup.com/articles/accordions-on-desktop/ | 2023-07-30 | expert guidance from research → **Medium** |
| R-NNG-SCROLL | NN/g, T. Fessenden, "Scrolling and Attention", https://www.nngroup.com/articles/scrolling-and-attention/ — eyetracking, 120 participants, 130k fixations | 2018-04-15 | eyetracking study → **Medium** |
| R-NNG-STICKY | NN/g, P. Laubheimer, "Sticky Headers: 5 Ways to Make Them Better", https://www.nngroup.com/articles/sticky-headers/ | 2021-04-04 | expert guidance → **Medium** |
| R-NNG-DECEPT | NN/g, M. Rosala, "Deceptive Patterns in UX", https://www.nngroup.com/articles/deceptive-patterns/ | 2023-12-01 | expert guidance → **Medium** |
| R-RNL-2025 | RNL, Halda & Modern Campus, 2025 E-Expectations Trend Report (US college-bound high-school students), via RNL slide deck https://www.ruffalonl.com/wp-content/uploads/2025/07/24N70-Aligning-Recruitment-Strategies-with-Student-Expectations.pdf | 2025 | vendor survey, ranked lists, US teens → **Medium-Weak** for IU (IU's audience is largely German adults) |
| R-RNL-2023 | RNL et al., 2023 E-Expectations (survey 2023-01-16 to 2023-02-20), via deck https://www.ruffalonl.com/wp-content/uploads/2023/08/25C80-E-Expectations-Series-Engaging-Prospective-Students-Through-Digital-Personalization.pdf | 2023 | vendor survey → **Weak** (deck shows few numbers; sample size not visible) |
| R-WCAG | W3C, WCAG 2.2, https://www.w3.org/TR/WCAG22/ | Recommendation version 2024-12-12 | standard → **Strong** |
| R-WEBDEV-3P | web.dev, "Load Third-Party JavaScript", https://web.dev/articles/optimizing-content-efficiency-loading-third-party-javascript | no date shown on page | Google guidance → **Medium** |
| R-WEBDEV-VOD | web.dev, "Vodafone: A 31% improvement in LCP increased sales by 8%", https://web.dev/case-studies/vodafone | 2021-03-17 | one company's A/B test → **Medium** (one case, telecom, not education) |
| R-UCPD | EU Directive 2005/29/EC (Unfair Commercial Practices), Annex I point 7, copy at https://www.legislation.gov.uk/eudr/2005/29/annex/I/data.pdf | 2005 | law text → **Strong** (application to IU needs a legal check) |
| R-CRE | Conversion Rate Experts, "How a sticky call to action increased sales by 25%", https://conversion-rate-experts.com/sticky-cta-win-report/ | undated | agency case study → **Weak** |

### Gaps (ranked by impact on the 5 deciding questions)

| # | Gap | What IU does (source) | What the evidence says | Strength |
|---|---|---|---|---|
| G1 | **Hard facts missing on the hub, where visitors land** | S-HUB has no price, duration or admission text; price is promised inside the brochure ("Preise im Detail") | Top frustrations: "difficult to find program information", "confusing admissions process", "lack of job opportunity details"; cost is among top-10 helpful topics (R-RNL-2025). Users go to external sites when they can't find info (R-NNG-UNI). | Medium (NN/g) / Medium-Weak (RNL) |
| G2 | **FAQ answers and careers collapsed** | accordions on `#faq` and `#v-3` (S-HUB) | Avoid accordions when most visitors need most of the content; they are fine for independent, secondary details and long content on small screens (R-NNG-ACC). The FAQ here *is* the 5 deciding questions, so most visitors need it. | Medium |
| G3 | **Deciding facts sit low on model pages** | `#zulassung` is the 17th section on S-FS | Users spent ~57 % of viewing time above the fold and ~74 % in the first two screens (R-NNG-SCROLL). | Medium |
| G4 | **Many competing CTAs** | header: 2 CTAs; per model card in `#studienmodell`: 2 ("Weiter mit …" + "Studienbroschüre anfordern"); brochure, "Studienplatz sichern", Rabattaktion, Finanzierungs-Check, 3 time-model CTAs, floating contact with 4 channels (S-HUB, S-FS) | Put the major CTA near the top (R-NNG-SCROLL). No rigorous study found that proves "one CTA" raises *qualified* sign-ups; one agency test saw the lowest-commitment CTA get the most clicks but fewer sales (R-CRE). The one-CTA rule rests on IU's own principle 3, not on outside proof. | Weak (outside evidence) |
| G5 | **Promotion and deal links at the top** | hero ribbon "Zur Rabattaktion →" (S-FS); "Fernstudium-Rabattaktion" CTA | Falsely stating that an offer is available only for a very limited time is unfair in all circumstances (R-UCPD Annex I.7). Scarcity/urgency is only acceptable when true (R-NNG-DECEPT). **GAP:** whether IU's deadlines are true was not checked; the case's principle 4 already rules pressure out. | Strong (law) / Medium |
| G6 | **Stacked fixed elements on small screens** | fixed header (82–120 px) + sticky sub-nav + floating contact button (S-HUB: `div.fixed.top-0`, `div.sticky.top-(--header-height)`, `div.fixed.right-0.bottom-0`) | Keep sticky headers short, opaque, only if users need them during the session (R-NNG-STICKY). Focused elements must not be fully hidden by author content (WCAG 2.2 SC 2.4.11, R-WCAG). **GAP:** not measured on a real phone. | Medium / Strong |
| G7 | **Two A/B-testing scripts in `<head>`** | AB Tasty + Varify (S-HUB) | A/B-testing scripts can block rendering even when async; decide variants server-side where possible (R-WEBDEV-3P). One A/B test: 31 % better LCP → 8 % more sales (R-WEBDEV-VOD). **GAP:** we did not measure iu.de's Core Web Vitals. | Medium |
| G8 | **Image without alt text** | "1. Platz Fernhochschulen" seal has `alt=""` (S-HUB) | Non-text content needs a text alternative (WCAG 2.2 SC 1.1.1, R-WCAG). If the seal is informative, empty alt hides that claim from screen readers. | Strong |
| G9 | **Unequal styling of study models** | Fernstudium: primary button + "Beliebt" badge; Dual: secondary (S-HUB `#studienmodell`) | No direct study found. Under principle 4 a neutral comparison helps the visitor decide; "Beliebt" is a claim that needs a source. | — (principle, not evidence) |

What already matches best practice (keep)
- Du in headings (e.g. S-HUB `#studienmodell` h2 "Wie möchtest Du Soziale Arbeit (B.A.) studieren?"), `<html lang="de">`, FAQPage/Course JSON-LD (S-HUB).
- Strong text contrast (16.8:1, 12.8:1; table 1.2) and visible focus rings (`focus-visible:ring-2`, S-HUB) → WCAG 2.2 SC 1.4.3 (R-WCAG).
- Reduced-motion support exists (`@media (prefers-reduced-motion:reduce)`, CSS-APP).
- AI images are labelled (S-HUB hero).
- Model pages have a fact box early (`#zusammenfassung`) and publish the module handbook as PDF (S-FS).
- Lecturer profiles and recognition note: NN/g found faculty info persuades prospective students (R-NNG-UNI, video "Faculty Pages…" listed on nngroup.com; **GAP:** video not watched).

Not researched (gaps in this note)
- Mobile-specific conversion data for German adult learners: none found.
- Readability of current copy: covered by our own Flesch-Amstad check (`docs/style_guide.md`), not repeated here.
- Barrierefreiheitsstärkungsgesetz (BFSG): whether it applies to IU's enrolment flow is a **legal question** — not researched.

---

## Part 3 — Interactivity for personalisation: evidence and recommendation

Stefan's assumption: *more interactivity (quizzes, configurators, "which study model fits me", questions that steer content) improves personalisation and conversion.*

### 3.1 Evidence

| Key | Source | Date | Strength |
|---|---|---|---|
| R-YANG | Yang, F. & Shen, F., "Effects of Web Interactivity: A Meta-Analysis", *Communication Research* 45(5), 635–658, doi 10.1177/0093650217700748 — 63 studies, N = 13,484 | 2018 | **Strong** (meta-analysis) |
| R-SUNDAR | Sundar, S. S. & Marathe, S. S., "Personalization versus customization: The importance of agency, privacy, and power usage", *Human Communication Research* 36(3), 298–322 (abstract + Penn State summary read, not full text) | 2010 | **Strong-Medium** (peer-reviewed experiments; not full text) |
| R-AGUIRRE | Aguirre, E. et al., "Unraveling the personalization paradox", *Journal of Retailing* 91(1), 34–49, doi 10.1016/j.jretai.2014.09.005 (abstract read) | 2015 | **Strong-Medium** (field study + 3 experiments; ads, not study pages) |
| R-SCHEIB | Scheibehenne, B., Greifeneder, R. & Todd, P. M., "Can There Ever Be Too Many Options? A Meta-Analytic Review of Choice Overload", *Journal of Consumer Research* 37(3), 409–425 — 50 experiments, N = 5,036 | 2010 | **Strong** (meta-analysis) |
| R-NNG-CALC1 | NN/g, T. Kohler, "Calculators and Quizzes: User Expectations", https://www.nngroup.com/articles/calculator-expectations/ | 2024-03-22 | **Medium** (qualitative research) |
| R-NNG-CALC2 | NN/g, T. Kohler, "12 Design Recommendations for Calculator and Quiz Tools", https://www.nngroup.com/articles/recommendations-calculator/ | 2024-04-19 | **Medium** |
| R-RNL-2025 | see Part 2 | 2025 | **Medium-Weak** |
| R-ASU | Arizona State "DegreeMe" quiz: 10.9 % request-for-info rate vs 3.9 % site-wide; application starts 4.9 % vs 4.7 %, first 90 days — reported in a designer's portfolio (https://coda.io/@jordanchendrickson/jordanhendricksonportfolio/degreeme-10), not by ASU | not dated | **Very weak** (self-selected users, no control group, unverified) |
| R-TDDDG | § 25 TDDDG (formerly TTDSG), https://www.gesetze-im-internet.de/ttdsg/__25.html | in force | **Strong** (law text; application needs a legal check) |
| R-WEBDEV-3P | see Part 2 | — | **Medium** |

**For the assumption**
1. Interactivity goes with more enjoyment, more positive attitudes and stronger behavioural intentions (R-YANG). — Strong
2. Calculators and quizzes give expert-style guidance without talking to anyone or committing; users like them when short and immediate (R-NNG-CALC1/2). — Medium
3. US students list "lack of personalized content aimed at students' interests" among their top-10 website frustrations (R-RNL-2025). — Medium-Weak
4. A university quiz saw higher request-for-info rates among quiz users (R-ASU). — Very weak; the application-start rate barely moved (4.9 % vs 4.7 %).

**Against / limits**
1. Interactivity did **not** reliably improve knowledge gain or recall (R-YANG). Feeling engaged ≠ understanding the 5 deciding facts better. — Strong
2. *Perceived* interactivity mattered more than objective interactivity (R-YANG): a heavy quiz is not needed to feel interactive. — Strong
3. No independent or peer-reviewed study was found that shows degree-finder quizzes raise **enrolments** (search 2026-12-02). Vendor claims seen in search results show no method and are not used here. — gap in the evidence
4. Choice overload averages out near zero across studies (R-SCHEIB). So "fewer options always convert better" is not proven either; quizzes can't be justified by "we reduce choice" alone. — Strong
5. Users feel tricked when results are gated behind contact details; too few questions look incapable of personalising, many questions with generic output look useless (R-NNG-CALC1). — Medium
6. Tools get abandoned when they aren't easy to use; ask only essential inputs; allow guest use (R-NNG-CALC2). — Medium

**Risks**
- **Privacy / consent.** Storing or reading information on the visitor's device needs consent unless strictly necessary for a service the visitor explicitly asked for (R-TDDDG § 25). Saving quiz answers in cookies/localStorage across visits is likely consent-bound; **legal check needed**. Principle 5 (no personal data) already limits this.
- **Hidden data use backfires.** Personalisation based on data collected covertly lowered click-through; overt collection plus trust cues reversed that (R-AGUIRRE). → Make every steering question visible and say what it changes.
- **Agency.** People who are privacy-concerned or experienced preferred *customisation* (they choose) over *personalisation* (the system infers) (R-SUNDAR). → Visitor-chosen chips (Handover §5.2 B) fit better than hidden inference.
- **Performance.** Client-side tools add JavaScript; A/B and third-party scripts can block rendering (R-WEBDEV-3P).
- **Accessibility.** Every interactive control needs keyboard use, visible focus, 24×24 CSS px targets (WCAG 2.2 SC 2.5.8) and no repeated entry of the same answer within one process (SC 3.3.7) (R-WCAG).
- **Hiding facts.** A quiz that hides content until answered conflicts with Handover §5.4 ("hiding facts" is a "never").

### 3.2 Verdict
- **Partly supported.** Light, visitor-controlled interactivity is likely to make the page feel more helpful (strong evidence on attitudes), but **there is no good evidence that quizzes raise qualified sign-ups or enrolments**, and interactivity does not by itself improve understanding.
- The strongest evidence points to **what** is shown (facts early, not collapsed) more than **how interactive** it is (Part 2, G1–G3).
- IU already runs one quiz (Finanzierungs-Check, S-FS) and two A/B tools (S-HUB); IU could answer the conversion question with its own data. → **Question for IU.**

### 3.3 Recommendation (proposal for Stefan, not decided)
1. **Default page first:** complete, static, all 5 deciding facts visible without clicking (matches Handover §5.1).
2. **One light steering element:** "Was ist Dir wichtig?" chips (mechanism B) that **reorder**, never hide, blocks; state kept in the URL (`?intent=`), not stored on the device (avoids § 25 TDDDG questions).
3. **Decision helper only if built from facts:** 2–4 inputs, result shown instantly on the page, no email gate, explain how it is calculated (R-NNG-CALC1/2) — mechanism C.
4. **No multi-step quiz now.** Evidence for conversion is too weak; cost (build, a11y, performance) is real.
5. **Measure, don't assume:** in Phase 7–8, compare default vs default+chips on CTA rate *and* "deciding-question section reached"; simulated results prove only that the loop works (Handover §6.1).

### 3.4 Open questions for Stefan
1. Should chips reorder only, or may they also shorten the page (hide blocks)? Handover §5.4 says never hide facts — confirm.
2. Is a decision helper (C) in scope for Phase 6, or stretch only?
3. Ask IU: results of the Finanzierungs-Check quiz and of AB Tasty/Varify tests (do they show quiz users enrol more?).
4. Keep IU's visual tokens (cyan accent, Source Sans Pro, uppercase pill buttons) for our pages, or plain HTML? The brief values a plain page.
5. Who checks the two legal questions (UCPD deadlines on promos, § 25 TDDDG for any stored state)?

> Open question 4 was answered by Stefan on 2026-12-02 ("replicate it, you are also allowed to reuse the pictures"): our pages use IU's look. See Part 4.

---

## Part 4 — Replicating the IU look on our pages (2026-12-02)

Task from Control (Stefan's words: "scrape the page, understand the design language and replicate it, you are also allowed to reuse the pictures"). Files: `templates/page.css`, `templates/programme.html.j2`, generated `templates/assets.j2` + `templates/fonts.css`, `pipeline/images/reuse.py`, `data/images/`.

### 4.1 Extra sources (read 2026-12-02)
| Key | What |
|---|---|
| **LIVE** | Computed styles read in a browser from https://www.iu.de/bachelor/soziale-arbeit/ on 2026-12-02 at 1280 px and 375 px width (cookie banner: essential cookies only) |
| **CSS-APP** | as Part 1; adds `.frame-mask` (hero picture shape) |

### 4.2 Tokens added to Part 1
| Token | Value | Source |
|---|---|---|
| H1 | Source Sans Pro 700, uppercase, 30 px → 48 px (md), letter-spacing −0.6 px → −1.28 px, line-height 150 %, each line on its own cyan box (`bg-accent px-3 md:px-4 box-decoration-clone`) | LIVE `h1 > div > span.headline-h1` |
| Hero eyebrow | black box, white 24 px bold uppercase ("Fernstudium / Duales Studium") | LIVE `span.bg-black.text-white` before H1. **Not used:** on our page it would be a fact without a fact id |
| H2 | 24 px → 36 px, 700, line-height 1.25 | LIVE `h2.headline-h2` (`text-2xl md:text-4xl`) |
| H3 | 18 px → 24 px, 700, leading-tight | LIVE `h3.headline-h4` (`text-lg md:text-2xl`) |
| Body | 16 px / 24 px, 400 | LIVE `main section p` |
| Section label | cyan box, 14 px bold uppercase, height 24 px, padding 4 px, radius 2 px ("FAQ", "Kontakt") | LIVE `#faq span.bg-accent` |
| Section padding | 48 px → 64 px (`py-12 md:py-16`) | LIVE `main section` (confirms the Part 1 GAP) |
| Section rhythm | hero gray → white/gray alternating; `#studienmodell` scheme-light | LIVE `section[data-theme]` order |
| Card | white, 2 px border accent-dark `#02e7ed`, radius 8 px, padding 48/24 px | LIVE `[data-component=unit-compare-card]` |
| FAQ rows | question 24 px bold, row padding 12 px, 1 px gray-200 divider, "+" on the right | LIVE `#faq button`, screenshot |
| Hero picture | 1088 × 624 frame, "folder tab" mask path, cyan stroke, starts right of the text column, bleeds off the right edge; mobile: full width above the H1, H1 overlaps its lower edge | CSS-APP `.frame-mask`; LIVE `img.frame-mask` parents |
| Sub-navigation | below the hero, sticky, gray-50, shadow `0 4px 4px rgba(0,0,0,.25)` | Part 1 §1.7; LIVE screenshot |
| Footer | black `#000`, white text/logo | LIVE `footer` |

### 4.3 Component map (IU → our template)
| IU component | Ours | Kept / changed and why |
|---|---|---|
| Fixed header with 2 CTAs, mega menu, search, login | `header.site-header`: logo only | **Changed.** Exactly one primary CTA per page (principle 3, gate). Menu/search/login would link to pages we don't have |
| Hero (eyebrow, H1, pitch, framed picture, seals, "AI" label) | `section.hero`: H1 in cyan line boxes, hero sentences, framed picture, "KI-generiert" label | **No seals** (claims without a fact id). Label in German |
| Sticky sub-navigation | `nav.subnav` after the hero, one link per section | same pattern; labels are section names, not facts |
| Section label + H2 | `span.label` + `h2` per section | same |
| "Kurz und knapp" tiles | `section.factbox` tiles | IU card style (accent-dark border) |
| Text + picture block | `.with-picture` (text left, 2:1 picture right; stacked on mobile) | same rhythm |
| Tables | plain rows, bold header with dark rule | IU has no table component on hubs; styled with IU tokens |
| FAQ accordion | `<details open>` rows with +/− | **Open by default:** the answers are deciding facts (style guide DRAFT D2); visitors can still close them. No JavaScript |
| Brochure section (`#info-material`) + primary button | `section.next_step` + `a.cta[data-cta=primary]` | the one primary CTA (pill, accent, 2 px border, uppercase, 52 px high) |
| Floating contact button, chat, WhatsApp | — | not used: would be extra next steps and third-party services |
| Footer | black band with white logo | no links (no pages behind them) |

### 4.4 Pictures, logo, font — decision log
- **Local copy, embedded as `data:` URIs** (not hot-linked). Reasons: our local server only allows `'self'` and `data:` (`pipeline/serve/pages.py` CSP); a hot-link would send every visitor's request to res.cloudinary.com (principle 5); one self-contained HTML file is easy to publish later. Cost: the page HTML grows to about 440 KB.
- **Provenance:** `data/images/<programme>/manifest.json` holds source URL, source snapshot id, fetch time, sha256, alt text, AI label basis and rights note. `pipeline/images/reuse.py` checks it (allowed host, URL present in that programme's snapshot, hash, alt text present and without claim words) — tests in `tests/test_page_design.py` with planted errors.
- **Choice:** people photos only. No seals, rankings, partner logos or lecturer portraits (they would be claims or real people). AI label shown only where IU's own alt text says "AI-generated".
- **Alt texts** are German, describe the picture only, and make no claim.
- **Font:** Source Sans Pro 400/700 (SIL Open Font License), the files IU serves.
- **Programmes without a manifest** render without pictures (tested).

### 4.4b Round 2–3 decisions (2026-12-02)
- **Primary CTA in the hero**, above the fold (Stefan via Control). The same next step is repeated as IU's outline button in the header and in "Dein nächster Schritt" (`data-cta="secondary"`, same `href`), so exactly one primary CTA remains.
- **Logo only with the banner** (Stefan: "Yes, both"): the template renders the case-study banner (text from `config/tracking.yaml`, the server swaps in its own, so it shows once). `pipeline/images/reuse.py: page_design_problems` fails a logo without banner, a header button with another target, primary styling or a primary mark (planted tests).
- **Hero picture at 36 %** from 64rem (IU about 34 %). The cyan H1 boxes may overlap its edge, as on IU; body text and the button stop at 34 %, so no reading text sits on the photo. 44 % below 64rem.
- **"Kurz und knapp"** copies IU's `#zusammenfassung`: icon, 24 px bold title, values; no cards.
- **Paragraphs** hold at most 2 sentences; reading text 18 px / 1.6.
- **Manifests for all 5 programmes** (3–4 own photos each). Not used: pictures implying a job the degree may not lead to (e.g. a therapy session for Psychologie), other programmes' heroes, seals, logos, portraits.
- **Status tokens** for the Workbench: `--success #066a06`, `--success-light #edf8ed`, `--error #c42b38` (derived, IU's reds fail 4.5:1 as text), `--error-light #fff0f2`.

### 4.5 Differences that remain (desktop 1280 px, mobile 375 px)
1. No hero eyebrow ("Fernstudium / Duales Studium"): it would need a study-model fact with an id. Could come from the build as a field.
2. Header has one outline button (same next step), but no menu, search or login (no pages behind the links).
3. No trust seals in the hero, no floating contact button.
4. Hero picture starts at 36 % (IU about 34 %).
5. FAQ answers are open (IU: closed).
6. 3–4 pictures per programme (IU hubs use more).
7. Readability score barely moves (42.2 → 41.8): section labels and "KI-generiert" add a few short words. It was below target (60) before this change.

### 4.6 Picture selection is a pipeline step (2026-12-02)
Stefan's rule: "write a system that's reproducible". The hand-picked lists and hand-written alt texts of §4.4 are replaced.
- **Command:** `python -m pipeline.images.select --all` (any programme in `config/programmes.yaml`). Rules: `config/images.yaml`. Code: `pipeline/images/select.py`, with no programme names in it.
- **Candidates:** every `<img>` in the programme's own snapshots, hub first.
- **Exclusions** (each logged with rule + reason in `data/images/<programme>/selection_log.json`): SVG, seal/award/logo, portrait (1:1), IU's AI badge, cross-sell/partner/award/lecturer/testimonial sections, another programme named in IU's alt (matched against IU's own programme menu), another degree level's folder (e.g. MBA), no usable IU alt text, a licensed profession no usable fact grants (Psychotherapeut:in, Psycholog:in, Ärztin/Arzt, Pflegefachkraft), a claim in the alt text.
- **Alt texts:** IU's own alt, cleaned by rule (IU page prefixes and the "AI-generated" suffix removed; the suffix sets the AI label). No model by default (`alt_model: false`). Without an IU alt the picture drops out.
- **Output:** `manifest.json` (generated, rules version + snapshot hashes inside), `selection_log.json`, `downloads.json` (file, sha256, fetch time; a file is fetched only when missing or changed). A second run gives byte-identical manifests (tested).
- **Result:** every programme has a hero; 2–4 pictures each. Diff old vs new: side-session notes `design/image_selection_diff.md`.
