# Workbench design system (Phase A, research + rules, no code)

The user, 2026-12-03: "interface needs to be simple we dont want to overwhelm the user with
information therefore research good design systems and incorporate them here". For checks:
"clear concise explanation high level with the option to read more about them".

This file is the rulebook for every Workbench screen. Code follows it in a later phase; nothing
here is built yet. Mock: [docs/mockups/workbench_design_system_v1.html](mockups/workbench_design_system_v1.html).

---

## 1. Four design systems compared

Sources (official docs), read on 2026-12-03 by a fetch agent. The quotes are short; spot-check them before you cite them:
- **GOV.UK:** details, tag, notification-banner and button pages, plus the government design principles.
- **Polaris:** current web components on shopify.dev (badge, banner, empty-state, button); the old polaris-react pages now redirect there.
- **Atlassian:** lozenge, section-message, empty-state and button usage pages.
- **Carbon:** notification, tag, disclosures pattern, empty-states pattern and button usage pages.

| | GOV.UK Design System | Shopify Polaris | Atlassian | IBM Carbon |
|---|---|---|---|---|
| **Simplicity** | Strongest. Principles "Do less" and "Do the hard work to make it simple"; one thing per page in services | One piece of information or action per banner; one clear action per empty state | No stated principle; "avoid jargon, use simple language" | Notifications are "disruptive and should be used sparingly" |
| **Read more on demand** | **Details**: reveal information "only if they need it"; never hide what most users need | Popover, tooltip | Not in the pages read | **Disclosure** (popover); keep it concise; never nest one in another |
| **Status** | **Tag**, colour optional, never colour alone | **Badge** with tones neutral / info / success / caution / warning / critical | **Lozenge** (prominent) vs tag (metadata) | Tag for categories; status lives in notifications |
| **Notifications** | Notification banner: blue or green only, "use sparingly"; errors go next to the field | Banner: info / success / warning / critical, one action each | Section message: info / warning / error, persistent | Inline / toast / callout: info / success / warning / error |
| **Primary button** | "Avoid multiple default buttons on a single page" | Primary "should be used sparingly" | "Only one primary button" per page or area | "Only one primary button" per screen; not every page needs one |
| **Empty state** | Not covered | "Say why it's empty, then what to do"; 1 primary + at most 1 secondary | Explain + one relevant action | Replaces the missing element; one primary action; one option per empty state |
| **Fit with Streamlit** | Very good: Details ≈ `st.expander`, Tag ≈ small `st.html` span, one `type="primary"` button | Good for status tones; no Streamlit badge with tones | Good for lozenge and section message | Good: disclosure ≈ `st.popover`; toast exists in Streamlit, but it disappears |

**What they agree on** (so we adopt it):
- one primary action;
- detail only on demand;
- status as a short word, never colour alone;
- empty states that say why and offer one action;
- notifications used rarely.

---

## 2. Recommended approach: GOV.UK as the base, three borrowed patterns

GOV.UK is the base because simplicity is its first principle, its disclosure rule is exactly
what the user asked for ("read more only if you need it"), and its parts map one-to-one to
Streamlit.

We borrow three things:
- **Polaris:** the empty-state sentence "why it's empty, then what to do".
- **Atlassian:** the prominent status word (lozenge) for "needs you".
- **Carbon:** popovers for small extra detail, and the rule that a disclosure never sits
  inside another one.

### The 10 parts we use (nothing else)

