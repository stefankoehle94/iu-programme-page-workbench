"""System → "Leads (mock)" (plan W2): the test entries of the mock lead form, read-only.
Only lines marked "mock": true are shown; a broken line is skipped, never guessed."""
from __future__ import annotations

import json
import socket
from html import escape
from pathlib import Path

SERVER_NAME = "local-test"          # pipeline/serve/server.py Handler.server_version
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


def leads_html(rows: list[dict], names: dict) -> str:
    head = f"<p class='wb-small'>{escape(NOTE)}</p>"
    if not rows:
        return head + "<p class='wb-small'>No test entries yet.</p>"  # html-safe: head is built above with escape()
    body = "".join(
        "<tr>" + "".join(
            f"<td>{escape(str(names.get(str(e.get(k)), e.get(k)) if k == 'programme' else e.get(k) or ''))}</td>"
            for k, _ in COLUMNS) + "<td>mock</td></tr>" for e in rows)
    return (head + "<table class='wb-pages'><thead><tr>"  # html-safe: head and body are built with escape()
            + "".join(f"<th>{escape(label)}</th>" for _, label in COLUMNS)
            + "<th>Kind</th></tr></thead><tbody>" + body + "</tbody></table>")


def server_state(port: int) -> str:
    """'ours' (our local page server answers on 127.0.0.1:<port>), 'other' (another program
    holds the port: never linked) or 'down'. Never another host (audit 2026-12-05)."""
    try:
        conn = socket.create_connection(("127.0.0.1", int(port)), timeout=0.5)
    except (OSError, ValueError):
        return "down"
    try:                                  # something holds the port: is it our server?
        with conn:
            conn.settimeout(0.5)
            conn.sendall(b"HEAD /danke HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
            head = conn.recv(1024).decode("latin-1", "replace")
    except OSError:
        return "other"
    server = next((ln.split(":", 1)[1].strip() for ln in head.split("\r\n")
                   if ln.lower().startswith("server:")), "")
    return "ours" if server.startswith(SERVER_NAME) else "other"


def server_up(port: int) -> bool:
    """Our local page server answers (another program on the port doesn't count)."""
    return server_state(port) == "ours"


def page_url(port: int, slug: str) -> str:
    return f"http://127.0.0.1:{int(port)}/p/{slug}/"
