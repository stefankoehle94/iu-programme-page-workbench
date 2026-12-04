"""System → "Leads (mock)" (plan W2): the test entries of the mock lead form, read-only.
Only lines marked "mock": true are shown; a broken line is skipped, never guessed."""
from __future__ import annotations

import json
import socket
from html import escape
from pathlib import Path

COLUMNS = (("at", "When"), ("programme", "Programme"), ("interest", "Interest"),
           ("first_name", "First name"), ("last_name", "Last name"), ("email", "Email"),
           ("phone", "Phone"))
NOTE = ("Mock: test entries only. Nothing leaves this computer and no CMS is connected; the form "
        "on the local test page stores each entry in data/leads/<programme>.jsonl.")


def load(root: Path) -> list[dict]:
    rows = []
    for f in sorted((Path(root) / "data" / "leads").glob("*.jsonl")):
        try:
            lines = f.read_text("utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("mock") is True:
                rows.append(e)
    return sorted(rows, key=lambda e: str(e.get("at") or ""), reverse=True)


def html(rows: list[dict], names: dict) -> str:
    head = f"<p class='wb-small'>{escape(NOTE)}</p>"
    if not rows:
        return head + "<p class='wb-small'>No test entries yet.</p>"
    body = "".join(
        "<tr>" + "".join(
            f"<td>{escape(str(names.get(str(e.get(k)), e.get(k)) if k == 'programme' else e.get(k) or ''))}</td>"
            for k, _ in COLUMNS) + "<td>mock</td></tr>" for e in rows)
    return (head + "<table class='wb-pages'><thead><tr>"
            + "".join(f"<th>{escape(label)}</th>" for _, label in COLUMNS)
            + "<th>Kind</th></tr></thead><tbody>" + body + "</tbody></table>")


def server_up(port: int) -> bool:
    """Does something answer on 127.0.0.1:<port>? (the local page server; never another host)"""
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.3):
            return True
    except (OSError, ValueError):
        return False


def page_url(port: int, slug: str) -> str:
    return f"http://127.0.0.1:{int(port)}/p/{slug}/"