| # | Part | Source | What it is | Streamlit |
|---|---|---|---|---|
| 1 | **Page header** | GOV.UK | Small eyebrow (where you are), H1 (what this is), one plain sentence (state + what's next) | `st.html` eyebrow, `st.title`, `st.caption` |
| 2 | **Status tag** | GOV.UK tag / Atlassian lozenge | One short word, 4 kinds only (see §3) | `st.html("<span class='wb-tag …'>")` |
| 3 | **Action card ("Waits for you")** | Polaris banner | One cause, one sentence of why, its decision buttons in place (e.g. Upload proof · Accept the gap; Publish (local) · Decline) + "Add a note" as a link. Max 3 cards visible, then "Show N more" | `st.container(border=True)` |
| 4 | **Check row** | GOV.UK details | One line, always visible: tag · check name · one-sentence reason · its one button. **"Read more"** opens: what the agents tried, why they couldn't fix it, what the button does | `st.expander("Read more")` under the row (never inside another expander) |
| 5 | **Group summary** | own | "Facts & trust · 1 needs you · 7 passed". Passed checks stay collapsed in one line | `st.expander`, expanded only when something needs you |
| 6 | **Empty state** | Polaris / Carbon | "No page yet. Create page researches, writes and checks it." + one primary button | `st.caption` + `st.button(type="primary")` |
| 7 | **Confirmation** | GOV.UK | One sentence of what will happen + the primary button ("Create page" for a new programme, "Save and run again" for an improvement) + secondary "Change something" | chat message + 2 buttons |
| 8 | **Table** | GOV.UK table | Max 4 columns (Programme · Page · Open items · Last built); first column links; status as a tag; no numbers without a unit | `st.html` table (current `wb-pages`) |
| 9 | **Inline notice** | GOV.UK / Carbon inline | One plain line, only when something blocks or failed. No toasts (they vanish) | `st.html` line with error or success colour |
| 10 | **Run progress** | own | "Running: writing the page (round 2 of 3)" + "Show log" | `run_panel` with the log inside "Show log" |

### What we drop

| Now | Why it goes | Instead |
|---|---|---|
| 5 KPI tiles on the overview | Numbers without a decision; the table already shows them | One sentence in the page header: "5 programmes · 2 pages built · 1 waits for you" |
| Patterns, budget and activity open on the overview | Useful, but not for the daily job; they push the table down | Each collapsed to one line under the table; patterns keep their proof (pages, rounds, cause) one click away (decision 2) |
| ✕ ○ ✓ ! icons as the only status | Colour or symbol alone (GOV.UK rule) | Status tag with a word |
| All 3 explanation lines always open | Too much text at once (the user's feedback) | One-line reason + **Read more** |
| Sources / Facts / Keywords tabs open under every page | Three panels most visits don't need | The same tabs inside one collapsed **"Inputs"** block; "Edit brief" stays in its first tab (decision 5) |
| Model, score, built-at and re-check captions stacked under the title | Four grey lines nobody reads | One header sentence; details under "Read more about this page" |
| Three buttons of equal weight side by side | No clear next step | One primary per screen; "Rebuild this page" and "Re-run checks on this page" stay buttons with their tooltips (item 15), as secondary |

---

## 3. Rules

### R1 · One primary action per screen
- The primary button is the next step for the whole screen:
  - **Create page** when there is no page yet;
  - the top **action card's** or first failed check's button when something waits for the user;
  - **Rebuild this page** when the page is built and nothing waits.
- Every other button is secondary (outlined). The exact labels and tooltips of reset item 15
  stay: Create page / Rebuild this page / Re-run checks on this page.
- Carbon and Atlassian rule: never two primaries.

### R2 · At most 5 things visible per list
- Action cards: 3 visible, then "Show N more".
- Check rows open by default: only the ones that need the user (fail, not run).
- Passed checks: one summary line per group.
- Table rows: all programmes, but at 25+ rows a search field appears.

### R3 · Hierarchy (top to bottom, the same on every screen)
1. Page header (where am I, what's the state).
2. What waits for the user (action cards), only if any.
3. The main object: the programme table, or the page's checks.
4. Page view only: the full-width preview (Our page · Before (iu.de) · Side by side), always
   shown, never collapsed (item 15).
5. Supporting detail, collapsed: sources, facts, keywords, patterns, budget, activity.

On the overview the request chat stays full width (item 16), directly under the action cards.

### R4 · Read more, never "read everything"
- The visible line answers "what's wrong and what do I click".
- **Read more** answers "why, and what did the agents try".
- One level only: nothing inside Read more opens another Read more (Carbon: no nested
  disclosures; Streamlit can't nest expanders either).

### R5 · Status words: 4 kinds, IU colours, always with a word

| Tag | Words | Colour (IU tokens) |
|---|---|---|
| Needs you | "Needs you", "Failed", "Held back", "Log can't be read", "Status unknown" | text `--error` on `--error-light` |
| Done | "Released", "Passed", "Published (local)" | text `--success` on `--success-light` |
| In progress | "Running", "Checking" | text `--text` on `--accent-light` |
| Neutral | "No page yet", "Not run", "Accepted", "Score note" | text `--muted` on `--gray-50`, border `--gray-200` |

"Log can't be read", "Status unknown" and "Score note" added by the user, 2026-12-03 ("Yes, OK").

- IU's tokens have no warning (amber) colour (page.css only hard-codes `#fff3c4` once for
  `.case-banner`), so we don't add a fifth colour.
- "Not run" is neutral, never green (a missing input is never a pass).

### R6 · Wording
- Buttons are verbs that say what happens: "Create page", "Rebuild this page", "Re-run checks
  on this page", "Accept as gap". No "OK", no "Submit".
- One sentence per reason, max ~20 words, no internal names (`keyword_minimum` → "Keyword
  minimum").
- Write "the user" in docs; on screen, address the reader as "you".
- Numbers always carry their unit and target: "62 % (target 75 %)", "score 72 (target 80)"
  (target_score from config/settings.yaml).

### R7 · Type scale (IU scale 12/14/16/18/20/24/30/36 px; we use 4 sizes)

Decided (decision 6): the Workbench title follows IU style, like the public page in page.css:
30 px, uppercase, letter-spacing −0.6 px. The current 36 px mixed-case title in app/theme.py
changes in Phase B.

| Use | Size / weight |
|---|---|
| Page title (H1) | 30 px / 700, uppercase, letter-spacing −0.6 px |
| Section title (H2) | 24 px / 700 |
| Body, buttons, table text | 16 px / 400 (buttons 14 px / 700 uppercase, IU style) |
| Meta: eyebrow, captions, table headers, tags | 14 px (eyebrow and headers 12 px uppercase) |

18, 20 and 36 px are not used in the Workbench (fewer sizes = clearer hierarchy).

### R8 · Spacing (IU `--space` = 0.25 rem = 4 px)
- 8 px inside a row (tag ↔ text).
- 16 px between rows and inside cards (padding).
- 24 px between blocks.
- 40 px before a new section (H2).
- Cards: `--radius-lg` (8 px), 1 px `--gray-200` border, no shadows.
- Max content width `--page-max` (80 rem); text lines max `--measure` (48 rem).

### R9 · Colour carries meaning only
- Accent (`--accent`, cyan) fills the one primary button, IU style (the user, 2026-12-03:
  "Keep cyan").
- The current place (active nav link, selected programme) is marked without colour: bold text
  and a 4 px bar in `--text` on its left; focus is a 2 px `--text` outline.
- Never decoration.
- Red and green appear only inside status tags and inline notices.

### R10 · Every check: a reason and an action
This repeats the reset rule: no failed check without a button. The button sits on the visible
line, not inside Read more.

---

## 4. Before / after

Open [docs/mockups/workbench_design_system_v1.html](mockups/workbench_design_system_v1.html).
It shows the Overview and the Page view, each as today (left) and with these rules (right).
It is static HTML with IU tokens, made-up sample data, and no real programme facts.

## Decisions (the user, 2026-12-03, relayed by Control)

All six layout questions are answered. Phase B builds them, and only after the user approves
all Phase A docs.

| # | Question | Decision |
|---|---|---|
| 1 | Check rows | **One line + "Read more"**: reason and button visible; what the agents tried, why it still fails and what the button does go under Read more. This replaces "3 lines always visible" in reset checklist item 15. |
| 2 | Patterns, budget, activity on the overview | **Collapse**: one line each under the table, patterns keep their proof one click away. |
| 3 | KPI tiles | **Replace** with one sentence in the page header ("5 programmes · 2 pages built · 1 waits for you"). |
| 4 | Status icons | **Word tags** instead of ✕ ○ ✓ (Needs you · Released · Running · Not run), per R5. |
| 5 | Sources / Facts / Keywords tabs | **One collapsed "Inputs" block** on the page view, also when there is no iu.de page (the user, 2026-12-03: "Yes, keep closed"; the brief comes through the chat). "Edit brief" is inside it; "Check sources daily" was removed (nothing schedules it). |
| 6 | Title size | **IU style: 30 px uppercase** (R7). |
