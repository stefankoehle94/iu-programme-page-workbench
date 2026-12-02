# Local test pages and own tracking (Phase 7, Handover §6.1)

Server, tracker and events stay on this computer: no external host, no tracking service. Exception: the control page loads its images and styles from www.iu.de (see below).

## Run it
- `python -m pipeline.serve` serves on `http://127.0.0.1:8765/` (port in `config/tracking.yaml`).
  - `/p/<slug>/` our page (variant `default`), `/p/<slug>/control` today's iu.de hub page (variant `control`), `/danke` thank-you page.
  - `?intent=<value>` on a page URL sets the entry intent (allowed values in `config/tracking.yaml`; anything else is stored as `other`).
- `python -m pipeline.tracking.simulate --slug <slug> [--seed 42] [--visits 500]` sends simulated visitors through the same event check and prints a summary marked "SIMULATED".

## What every served page gets
- `<meta name="robots" content="noindex">` and the header `X-Robots-Tag: noindex`.
- The banner "Fallstudie – nicht die offizielle IU-Seite".
- The tracker script (`/tracker.js`).
- Every CTA leads to `/danke`. No form anywhere; nothing is collected (principle 5).

## Control page
A cleaned copy of today's hub snapshot: scripts, script preloads, forms, inputs, iframes, `noscript`, `ping` and `formaction` removed; tags, style blocks and inline styles that load from another host are removed (no third-party pixels or fonts). On top, every response carries a `Content-Security-Policy` header, so the browser itself blocks anything from hosts that are not ours or the control page's own (`www.iu.de`), and no form can be sent.

**Photos:** today's hub loads its photos from `res.cloudinary.com` (IU's image service). That host is allowed in `control_extra_hosts` (`config/tracking.yaml`, approved 2026-12-02), so the control page shows the photos; the service sees the visitor's image requests, and we store nothing about them. Remove the host to block it again. iu.de's web fonts are blocked by iu.de's own settings, so the control page uses a fallback font. Links whose text is in `control_cta_labels` become CTAs and keep their original label in the event. Images and styles still load from iu.de, so iu.de sees the browser's requests; we store nothing about them.

**Gap:** today's page has no section markers, so `section_reached` is not measured on the control. Compare scroll depth instead.

## Events (`data/tracking/events.jsonl`, one JSON object per line)
| event | extra field |
|---|---|
| `page_view` | – |
| `scroll_depth` | `depth`: 25, 50, 75 or 100 |
| `section_reached` | `section`: the page's `data-section` key (the deciding questions are in `config/build.yaml`) |
| `cta_click` | `cta_label` |

Every event also has `page` (slug), `variant`, `intent`, `view_id`, `ts` and `simulated`. Simulated events also have `run_id` (`sim-<slug>-seed<seed>`).

## Privacy rules (all tested)
- The browser may only send the fields above. Any other field rejects the whole event.
- Any text value with `@` or 6+ digits in a row rejects the event (e-mail / phone guard).
- `cta_label` is stored only if it is on a label list in `config/tracking.yaml`; any other label is stored as `other`. `intent` works the same way. So no free text reaches the log.
- `ts`, `simulated` and `run_id` are set by the server or simulator, never by the browser.
- `variant` must be on the `variants` list; `section` must be a page section key from `config/build.yaml`.
- The server log shows method, path (no query string) and status only.
- The events file is locked while the server or the simulator writes, so neither loses the other's lines.
- No cookies, no browser storage, no user agent, no referrer, no IP address (not stored, not in the server log). `view_id` is random letters per page view, kept only in memory.

## Simulated visitors
- Behaviour is made up and lives in `config/simulation.yaml`, listed in `docs/assumptions.md`.
- Same seed → byte-identical events (simulated clock, seeded random generator). Re-running a seed replaces that run's lines and keeps everything else.
- The summary shows real and simulated events in separate rows; it never adds them up.
- The simulator calls the same event check and the same append code as `/track`, but not over HTTP: a server clock would break the same-seed guarantee.
- Simulated results show that the loop works. They prove nothing about real visitors.

## Decisions
Phase 7 decides nothing. Phase 8 (A/B winner) writes its decision with `pipeline/decisions.py` (`step="tracking"`), see `docs/decision_log.md`.

## Known limits
- The server is for local demos: one thread per request, 5-second socket timeout, 4 KB event limit.
- A few limits still live in code (body size, id patterns, the personal-data pattern, 99,999 visits per run). Scroll depths come from the config.
- `read_events(path, simulated=False)` gives real events only; Phase 8 must use it (or the summary rows) so simulated data never counts as real.
