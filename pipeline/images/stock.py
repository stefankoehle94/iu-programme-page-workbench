"""Fallback pictures for slots IU's own pictures left empty (the user via Control, 2026-12-03:
"Yes, this order": IU's own → Pexels → Cloudflare FLUX.1 [schnell]).

Rules: config/images.yaml `fallbacks` (queries, prompts, alt texts, daily cap, licence text).
Terms and limits: docs/image_sources.md. Every provider needs a key the user creates; without it
the provider is logged "not_run: no key" and makes no call. Errors are logged, never raised: a
missing picture shows IU's no-photo frame, it never blocks a page.

Decisions (logged here, engineering): Pexels pictures go through the same alt-text rules as IU
pictures (licensed professions, claim words) plus `pool.exclude` (no study model or place a
programme may not have); their alt text is Pexels' own, never written by hand. FLUX pictures
get the fixed German alt text from config (it describes the prompt, not a claim) and are
always ai_generated, so the page shows the "KI-generiert" label.
"""
from __future__ import annotations

import base64
import json
import os
import re
from datetime import date
from pathlib import Path

from pipeline.images import reuse

LEDGER = "_generated_ledger.json"


class HttpClient:
    """Thin httpx wrapper: JSON in, JSON out. Tests pass a fake with the same two methods."""

    def __init__(self, timeout: float = 60):
        import httpx
        self._c = httpx.Client(headers={"User-Agent": reuse.USER_AGENT}, timeout=timeout)

    def get(self, url, headers=None, params=None):
        r = self._c.get(url, headers=headers, params=params)
        r.raise_for_status()
        return r.json()

    def post(self, url, headers=None, json=None):
        r = self._c.post(url, headers=headers, json=json)
        r.raise_for_status()
        return r.json()


def _missing_keys(provider: dict, env) -> list[str]:
    return [k for k in provider.get("key_env") or [] if not (env.get(k) or "").strip()]


def _alt_problem(alt: str, rules: dict, facts: list[dict], statuses: set[str],
                 provider: dict | None = None) -> tuple[str, str] | None:
    from pipeline.images.select import _profession_problem
    if not alt:
        return "no_alt_text", "the provider gives no alt text; we write none by hand"
    provider = provider or {}
    de, en = provider.get("alt_german_regex"), provider.get("alt_english_regex")
    if (de and not re.search(de, alt)) or (en and re.search(en, alt)):
        return "alt_not_german", ("the alt text is not German; our alt rules are German and the "
                                  "page is lang=de (we write no alt text by hand)")
    for r in (rules.get("pool") or {}).get("exclude") or []:
        if re.search(r["alt_regex"], alt):
            return r["rule"], r["reason"]
    return _profession_problem(alt, facts, rules, statuses)


def _pexels(provider, slots, topic, rules, facts, statuses, env, http, log, chosen) -> None:
    """Fills `chosen` slot by slot, so an error keeps what was already picked."""
    used = set()
    for slot in slots:
        query = (provider.get("queries") or {}).get(slot)
        if not query:
            continue
        query = query.format(topic=topic)
        params = {"query": query, "per_page": provider.get("per_page", 15),
                  "locale": provider.get("locale"), "orientation": provider.get("orientation")}
        data = http.get(provider["url"], headers={"Authorization": env[provider["key_env"][0]]},
                        params={k: v for k, v in params.items() if v is not None})
        for ph in data.get("photos") or []:
            pid = str(ph.get("id"))
            alt = " ".join(str(ph.get("alt") or "").split())
            entry = {"provider": "pexels", "image_id": f"pexels:{pid}", "slot_wanted": slot,
                     "query": query, "alt": alt, "page_url": ph.get("url")}
            if pid in used:
                continue
            why = _alt_problem(alt, rules, facts, statuses, provider)
            if why:
                log["candidates"].append({**entry, "kept": False, "rule": why[0], "reason": why[1]})
                continue
            used.add(pid)
            chosen[slot] = {"slot": slot, "origin": "pexels",
                            "source_url": (ph.get("src") or {}).get(provider.get("size", "large2x")),
                            "source_id": f"pexels:{pid}", "page_url": ph.get("url"),
                            "photographer": ph.get("photographer"),
                            "photographer_url": ph.get("photographer_url"),
                            "alt": alt, "alt_source": "pexels", "ai_generated": False,
                            "ai_basis": "Pexels photo (stock photography)",
                            "rights": provider["rights"]}
            log["candidates"].append({**entry, "kept": True, "rule": None, "reason": None, "slot": slot})
            break


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _flux(provider, slots, programme, root, env, http, today, log, chosen) -> str | None:
    """Fills `chosen`; returns a not-run reason (the daily cap) or None. Every call is counted
    BEFORE it is sent: a failed call may still cost Neurons (code review 2026-12-03)."""
    path = reuse.images_dir(root) / LEDGER
    cap = int(provider.get("max_per_day") or 0)
    folder = reuse.images_dir(root) / programme
    url = provider["url"].format(account=env[provider["key_env"][0]])
    headers = {"Authorization": f"Bearer {env[provider['key_env'][1]]}"}
    for slot in slots:
        prompt, alt = (provider.get("prompts") or {}).get(slot), (provider.get("alts") or {}).get(slot)
        if not prompt or not alt:
            continue
        ledger = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if ledger.get(today, 0) >= cap:
            return f"daily cap of {cap} generated pictures reached (config images.yaml fallbacks)"
        ledger[today] = ledger.get(today, 0) + 1
        _write_atomic(path, json.dumps(ledger, indent=2) + "\n")
        data = http.post(url, headers=headers, json={"prompt": prompt, "steps": provider.get("steps", 4)})
        raw = base64.b64decode(((data or {}).get("result") or {}).get("image") or "")
        if not raw:
            raise RuntimeError("the model returned no image")
        digest = reuse.sha256(raw)
        ext = ".png" if raw[:4] == b"\x89PNG" else ".jpg"
        folder.mkdir(parents=True, exist_ok=True)
        file = f"gen-{digest[:12]}{ext}"
        (folder / file).write_bytes(raw)
        chosen[slot] = {"slot": slot, "origin": "generated", "file": file, "sha256": digest,
                        "fetched_at": today, "source": f"Cloudflare Workers AI, {url.rsplit('/run/', 1)[-1]}",
                        "prompt": prompt, "alt": alt, "alt_source": "config", "ai_generated": True,
                        "ai_basis": "generated by our pipeline", "rights": provider["rights"]}
        log["candidates"].append({"provider": "flux", "image_id": file, "slot": slot, "kept": True,
                                  "rule": None, "reason": None, "prompt": prompt})
    return None


