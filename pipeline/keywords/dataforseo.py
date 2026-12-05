"""DataForSEO search volume with a hard budget (chosen by the user 2026-12-02; account holds $1).

Rules: credentials only from the environment or .env (never logged); estimate before every call;
no call over the per-run or total cap; one request per batch; every answer cached on disk with its
date; a dry run only shows the estimate. Settings: config/keyword_volume.yaml.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path

from dotenv import dotenv_values

from pipeline.keywords.volume import _valid_volume

KEYS = ("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD")
OK = 20000
PRICE_TOLERANCE = 1.5   # a real cost above 1.5x the estimate blocks further calls


def load_credentials(env_files: list[Path], environ: dict | None = None):
    """(login, password) from the environment, else the first env file holding both; else None."""
    env = os.environ if environ is None else environ
    if all(env.get(k) for k in KEYS):
        return env[KEYS[0]], env[KEYS[1]]
    for f in env_files:
        if Path(f).is_file():
            vals = dotenv_values(f, interpolate=False)   # a "$" in a password stays as is
            if all(vals.get(k) for k in KEYS):
                return vals[KEYS[0]], vals[KEYS[1]]
    return None


def main_checkout(root: Path) -> Path:
    """The repository's main folder (shared by all worktrees); `root` if git can't tell."""
    try:
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute",
                                 "--git-common-dir"], cwd=root, capture_output=True, text=True,
                                timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        common = ""
    return Path(common).parent if common.endswith(".git") else Path(root)


def default_env_files(root: Path) -> list[Path]:
    """This checkout's .env, then the main checkout's .env (a worktree has none of its own)."""
    files = [Path(root) / ".env", main_checkout(root) / ".env"]
    return list(dict.fromkeys(files))


def norm(keyword: str) -> str:
    """One spelling per keyword for the API, the cache and matching: trimmed, single spaces, lowercase."""
    return " ".join(keyword.split()).lower()


def estimate_cost(n_keywords: int, price: dict) -> float:
    if n_keywords <= 0:
        return 0.0
    return round(price["per_task"] + n_keywords * price["per_keyword"], 6)


class Budget:
    """Spend ledger (JSON lines) with a total and a per-run cap, in USD."""

    def __init__(self, ledger_path: Path, total_cap_usd: float, per_run_cap_usd: float):
        self.ledger = Path(ledger_path)
        self.total_cap, self.per_run_cap = total_cap_usd, per_run_cap_usd

    def _lines(self) -> list[dict]:
        if not self.ledger.exists():
            return []
        return [json.loads(l) for l in self.ledger.read_text(encoding="utf-8").splitlines()
                if l.strip()]

    def spent(self) -> float:
        return round(sum(l["cost_usd"] for l in self._lines()), 6)

    def block_reason(self, estimate: float) -> str | None:
        for l in self._lines():
            if l.get("actual_usd") is not None and l.get("estimated_usd"):
                if l["actual_usd"] > PRICE_TOLERANCE * l["estimated_usd"]:
                    return (f"price check: a call cost ${l['actual_usd']:.4f}, estimate was "
                            f"${l['estimated_usd']:.4f}; update price_usd in "
                            "config/keyword_volume.yaml before the next call")
        if estimate > self.per_run_cap:
            return f"per-run cap: estimate ${estimate:.4f} > ${self.per_run_cap:.2f}"
        spent = self.spent()
        if spent + estimate > self.total_cap:
            return (f"total cap: spent ${spent:.4f} + estimate ${estimate:.4f} "
                    f"> ${self.total_cap:.2f}")
        return None

    def record(self, cost_usd: float, estimate_usd: float, n_keywords: int, note: str = "",
               **extra) -> None:
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        rec = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "cost_usd": cost_usd, "estimate_usd": estimate_usd, "n_keywords": n_keywords,
               "note": note, **extra}
        with self.ledger.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


class VolumeCache:
    """One JSON file per keyword (and location/language), with the date it was fetched."""

    def __init__(self, cache_dir: Path, max_age_days: int, location_code: int, language_code: str):
        self.dir, self.max_age = Path(cache_dir), max_age_days
        self.loc, self.lang = location_code, language_code

    def _file(self, keyword: str) -> Path:
        key = f"{self.loc}|{self.lang}|{norm(keyword)}"
        return self.dir / f"{hashlib.sha1(key.encode(), usedforsecurity=False).hexdigest()[:16]}.json"

    def get(self, keyword: str, today: str, any_age: bool = False) -> dict | None:
        """Saved answer, or None. any_age: also older than max_age (free runs keep paid data)."""
        f = self._file(keyword)
        if not f.exists():
            return None
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
            age = (date.fromisoformat(today) - date.fromisoformat(rec["fetched_at"])).days
        except (ValueError, KeyError, TypeError):    # broken file: a miss, never a crash
            return None
        if age > self.max_age and not any_age:
            return None
        return {"volume": rec["volume"], "monthly": rec["monthly"], "fetched_at": rec["fetched_at"]}

    def put(self, keyword: str, volume, monthly, fetched_at: str) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        rec = {"keyword": norm(keyword), "location_code": self.loc,
               "language_code": self.lang, "volume": volume, "monthly": monthly,
               "fetched_at": fetched_at}
        self._file(keyword).write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n",
                                       encoding="utf-8")


def _httpx_transport(url: str, payload, auth) -> dict:
    import httpx
    r = httpx.post(url, json=payload, auth=auth, timeout=60)
    return r.json()


class DataForSEOProvider:
    """Volume provider: cache first, then at most one API call per lookup, inside the budget."""
    name = "dataforseo"

    def __init__(self, cfg: dict, credentials, budget: Budget, cache: VolumeCache,
                 transport=None, today: str | None = None, dry_run: bool = False,
                 approved_usd: float | None = None, cache_only: bool = False):
        self.cfg, self._creds = cfg, credentials
        self.budget, self.cache = budget, cache
        self._transport = transport or _httpx_transport
        self.today = today or date.today().isoformat()
        self.dry_run = dry_run
        self.approved_usd = approved_usd      # the user's OK'd amount for this call, if given
        self.cache_only = cache_only          # free mode: saved volumes only, never a call
        self.allowed_keywords: set[str] | None = None   # if set: only these may be paid for
        self.answered: set[str] = set()
        self.events: list[dict] = []

    def __repr__(self) -> str:                      # never show credentials
        return f"DataForSEOProvider(credentials={'set' if self._creds else 'missing'})"

    def _too_long(self, kw: str) -> bool:
        return (len(kw) > self.cfg["max_keyword_chars"]
                or len(kw.split()) > self.cfg["max_keyword_words"])

    def plan(self, keywords: list[str]) -> dict:
        too_long = [k for k in keywords if self._too_long(k)]
        cached = [k for k in keywords if k not in too_long
                  and self.cache.get(k, self.today, any_age=self.cache_only)]
        to_fetch, seen = [], set()
        for k in keywords:                    # one entry per normalised keyword
            if (self.allowed_keywords is not None and norm(k) not in self.allowed_keywords):
                continue                      # not approved by the user: never paid for
            if k not in too_long and k not in cached and norm(k) not in seen:
                seen.add(norm(k))
                to_fetch.append(k)
        estimate = estimate_cost(len(to_fetch), self.cfg["price_usd"])
        spent = 0.0 if self.cache_only else self.budget.spent()   # free mode never reads it
        reason = None
        if to_fetch:
            if self.cache_only:
                reason = "cache only"
            elif self._creds is None:
                reason = "no credentials"
            else:
                reason = self.budget.block_reason(estimate)
                if (reason is None and self.approved_usd is not None
                        and estimate > self.approved_usd):
                    reason = (f"approved amount: estimate ${estimate:.4f} > approved "
                              f"${self.approved_usd:.4f}")
                reason = reason or ("dry run" if self.dry_run else None)
        return {"endpoint": self.cfg["endpoint"], "requested": len(keywords),
                "cached": len(cached), "to_fetch": to_fetch, "too_long": too_long,
                "estimate_usd": estimate, "spent_usd": spent,
                "total_cap_usd": self.budget.total_cap, "per_run_cap_usd": self.budget.per_run_cap,
                "remaining_usd": round(self.budget.total_cap - spent, 6),
                "would_send": bool(to_fetch) and reason is None, "block_reason": reason}

    def _event(self, kind: str, reason: str, **evidence) -> None:
        self.events.append({"kind": kind, "reason": reason, "evidence": evidence})

    def lookup(self, keywords: list[str]) -> dict[str, int | None]:
        self.answered, self.events = set(), []
        plan = self.plan(keywords)
        out: dict[str, int | None] = {k: None for k in keywords}
        for k in keywords:
            hit = (None if k in plan["too_long"]
                   else self.cache.get(k, self.today, any_age=self.cache_only))
            if hit is not None:
                out[k] = hit["volume"]
                self.answered.add(k)
        if plan["too_long"]:
            self._event("too_long", "Keyword too long for the volume API; not sent.",
                        keywords=plan["too_long"])
        fetch = plan["to_fetch"]
        if not fetch:
            return out
        reason = plan["block_reason"]
        evidence = {k: plan[k] for k in ("estimate_usd", "spent_usd", "total_cap_usd",
                                         "per_run_cap_usd")} | {"n_keywords": len(fetch)}
        if reason == "cache only":
            self._event("cache_only", f"No paid call in this mode; {len(fetch)} keyword(s) "
                        "have no saved volume.", n_keywords=len(fetch))
            return out
        if reason == "no credentials":
            self._event("no_credentials", "DataForSEO login or password missing in .env; "
                        "no call made.", n_keywords=len(fetch))
            return out
        if reason == "dry run":
            self._event("dry_run", "Dry run: estimate only, no call made.", **evidence)
            return out
        if reason:
            self._event("budget_cap", f"Volume call not sent: {reason}.", **evidence)
            return out

        estimate = plan["estimate_usd"]
        # The API lowercases keywords; send them that way so the answer matches.
        payload = [{"keywords": [norm(k) for k in fetch],
                    "location_code": self.cfg["location_code"],
                    "language_code": self.cfg["language_code"]}]
        # Count the money BEFORE the call: if the run dies mid-call, it stays counted.
        self.budget.record(estimate, estimate, len(fetch),
                           "pending: unknown, assumed charged", keywords=payload[0]["keywords"])
        try:
            resp = self._transport(self.cfg["endpoint"], payload, self._creds)
        except Exception as e:                       # no retry: it may cost money again
            self._event("api_error", f"Volume call failed ({type(e).__name__}); no volumes.",
                        **evidence)
            return out
        resp = resp if isinstance(resp, dict) else {}
        cost = resp.get("cost")
        cost = cost if isinstance(cost, (int, float)) and not isinstance(cost, bool) else estimate
        self.budget.record(round(cost - estimate, 6), 0.0, len(fetch),
                           "correction: real cost from the API", actual_usd=cost,
                           estimated_usd=estimate)
        task = (resp.get("tasks") or [{}])[0] or {}
        if resp.get("status_code") != OK or task.get("status_code") != OK:
            self._event("api_error", f"DataForSEO answered with status "
                        f"{resp.get('status_code')}/{task.get('status_code')}; no volumes.",
                        **evidence, cost_usd=cost)
            return out
        items = ((task.get("result") or [{}])[0] or {}).get("items") or []
        if not items:          # nothing at all for a paid call: don't hide it for 30 days
            self._event("api_error", "DataForSEO answered OK but with no items; nothing cached.",
                        **evidence, cost_usd=cost)
            return out
        found: dict[str, tuple] = {}
        bad = []
        for it in items:
            info = (it.get("keyword_info") or {}) if isinstance(it, dict) else {}
            kw = norm(str(it.get("keyword", ""))) if isinstance(it, dict) else ""
            v = info.get("search_volume")
            if not _valid_volume(v):          # doubtful number: refused, kept as "no data"
                bad.append({"keyword": kw, "value": repr(v)[:40]})
                v = None
            found[kw] = (v, info.get("monthly_searches") or [] if v is not None else [])
        if bad:
            self._event("bad_value", "DataForSEO returned volumes that are not whole numbers "
                        ">= 0; refused and stored as no data.", items=bad)
        for k in fetch:
            v, monthly = found.get(norm(k), (None, []))
            self.cache.put(k, v, monthly, self.today)   # paid for: cached, a re-run costs $0
        fetched = {norm(k) for k in fetch}
        for k in keywords:                    # every spelling of a fetched keyword gets its answer
            if k not in self.answered and k not in plan["too_long"] and norm(k) in fetched:
                out[k] = found.get(norm(k), (None, []))[0]
                self.answered.add(k)
        return out
