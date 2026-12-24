"""Show the monthly budget on a page that only this computer can open."""

from __future__ import annotations

import datetime as dt
import hmac
import secrets
import sqlite3
import webbrowser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ktf import money, report
from ktf.errors import Stop
from ktf.ledger import VERSION, meta

STYLE = """
:root { color-scheme: light dark; --ink:#1f2933; --soft:#5f6c7b; --line:#dfe5ea; --page:#f6f4ef;
  --card:#fff; --under:#23694a; --over:#b3261e; --flag:#fff3d6; --flagink:#5c4300; }
@media (prefers-color-scheme: dark) { :root { --ink:#e8ecef; --soft:#a3afba; --line:#36424c;
  --page:#151b20; --card:#1e262d; --under:#7fcca6; --over:#ff9d94; --flag:#40351a;
  --flagink:#ffe2a0; } }
* { box-sizing:border-box } body { margin:0; background:var(--page); color:var(--ink);
  font:16px/1.5 system-ui,sans-serif } main { max-width:760px; margin:0 auto; padding:32px 16px }
h1 { font-size:1.5rem; margin:0 } h2 { font-size:1.2rem; margin:0 } .soft { color:var(--soft) }
section { background:var(--card); border:1px solid var(--line); border-radius:12px;
  padding:20px; margin:20px 0 } header { display:flex; flex-wrap:wrap; gap:4px 16px;
  align-items:baseline; justify-content:space-between }
.scroll { overflow-x:auto } table { width:100%; border-collapse:collapse; margin-top:12px }
th,td { padding:8px 6px; text-align:right; border-bottom:1px solid var(--line);
  font-variant-numeric:tabular-nums; white-space:nowrap } th { font-weight:600 }
thead th { color:var(--soft); font-size:.85rem } th:first-child { text-align:left;
  white-space:normal } tfoot th,tfoot td { font-weight:700; border-bottom:0 }
.under { color:var(--under) } .over { color:var(--over) } .problem { background:var(--flag);
  color:var(--flagink); border-radius:8px; padding:10px 14px; margin:12px 0 0 }
ul { margin:12px 0 0; padding-left:20px }
"""


def _row(line: report.Line) -> str:
    if line.difference is None:
        kind = ""
    else:
        kind = "over" if line.difference < 0 else "under"
    note = f' <span class="soft">({escape(line.status)})</span>' if line.status else ""
    return (
        f'<tr><th scope="row">{escape(line.name)}{note}</th><td>{money.show(line.budget) or "–"}'
        f"</td><td>{money.show(line.spent) or '–'}</td>"
        f'<td class="{kind}">{money.signed(line.difference) or "–"}</td></tr>'
    )


def _section(month: report.Month) -> str:
    total = report.Line("Total", month.total.budget, month.total.spent, month.total.difference)
    problem = f'<p class="problem">{escape(month.problem)}</p>' if month.problem else ""
    notes = "".join(f"<li>{escape(note)}</li>" for note in month.notes)
    return (
        f"<section><header><h2>{month.title}</h2>"
        f'<span class="soft">{escape(month.total.status)}</span></header>{problem}'
        '<div class="scroll"><table><thead><tr><th scope="col">Category</th>'
        '<th scope="col">Budget</th><th scope="col">Spent</th><th scope="col">Left</th></tr></thead>'
        f"<tbody>{''.join(map(_row, month.lines))}</tbody><tfoot>{_row(total)}</tfoot></table></div>"
        + (f"<ul>{notes}</ul>" if notes else "")
        + "</section>"
    )


def page(home: Path, today: dt.date) -> str:
    path = home / "ledger.sqlite"
    if not path.exists():
        raise Stop("There is nothing to show yet. Run `ktf update` first.")
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    try:
        ready = db.execute("PRAGMA user_version").fetchone()[0] == VERSION and meta(db, "updated")
        if not ready:
            raise Stop("There is nothing to show yet. Run `ktf update` first.")
        updated = dt.datetime.fromisoformat(ready).strftime("%B %d, %Y at %H:%M")
        months = report.monthly(db, today)
    except sqlite3.DatabaseError as error:
        raise Stop(f"The database cannot be read: {error}. Run `ktf update`.") from None
    finally:
        db.close()
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"><title>Monthly budget</title>'
        f"<style>{STYLE}</style></head><body><main><h1>Monthly budget</h1>"
        f'<p class="soft">Last updated {updated}. Plus means under budget, and minus means over.</p>'
        f"{''.join(map(_section, months))}</main></body></html>"
    )


def serve(home: Path, today: dt.date | None, open_browser: bool) -> None:
    page(home, today or report.today())  # stop now, with a clear message, if it cannot be shown
    address = f"/{secrets.token_urlsafe(24)}/"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if not hmac.compare_digest(self.path.encode(), address.encode()):
                self._send(404, "Not found")
                return
            try:
                self._send(200, page(home, today or report.today()))
            except Stop as error:
                self._send(503, f"<!doctype html><title>Budget</title><p>{escape(str(error))}</p>")

        def _send(self, status: int, text: str) -> None:
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            """Keep the private address out of the terminal's history of requests."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}{address}"
        print(f"Your budget is at {url}  Press Control-C to close it.", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nClosed.")