def _wanted(provider: dict, slot: str) -> bool:
    if provider["name"] == "pexels":
        return bool((provider.get("queries") or {}).get(slot))
    return bool((provider.get("prompts") or {}).get(slot) and (provider.get("alts") or {}).get(slot))


def _safe_error(e: Exception, env) -> str:
    """No key or account id in the log (selection_log.json may be committed)."""
    text = f"{type(e).__name__}: {e}"
    for k in ("PEXELS_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"):
        if (env.get(k) or "").strip():
            text = text.replace(env[k], "***")
    return re.sub(r"/accounts/[^/\s]+/", "/accounts/***/", text)


def fill(manifest: dict, log: dict, programme: str, topic: str, root: Path, rules: dict,
         facts: list[dict], env=None, http=None, today: str | None = None,
         statuses: set[str] | None = None) -> None:
    """Fill log["empty_slots"] in place, provider by provider (config order). Each provider's
    outcome goes to log["fallbacks"]: status pass (all filled), partial (some, the rest named),
    fail (none passed the rules, or an error), not_run (no key, no slot it serves, the cap)."""
    env = os.environ if env is None else env
    today = today or date.today().isoformat()
    if statuses is None:
        from pipeline.images.select import allowed_statuses
        statuses = allowed_statuses(root)
    log.setdefault("candidates", [])
    log["fallbacks"] = []
    for provider in rules.get("fallbacks") or []:
        name, empty = provider["name"], list(log.get("empty_slots") or [])
        served = [s for s in empty if _wanted(provider, s)]
        step = {"provider": name, "slots_wanted": empty}
        missing = _missing_keys(provider, env)
        if not empty:
            step.update(status="not_run", reason="no empty slot")
        elif not served:
            step.update(status="not_run", reason=f"no query or prompt in config for {empty}")
        elif missing:
            step.update(status="not_run", reason=f"no key: set {', '.join(missing)} "
                                                 f"(docs/image_sources.md)")
        elif name not in ("pexels", "flux"):
            step.update(status="not_run", reason=f"unknown provider {name!r}")
        else:
            got, error, why = {}, None, None
            try:
                client = http or HttpClient()
                if name == "pexels":
                    _pexels(provider, served, topic, rules, facts, statuses, env, client, log, got)
                else:
                    why = _flux(provider, served, programme, root, env, client, today, log, got)
            except Exception as e:                           # a picture never blocks a page
                error = _safe_error(e, env)
            manifest["images"] += [got[s] for s in empty if s in got]
            log["empty_slots"] = left = [s for s in empty if s not in got]
            step["filled"] = [s for s in empty if s in got]
            if got and not left:
                step.update(status="pass", reason="")
            elif got:
                step.update(status="partial", reason="; ".join(
                    x for x in (error, why, f"still empty: {left}") if x))
            elif error:
                step.update(status="fail", reason=error)
            elif why:
                step.update(status="not_run", reason=why)
            else:
                step.update(status="fail", reason="no picture passed the rules")
        log["fallbacks"].append(step)
    order = list(rules.get("slots") or [])
    manifest["images"].sort(key=lambda e: order.index(e["slot"]) if e["slot"] in order else 99)
