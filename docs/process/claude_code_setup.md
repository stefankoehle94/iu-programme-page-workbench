# Claude Code Setup and Prompt Playbook

Three parts: **(1) what to install, (2) what's always on, (3) the prompts you'll use.**

---

## 1. Skills to install

Run these inside Claude Code.

| Skill / plugin | Why for this project | Install |
|---|---|---|
| **Superpowers** (obra) | Forces the good habits your transcripts should show: brainstorm → plan → test-driven build → systematic debugging → verify before saying "done" | `/plugin install superpowers@claude-plugins-official` |
| **Anthropic example skills** | `skill-creator` (write your own skills, e.g. the style guide), `webapp-testing` (Playwright: test the workbench and rendered pages), `frontend-design`, `mcp-builder` | `/plugin marketplace add anthropics/skills` then `/plugin install example-skills@anthropic-agent-skills` |
| **Anthropic document skills** (optional) | Build the presentation deck or a PDF of the report | `/plugin install document-skills@anthropic-agent-skills` |
| **i-have-adhd** (ayghri) | Answer-first, numbered steps, no fluff. 10 rules in one file. **Can be made always on** (below) | `claude plugin marketplace add ayghri/i-have-adhd` then `claude plugin install i-have-adhd@i-have-adhd`, then type `/i-have-adhd` |

**Make i-have-adhd always on:** run `touch ~/.claude/.i-have-adhd-always` in your terminal. A session-start hook then loads its rules in every session. Turn it off with `rm ~/.claude/.i-have-adhd-always`. In a session, "stop adhd mode" switches it off.

> **Pick one style system, not two.** i-have-adhd (always on) and the custom output style in §2b do the same job. Use i-have-adhd for style, and keep §2b only if you want to tune things it doesn't cover. Claude Code also has a built-in **Concise** output style under `/config`.

Check what's installed with `/plugin` → installed list. Restart Claude Code after installing.

> **Important:** a skill is **not** always on. Claude loads it when it thinks it's relevant. To force one, name it in your prompt: *"Use the brainstorming skill."*

---

## 2. Always-on rules: three layers

| Layer | Loaded | Use it for |
|---|---|---|
| **`CLAUDE.md`** (project root) | Automatically, every session | Project rules: read the handover, principles, how to work |
| **Output style** | System prompt, every response | *How* Claude talks to you: short, decision first |
| **`UserPromptSubmit` hook** | Runs on **every** message you send; its output is added as context | A short reminder injected every turn (strongest "always on") |

### 2a. `CLAUDE.md` (put in the repo root)
```markdown
# Project rules

Read HANDOVER_ClaudeCode.md before any work. It is the source of truth.

## How we work
- Work one phase at a time. Never start the next phase without my OK.
- Before writing code: propose a short plan (max 7 bullets) and WAIT for my approval.
- Use the Superpowers skills: brainstorming for open questions, writing-plans before building, test-driven-development for checks, verification-before-completion before saying "done".
- Never invent a fact for the pages. Missing fact = gap, not a guess.
- Checks before features. A check isn't done until a planted error proves it fails.
- If a decision is product-related, ask me. Don't decide silently.
- After each phase: run tests, show me the result, and append a session log to transcripts/.

## How to talk to me
- Short. Decision or result first, then max 5 bullets.
- Plain words. Explain technical choices in one sentence each.
- End with ONE question or ONE next step, not a menu.
- Say clearly when you're unsure or something failed.
```

### 2b. Output style (applies to every response, every project)
Create `~/.claude/output-styles/concise-pm.md`:
```markdown
---
name: Concise PM
description: Short, decision-first answers for a product manager
keep-coding-instructions: true
---
- Lead with the answer or result in one sentence.
- Then at most 5 short bullets. No long lists unless asked.
- No preamble, no recap of what I said.
- Technical terms: explain in a few plain words the first time.
- Finish with one clear next step or one question.
- If something failed or is uncertain, say so in the first line.
```
Activate: `/config` → **Output style** → *Concise PM*. It takes effect after `/clear` or a new session.

