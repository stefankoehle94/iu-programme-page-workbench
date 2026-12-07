# Personalisation: how the page changes for different visitors

Short version for the hand-in. Full design and every decision:
`docs/superpowers/specs/2026-12-06-personalisation-design.md`. Rules: `config/personalisation.yaml`.
Code: `pipeline/personalise/` (build, place, resolve, checks) and `pipeline/serve/` (local server).

## The idea

One page per programme with a few **swappable parts**. The facts, prices and sections are the
same for everyone. A version only **reframes and reorders**: it never hides or changes what is true.

Two things decide the version:

- **Interest:** what the visitor came for. It comes only from the link they clicked
  (`?intent=`, or the ad keyword through the programme's keyword map), never from a guess about
  the person. Interests: default, without Abitur, alongside a job, career changer, cost
  (and first degree, for Master pages only).
- **Stage:** how far along they are. It starts from the entry (broad search → exploring, AI
  assistant or cost search → comparing, email or brand search → deciding) and only moves up
  in the visit (cost table opened → comparing; finder finished → deciding).

## What changes

| Part | Changes by | Example (Soziale Arbeit) |
|---|---|---|
| Opening hook | interest | default: „Soziale Arbeit heißt: Menschen in schwierigen Lebenslagen unterstützen." · cost: „Soziale Arbeit studieren: Welche Kosten entstehen, und wie lässt sich das finanzieren?" · without Abitur: „Du willst ohne Abitur Soziale Arbeit studieren und Menschen unterstützen?" |
| Section moved up | interest | cost → costs and time section first; without Abitur → admission first |
| Study model order | interest | without Abitur → Duales Studium first; alongside a job / cost → Fernstudium first |
| Interactive tool | interest | finder (with preset answers) or, for cost, a calculator |
| Second button | stage | exploring: brochure · comparing: Studienberatung · deciding: none |
| Primary button | never | always „Studienplatz sichern" |

## Why this way

- **Aim: more sign-ups without pressure.** The visitor sees their own question answered first,
  and the next step fits their stage, not a hard sell. Whether it works is for the A/B tests to
  show; nothing has been measured yet.
- **Every version is checked:** each interest × stage view is rendered and run through the same
  checks as the default page (facts cited, no claims in framing, one primary button, no layout
  shift). A hook that fails is dropped and that visitor sees the default page. Example: the
  Psychologie „without Abitur" hook implied admission without Abitur in general, which the
  facts only support for the Fernstudium, so it was dropped.
- **Learnable:** every version is an A/B challenger against the default page. The default stays
  live until a person approves the version (in the Workbench: *Mark live (local test only)*).
- **Privacy:** referrer host only, nothing stored before consent („Ja"/„Nein" equal), no IP,
  canonical link to the plain page so search engines see one page (no cloaking).
- **Considered and rejected:** a separate page per interest × stage (18+ pages to keep fresh,
  duplicate content), and live per-visitor text from a model (nothing could be checked before a
  visitor sees it).

## Built vs planned

- **Built:** versions created with every page, checks per view, the local server choosing the view
  per request, consent bar, journey map in the Workbench with a preview of every version.
- **Planned, not built:** visitor tracking, the server-side profile, the Studienplatz form, and
  running the A/B tests with winner approval (plan: `docs/superpowers/plans/2026-12-06-personalisation.md`, Parts C3–D).
