"""Freshness loop: re-check saved pages, rebuild only what changed (Stefan 2026-12-02).

Off by default: `auto_refresh` in config/refresh.yaml (global, plus a per-programme override).
For each programme that is switched on:
1. Pages: if any source was last checked more than `pages_max_age_hours` ago, run the existing
   `python -m pipeline.run fetch` once and read its CHANGED / FAILED lines.
2. Rebuild only programmes whose sources changed (a changed page without a programme, i.e. an
   IU-wide or independent page, affects all), or that have a fact whose `valid_until` passed:
   `python -m pipeline.run create --programme <slug>`. Unchanged programmes cost nothing.
3. Keyword volumes older than `volumes_max_age_days`: refreshed through the existing paid path
   only with `volume_refresh.approved` and a cap; otherwise an exception, no spend.
A released page is never replaced silently: a rebuild with a different result is parked in
data/pages/<slug>/versions/<time>/ and waits for the user (ready_to_publish).

    python -m pipeline.refresh                       # scheduled run (make refresh)
    python -m pipeline.refresh --programme <slug>    # one-off check, even when switched off
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


from pipeline.decisions import append_decision, load_decisions, open_exceptions
from pipeline.keywords.dataforseo import VolumeCache, main_checkout
from pipeline.util import load_yaml, read_yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "refresh.yaml"
TS = "%Y-%m-%dT%H:%M:%SZ"
STAMP = "%Y%m%dT%H%M%SZ"
PAGE_FILES = ("default.html", "page.json")       # what "the page" is when comparing
# what is kept and restored together: the page, its report, its Lighthouse audit (and the views
# audited on it) and its explanation: one build's files never mix with another's
KEEP_FILES = PAGE_FILES + ("report.json", "lighthouse.json", "rationale.json", "rationale.md")
VIEWS_DIR = ".views"                              # kept too: <VIEWS_DIR>/<interest>-<stage>.html
STEP = "research"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VERSION = re.compile(r"^\d{8}T\d{6}Z$")


def load_refresh_config(path: Path | None = None) -> dict:
    return load_yaml(path or CONFIG)


def auto_refresh_on(cfg: dict, slug: str) -> bool:
    """Per-programme override wins over the global default (default: off)."""
    own = (cfg.get("programmes") or {}).get(slug) or {}
    if "auto_refresh" in own:
        return bool(own["auto_refresh"])
    return bool(cfg.get("auto_refresh", False))


# ---------- state ----------

def _read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _parse(ts: str | None) -> datetime | None:
    try:
        return datetime.strptime(ts, TS).replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def last_checked(slug: str, root: Path = ROOT, cfg: dict | None = None) -> dict:
    """What the Workbench shows per programme: when it was last checked and rebuilt."""
    cfg = cfg or load_refresh_config()
    state = _read_json(Path(root) / cfg["state_file"], {})
    own = (state.get("programmes") or {}).get(slug) or {}
    return {"last_checked": own.get("last_checked"), "last_rebuilt": own.get("last_rebuilt")}


# ---------- inputs ----------

def _sources(root: Path) -> dict[str, dict]:
    out = {}
    for meta in sorted((Path(root) / "data" / "sources").glob("*/meta.json")):
        m = _read_json(meta, None)
        if isinstance(m, dict):
            out[meta.parent.name] = m
    return out


def _parse_fetch(output: str, sources: dict) -> tuple[list[str], list[str]]:
    by_url = {m.get("url"): sid for sid, m in sources.items()}
    changed, failed = [], []
    for line in output.splitlines():
        if line.startswith("CHANGED "):
            sid = line[len("CHANGED "):].split(":", 1)[0].strip()
            changed.append(sid)
        elif line.startswith("FAILED "):
            url = line[len("FAILED "):].rsplit(": ", 1)[0].strip()
            if url in by_url:
                failed.append(by_url[url])
    return changed, failed


def _expired_facts(root: Path, slug: str, today) -> list[str]:
    data = _read_json(Path(root) / "data" / "facts" / f"{_safe(slug)}.json", {})
    facts = data.get("facts", []) if isinstance(data, dict) else data
    out = []
    for f in facts or []:
        until = str(f.get("valid_until") or "")
        try:
            if until and datetime.strptime(until, "%Y-%m-%d").date() < today:
                out.append(f.get("id") or until)
        except ValueError:
            continue
    return out


def _stale_volumes(root: Path, slug: str, cache: VolumeCache, today, max_days: int) -> list[dict]:
    data = _read_json(Path(root) / "data" / "keywords" / f"{_safe(slug)}.json", {})
    out = []
    for k in (data.get("keywords") or []) if isinstance(data, dict) else []:
        if k.get("volume_source") != "dataforseo" or not k.get("keyword"):
            continue
        rec = cache.get(k["keyword"], today.isoformat(), any_age=True)
        if not rec:
            continue
        age = (today - datetime.strptime(rec["fetched_at"], "%Y-%m-%d").date()).days
        if age > max_days:
            out.append({"keyword": k["keyword"], "fetched_at": rec["fetched_at"], "age_days": age})
    return out


# ---------- released page guard ----------

def _safe(slug: str) -> str:
    if not SLUG.match(slug or ""):
        raise ValueError(f"bad slug: {slug!r}")
    return slug


def _view_files(d: Path) -> list[str]:
    """The rendered views next to a page, as names relative to the page folder."""
    return sorted(f"{VIEWS_DIR}/{p.name}" for p in (d / VIEWS_DIR).glob("*.html") if p.is_file())


def _read_page(d: Path) -> dict[str, bytes] | None:
    if not (d / "default.html").is_file():
        return None
    return {n: (d / n).read_bytes() for n in (*KEEP_FILES, *_view_files(d)) if (d / n).is_file()}


def _put_files(d: Path, files: dict[str, bytes]) -> None:
    """Write each file via a temp file + os.replace, so no file is ever half written."""
    d.mkdir(parents=True, exist_ok=True)
    for name, blob in files.items():
        target = d / name
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        os.replace(tmp, target)


def _restore(d: Path, before: dict[str, bytes]) -> None:
    _put_files(d, before)
    for name in (*KEEP_FILES, *_view_files(d)):
        if name not in before and (d / name).exists():
            (d / name).unlink()
    try:
        (d / VIEWS_DIR).rmdir()                 # an emptied views folder goes too
    except OSError:
        pass


def _rebuild_keeping_release(root: Path, slug: str, stamp: str, run) -> tuple[int, dict]:
    """Run the rebuild; the live page is backed up on disk first and always put back.
    A different result is parked in versions/<stamp>/ and waits for the user."""
    d = Path(root) / "data" / "pages" / _safe(slug)
    before = _read_page(d)
    backup = d / "versions" / f".live-{stamp}"
    if before is not None:
        _put_files(backup, before)              # survives a crash or Ctrl-C during the build
    code, after = 1, None
    try:
        code, _ = run()
        after = _read_page(d)
    finally:
        if before is not None:
            changed = after is not None and any(
                after.get(n) != before.get(n) for n in PAGE_FILES)
            if changed:
                _put_files(d / "versions" / stamp, after)
            _restore(d, before)
            shutil.rmtree(backup, ignore_errors=True)
    if before is None:
        return code, {"page": "first build kept in place" if after else "no page built"}
    if after is None:
        return code, {"page": "build produced no page, old page restored"}
    if any(after.get(n) != before.get(n) for n in PAGE_FILES):
        return code, {"page": "new version waits", "version": stamp}
    return code, {"page": "unchanged"}


def promote_version(slug: str, version: str, root: Path = ROOT) -> dict:
    """The user publishes a waiting version: it replaces the live page, the old page is
    archived under versions/<stamp>-replaced/. Logged as who=user."""
    if not SLUG.match(slug or "") or not VERSION.match(version or ""):
        raise ValueError(f"bad slug or version: {slug!r} {version!r}")
    d = Path(root) / "data" / "pages" / slug
    vdir = d / "versions" / version
    new = {n: (vdir / n).read_bytes() for n in (*KEEP_FILES, *_view_files(vdir))
           if (vdir / n).is_file()}
    if not all(n in new for n in PAGE_FILES):
        raise FileNotFoundError(f"no complete waiting version {version!r} for {slug}")
    old = _read_page(d)
    stamp = datetime.now(timezone.utc).strftime(STAMP)
    if old is not None:
        _put_files(d / "versions" / f"{stamp}-replaced", old)
    _restore(d, new)
    rec = append_decision(Path(root) / "data" / "decisions", slug, step=STEP,
                          subject=f"refresh:{slug}", action="publish", who="user",
                          reason=f"The user published the refreshed version {version}.",
                          evidence={"version": version,
                                    "previous_page": f"{stamp}-replaced" if old else None})
    return {"slug": slug, "version": version, "decision": rec["id"]}


# ---------- the loop ----------

def run_refresh(*, cfg: dict, root: Path, runner, now: datetime, slugs: list[str],
                cache_dir: Path, volume_cfg: dict, log=None, force: bool = False,
                only: str | None = None) -> dict:
    log = log or (lambda *_: None)
    root = Path(root)
    decisions_dir = root / "data" / "decisions"
    now_s, stamp, today = now.strftime(TS), now.strftime(STAMP), now.date()
    max_hours, max_days = cfg["pages_max_age_hours"], cfg["volumes_max_age_days"]
    retry_days = cfg.get("volume_retry_days", 7)
    vol = cfg.get("volume_refresh") or {}
    cap = vol.get("approve_usd")
    volume_ok = bool(vol.get("approved")) and isinstance(cap, (int, float)) and cap > 0
    thresholds = {"pages_max_age_hours": max_hours, "volumes_max_age_days": max_days,
                  "volume_refresh_approved": volume_ok,
                  "approve_usd_per_programme": cap if volume_ok else None,
                  "volume_retry_days": retry_days}

    state_path = root / cfg["state_file"]
    state = _read_json(state_path, {})
    for key in ("sources", "programmes", "pending", "volume_attempts"):
        state.setdefault(key, {})
    sources = _sources(root)

    if only is not None:
        targets, skipped_off = [only], []
    else:
        targets = [s for s in slugs if auto_refresh_on(cfg, s)]
        skipped_off = [s for s in slugs if s not in targets]

    # 1. pages
    stale = [sid for sid in sources
             if (_parse(state["sources"].get(sid)) is None
                 or now - _parse(state["sources"][sid]) > timedelta(hours=max_hours))]
    fetched, changed, failed, fetch_exit = False, [], [], None
    result_changes: dict = {}
    if targets and (only is not None or force or stale):
        args = ["-m", "pipeline.run", "fetch"] + (["--programme", only] if only else [])
        fetch_exit, out = runner(args)
        fetched = True
        changed, failed = _parse_fetch(out or "", sources)
        log(f"fetch exit {fetch_exit}: {len(changed)} changed, {len(failed)} failed")
        # A change is remembered per programme (also switched-off ones) until a rebuild
        # succeeds: fetch reports CHANGED only once, so it must not get lost.
        # E9 (the user approved "All core evals" 2026-12-04): a cosmetic change (dates, times,
        # tracking ids) never triggers a rebuild; a lost fact quote or other new text does.
        from pipeline.change_significance import judge_source, load_rules as change_rules
        rules = change_rules(Path(root) / "config" / "refresh.yaml") \
            if (Path(root) / "config" / "refresh.yaml").exists() else change_rules()
        result_changes = {}
        for sid in changed:
            owner = sources.get(sid, {}).get("programme")
            for slug in ([owner] if owner else slugs):
                facts = (_read_json(root / "data" / "facts" / f"{slug}.json", {}) or {}).get(
                    "facts") or []
                judged = judge_source(root, sid, facts, rules)
                result_changes.setdefault(sid, {})[slug] = judged["kind"]
                # every judgement is logged: its own decision when it could be judged; an
                # "unknown" one goes into the refresh decision's evidence (change_kinds)
                if judged["kind"] != "unknown":
                    append_decision(decisions_dir, slug, step=STEP, subject=f"change:{sid}",
                                    action="rebuild" if judged["rebuild"] else "ignore",
                                    evidence={"kind": judged["kind"], **judged["evidence"]},
                                    at=now_s, reason=("Page change: " + judged["why"] + (
                                        "; no rebuild." if not judged["rebuild"] else "; rebuild.")))
                if not judged["rebuild"]:
                    continue
                pend = state["pending"].setdefault(slug, [])
                if sid not in pend:
                    pend.append(sid)
        # Stamp as checked only what this fetch really covered, and only if it ran through
        # (a FAILED line can't be matched for every kind of error).
        covered = [sid for sid, m in sources.items()
                   if only is None or m.get("programme") in (only, None)]
        if fetch_exit == 0 or failed:
            for sid in covered:
                if sid not in failed:
                    state["sources"][sid] = now_s
        _write_json(state_path, state)

    cache = VolumeCache(Path(cache_dir), max_days, volume_cfg["location_code"],
                        volume_cfg["language_code"])
    result = {"at": now_s, "fetched": fetched, "fetch_exit": fetch_exit, "changed": changed,
              "failed": failed, "rebuilt": [], "skipped": [], "exceptions": [],
              "new_versions": [], "thresholds": thresholds,
              "change_kinds": result_changes if fetched else {},
              "mode": f"manual:{only}" if only else "scheduled"}

    # Switched-off programmes: noted only in the run file, not in the decision log
    # (Control 2026-12-02: the decision log holds real checks, rebuilds and exceptions).
    result["skipped_off"] = [{"slug": s, "reason": "auto_refresh off",
                              "pending_changes": state["pending"].get(s, [])}
                             for s in skipped_off]
    result["skipped"].extend(skipped_off)

    for slug in targets:
        why_sources = list(state["pending"].get(slug, []))
        expired = _expired_facts(root, slug, today)
        old_volumes = _stale_volumes(root, slug, cache, today, max_days)
        last_try = _parse(state["volume_attempts"].get(slug))
        recently_tried = last_try is not None and now - last_try < timedelta(days=retry_days)
        evidence = {"changed_sources": why_sources, "expired_facts": expired,
                    "stale_volumes": old_volumes, "thresholds": thresholds,
                    "fetched": fetched}
        kinds = {sid: by[slug] for sid, by in result_changes.items() if slug in by}
        if kinds:
            evidence["change_kinds"] = kinds

        if old_volumes and not volume_ok:
            if _volume_exception(decisions_dir, slug, old_volumes, max_days, thresholds, now_s):
                result["exceptions"].append({"slug": slug, "kind": "stale_data"})

        refresh_volumes = bool(old_volumes) and volume_ok and not recently_tried
        if old_volumes and volume_ok and recently_tried:
            evidence["volume_refresh"] = f"tried {state['volume_attempts'][slug]}, waiting " \
                                         f"{retry_days} days before the next paid attempt"
        if not (why_sources or expired or refresh_volumes):
            append_decision(decisions_dir, slug, step=STEP, subject=f"refresh:{slug}",
                            action="skip", evidence=evidence, at=now_s,
                            reason="Nothing changed: no source changed, no fact expired, "
                                   "no volume refresh due.")
            result["skipped"].append(slug)
            state["programmes"].setdefault(slug, {})["last_checked"] = now_s
            continue

        args = ["-m", "pipeline.run", "create", "--programme", slug]
        if refresh_volumes:
            args += ["--volume", "live", "--approve-usd", str(cap)]
            state["volume_attempts"][slug] = now_s
        code, guard = _rebuild_keeping_release(root, slug, stamp, lambda: runner(args))
        evidence.update({"create_exit": code, **guard})
        parts = ([f"{len(why_sources)} source(s) changed"] if why_sources else []) + \
                ([f"{len(expired)} fact(s) past valid_until"] if expired else []) + \
                ([f"volumes older than {max_days} days (approved, cap ${cap} per programme)"]
                 if refresh_volumes else [])
        append_decision(decisions_dir, slug, step=STEP, subject=f"refresh:{slug}",
                        action="rebuild", evidence=evidence, at=now_s,
                        reason="Rebuilt because " + ", ".join(parts) + "."
                               + ("" if code == 0 else f" The create run exited with {code}."))
        own = state["programmes"].setdefault(slug, {})
        own["last_checked"] = now_s
        if code != 0:
            append_decision(decisions_dir, slug, step=STEP, subject=f"refresh:{slug}",
                            action="exception", exception_kind="step_failed",
                            evidence={"create_exit": code, **guard}, at=now_s,
                            reason="The refresh rebuild failed; the current page stays and the "
                                   "change is kept for the next run.")
            result["exceptions"].append({"slug": slug, "kind": "step_failed"})
        else:
            state["pending"].pop(slug, None)
            own["last_rebuilt"] = now_s
            result["rebuilt"].append(slug)
        if guard.get("version"):
            append_decision(decisions_dir, slug, step=STEP, subject=f"refresh:{slug}",
                            action="exception", exception_kind="ready_to_publish",
                            evidence={"version": guard["version"], "create_exit": code},
                            at=now_s,
                            reason="The refresh built a different page. The current page stays "
                                   "live until the user publishes the new version.")
            result["new_versions"].append({"slug": slug, "version": guard["version"]})
        _write_json(state_path, state)

    _write_json(state_path, state)
    _write_json(root / cfg["runs_dir"] / f"refresh_{stamp}.json", result)
    return result


def _volume_exception(decisions_dir, slug, old, max_days, thresholds, now_s) -> bool:
    """One open exception per programme, not a new one every day. True if written."""
    subject = f"refresh:{slug}:volumes"
    if any(d.get("subject") == subject
           for d in open_exceptions(load_decisions(decisions_dir, slug))):
        return False
    reason = (f"{len(old)} keyword volume(s) older than {max_days} days. Refreshing costs money: "
              "set volume_refresh.approved and approve_usd in config/refresh.yaml to allow it.")
    evidence = {"stale_volumes": old, "thresholds": thresholds}
    try:
        append_decision(decisions_dir, slug, step=STEP, subject=subject,
                        action="exception", exception_kind="stale_data", reason=reason,
                        evidence=evidence, at=now_s)
    except ValueError:
        # TODO(stale_data): remove once IU · 1–3 adds "stale_data" to EXCEPTION_KINDS in
        # pipeline/decisions.py. Until then log it as a plain decision so the run continues.
        append_decision(decisions_dir, slug, step=STEP, subject=subject,
                        action="stale_data_pending", reason=reason, evidence=evidence, at=now_s)
    return True


# ---------- command line ----------

def subprocess_runner(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    print(out, end="")
    return proc.returncode, out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--programme", help="one-off check of this programme (works when off)")
    ap.add_argument("--force", action="store_true", help="fetch even if checked < 24 h ago")
    a = ap.parse_args(argv)
    cfg = load_refresh_config()
    from pipeline import registry
    slugs = [p["slug"] for p in registry.programme_list(ROOT)]
    if a.programme and a.programme not in slugs:
        ap.error(f"unknown programme: {a.programme}")
    vcfg = read_yaml(ROOT / "config" / "keyword_volume.yaml")
    res = run_refresh(cfg=cfg, root=ROOT, runner=subprocess_runner,
                      now=datetime.now(timezone.utc), slugs=slugs,
                      cache_dir=main_checkout(ROOT) / vcfg["cache_dir"], volume_cfg=vcfg,
                      log=print, force=a.force, only=a.programme)
    print(f"refresh: fetched={res['fetched']} changed={len(res['changed'])} "
          f"rebuilt={res['rebuilt']} skipped={res['skipped']} "
          f"new versions waiting={res['new_versions']} exceptions={res['exceptions']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