### 2c. Hook: a reminder on every message (optional, strongest)
`~/.claude/reminder.txt`:
```
Reminder: short answers, decision first. Plan → wait for approval → build → test → verify. Never invent facts.
```
In `~/.claude/settings.json` (merge with what's there):
```json
{
  "hooks": {
    "UserPromptSubmit": [
      { "hooks": [ { "type": "command", "command": "cat ~/.claude/reminder.txt" } ] }
    ]
  }
}
```
Test it: send "what reminder did you just receive?". If it can't quote it, the hook isn't reaching the model. There's a reported issue with this in the VS Code extension; the terminal works.

---

## 2d. Note: making sure skills run in every new session
- **Installed = available in every session.** No reinstalling.
- **Available ≠ used.** Claude picks skills when it thinks they're relevant.
- **Make it reliable:**
  1. i-have-adhd: `touch ~/.claude/.i-have-adhd-always` once.
  2. Everything else: rules in `CLAUDE.md` (loads every session), via the prompt below.
  3. Need a specific skill now? Name it: *"Use the writing-plans skill."*
- **Check at session start:** type `/plugin`, or ask *"Which skills and plugins are active right now, and which will you use for this task?"*

### Prompt: let Claude Code write your CLAUDE.md files
Paste this into Claude Code once (from your project folder):
```
Set up my CLAUDE.md files. Show me both drafts before saving anything, and wait for my OK.

1. GLOBAL file ~/.claude/CLAUDE.md (applies to all my projects). Add a short section "How I work with you":
   - Always use the Superpowers workflow: brainstorm open questions, write a plan before building, test-driven development for anything testable, verify before saying "done".
   - Before writing code: give me a plan (max 7 bullets) and wait for my approval.
   - Never start the next step or phase without my OK.
   - If a decision is product-related, ask me instead of deciding.
   - At the start of each session, tell me in one line which skills you'll use.
   - Answer style: result first, max 5 short bullets, plain words, end with one next step or one question. (The i-have-adhd skill is always on; follow it.)
   - Say clearly when something failed or you're unsure.

2. PROJECT file ./CLAUDE.md (this repo only):
   - Read HANDOVER_ClaudeCode.md before any work; it is the source of truth.
   - Work one phase at a time; each phase ends at its "Done when".
   - Never invent a fact for the pages; missing fact = gap.
   - Checks before features; a check is done only when a planted error proves it fails.
   - After each phase: run tests, show results, append a session log to transcripts/ (goal, what was built, what I corrected, open issues, time spent).
   - Don't repeat global rules here; keep it short.

Rules: keep each file under 40 lines. If a CLAUDE.md already exists, merge; don't delete my existing lines. Tell me what you changed.
```

---

## 3. Prompt playbook

**The rhythm the panel should see in your transcripts:**
**Plan → approve → build → check → challenge → log.**

### Every prompt has 4 parts
1. **Goal + why:** what and what it's for
2. **Read first:** which files
3. **Constraints:** what not to do
4. **Done when:** how we both know it's finished

### Session start (copy each time)
```
We're working on Phase <N> from HANDOVER_ClaudeCode.md.
Read CLAUDE.md and the Phase <N> section first.
Goal: <one sentence>. Why: <one sentence>.
Before any code: give me a plan (max 7 bullets), the risks you see, and what you need from me. Then wait.
Done when: <copy "Done when" from the handover>.
```

### Phase 0 (first session, ready to paste)
```
We're starting the IU programme page workbench.
Read HANDOVER_ClaudeCode.md completely, then CLAUDE.md.
Goal: Phase 0 only: repo skeleton, config files, docs/principles.md, .env.example, transcripts/README.md.
Why: everything later builds on this structure, and someone else must be able to run it.
Constraints: no pipeline logic yet. Python. Keep it simple. Don't invent content for the style guide or glossary; create them with TODO headings.
Before writing anything: summarise the handover in 5 bullets so I know you understood it, list anything unclear or contradictory, and propose the plan. Then wait for my OK.
Done when: pytest runs, README explains setup, and you've logged this session in transcripts/.
```

### Challenge prompts (use them; they're your evidence of steering)
- "Why did you choose that over the simpler option?"
- "How do you know this works? Show me the test."
- "Plant an error that this check should catch, and show me it fails."
- "What did you assume that I didn't tell you?"
- "What's the weakest part of what you just built?"
- "That's not what I asked. The handover says <X>. Fix it and explain what went wrong."
- "Explain this file to me in 3 plain sentences."

### Session end (copy each time)
```
Before we stop:
1. Run all tests and show me the result.
2. Append to transcripts/<date>_phase<N>.md: goal, what was built, what I corrected, what's still open, time spent.
3. Tell me in 3 bullets what's done, what's not, and the first step for next session.
```

### Don'ts
- "Just do it" / "figure it out": no plan, nothing to show
- Approving a plan without reading it: the panel will see it
- Letting it start the next phase on its own
- Hand-editing generated pages: fix the fact, rule or check instead
