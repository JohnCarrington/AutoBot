"""The dashboard's data service (design section 9; hosted as AutoBot 161's, owner, 8 November 2026): it listens on
127.0.0.1 only (dashboard.port), behind nginx, which listens on this server's Tailscale address only (port 3000,
deploy/autobot-dashboard.nginx) and serves the page (dashboard/static/index.html).

    .venv/bin/python -m dashboard.server        (systemd: deploy/autobot-dashboard.service)

  POST /auth          {"password": "..."}: a signed session cookie (dashboard/auth.py); 401 if wrong; 429 after
                      dashboard.login_failures_per_minute wrong ones in a minute.
  POST /logout        ends the session.
  GET  /auth-check    200 with a genuine session, else 401 (nginx's auth_request for every gated address).
  GET  /api/status    (also "planner", only while PLANNER_OBSERVE is on: the Structural Trade Planner's panel, from its
                      own file; observe only)
                      the trading engine's status (data/trading/<PAIR>/status.json, written by the price service
                      every few seconds): the analyser's state and direction, the strategies allowed now, the open
                      trades with live pips, today's trades and pips, warnings, whether TRADING is on, the pause
                      switch, and this session's csrf token. A status older than dashboard.status_stale_seconds
                      (or none) is a warning.
  POST /api/pause     {"paused": true|false}: the pause switch (the file trading.pause_file). Needs the session, its
                      csrf token in X-CSRF-Token, and no Origin from another site. Each change is recorded
                      (records/book.py) and sent on Telegram.
  GET  /api/stp/...   the Structural Trade Planner tab (dashboard/stp.py; read only, observe only): overview, candles,
                      history, recommendation, evaluation, and the vendored chart library. Needs the session. A failure
                      there answers that request only, never the status or the pause switch.
  GET  /api/assessment/...  the Market assessment tab (dashboard/assessment.py; read only, display only): the engine's
                      market-assessment snapshot (shared H4/H1/M5 structure, weekly/daily context labelled not
                      validated, the PMA), the planner's anticipated movements, STP's sequential movement and opposing
                      plans, and the news context. Needs the session. A failure there answers that request only.
  GET  /api/history   ?from=YYYY-MM-DD&to=YYYY-MM-DD (UK days, both included; neither: every trade) &paper=1 (also
                      the paper trades): the bot's own trade records (records.folder/<PAIR>/trades.jsonl, and
                      paper/trades.jsonl), never IG, so it goes back to the very first trade: the trades closed in
                      those days (newest first), their totals (trades, wins, losses, pips, £) and the same by
                      strategy, and the UK day of the first trade recorded. Read only. Needs the session.
It never contacts IG and never places, changes or closes a trade.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
import time
from collections import deque
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from dashboard.auth import COOKIE, clear_cookie_header, cookie_header, load_secrets, make_cookie, password_ok, read_cookie

log = logging.getLogger("autobot.dashboard")
UTC = timezone.utc
HOST = "127.0.0.1"                                       # never anything else: nginx is the only way in


class Dashboard:
    """Everything the handler needs; separate so tests can drive it."""

    def __init__(self, settings: Any, secrets: Any, alerts: Any, now: Any = lambda: datetime.now(UTC)):
        self.s, self.secrets, self.alerts, self.now = settings, secrets, alerts, now
        self.d = settings.dashboard
        self.failures: deque = deque()
        self._lock = threading.Lock()

    # ---- sessions -------------------------------------------------------------------------------

    def session(self, cookie_text: str | None) -> dict | None:
        if not cookie_text:
            return None
        c = SimpleCookie()
        try:
            c.load(cookie_text)
        except Exception:                                   # noqa: BLE001
            return None
        m = c.get(COOKIE)
        return read_cookie(m.value if m else None, self.secrets, self.now().timestamp())

    def login(self, password: str) -> tuple[int, dict, str | None]:
        with self._lock:
            t = self.now().timestamp()
            while self.failures and self.failures[0] < t - 60:
                self.failures.popleft()
            if len(self.failures) >= self.d.login_failures_per_minute:
                return 429, {"ok": False, "error": "too many wrong passwords: wait a minute"}, None
            if not password_ok(password, self.secrets):
                self.failures.append(t)
                log.warning("Dashboard: a wrong password.")
                return 401, {"ok": False}, None
        value, _csrf = make_cookie(self.secrets, self.d.session_days, self.now().timestamp())
        log.info("Dashboard: logged in.")
        return 200, {"ok": True}, cookie_header(value, self.d.session_days)

    # ---- the status ---------------------------------------------------------------------------------

    def status_file(self) -> Path:
        return Path(self.d.status_folder) / self.s.market.pair / "status.json"

    def status(self, session: dict) -> dict:
        warnings = []
        try:
            st = json.loads(self.status_file().read_text())
        except (FileNotFoundError, ValueError):
            st = {}
            warnings.append("The trading engine has not reported: no status yet (is the price service running?)")
        if st.get("generated_utc"):
            age = (self.now() - datetime.fromisoformat(st["generated_utc"].replace("Z", "+00:00"))).total_seconds()
            if age > self.d.status_stale_seconds:
                warnings.append(f"The trading engine's status is {int(age)} seconds old (is the price service running?)")
        paused = Path(self.s.trading.pause_file).exists()
        extra = {}
        if getattr(getattr(self.s, "switches", None), "planner_observe", False):
            # the planner's panel (observe only), only while PLANNER_OBSERVE is on (owner's R3, 17 November 2026):
            # its own file, read only. Off: the status has no "planner" at all and the page shows nothing of it.
            try:
                from planner.panel import panel
                from dashboard.stp import mode
                extra["planner"] = panel(self.s, self.now())
                extra["planner"]["label"] = mode(self.s)["label"]      # Stage A or B (owner, 25 November 2026)
                try:                                    # the compact card for the main dashboard (STP tab's summary)
                    from dashboard.stp import card
                    extra["planner"]["card"] = card(self.s, self.now())
                except Exception:                       # noqa: BLE001  the panel still shows without it
                    pass
            except Exception as e:                      # noqa: BLE001  never breaks the status
                extra["planner"] = {"label": "OBSERVE ONLY — DOES NOT CONTROL TRADING", "available": False,
                                    "message": f"The planner's file could not be read ({type(e).__name__})."}
        return st | extra | {"paused": paused, "warnings": warnings + list(st.get("warnings", [])),
                     "csrf": session["csrf"], "served_utc": self.now().strftime("%Y-%m-%dT%H:%M:%SZ")}

    # ---- the trading history (the bot's own trade records) -----------------------------------------------------

    HISTORY_FIELDS = ("reference", "strategy", "direction", "opened_utc", "closed_utc", "open_price", "close_price",
                      "pips", "gbp", "result", "how_closed", "close_reason", "best_pips", "minutes_open", "market_state")

    def _closed_trades(self, paper: bool) -> list[dict]:
        base = Path(self.s.records.folder) / self.s.market.pair
        out = []
        for path, is_paper in [(base / "trades.jsonl", False)] + ([(base / "paper" / "trades.jsonl", True)] if paper else []):
            try:
                lines = path.read_text().splitlines()
            except FileNotFoundError:
                continue
            parsed = []
            for line in lines:
                try:
                    parsed.append(json.loads(line))
                except ValueError:
                    continue                                # a line that cannot be read is left out, never guessed
            from records.book import apply_corrections      # IG's own close found later (27 November 2026)
            for r in apply_corrections(parsed):
                try:
                    closed = datetime.fromisoformat(r["closed_utc"].replace("Z", "+00:00"))
                    pips, gbp = Decimal(str(r["pips"])), Decimal(str(r["gbp"]))
                except (ValueError, KeyError, TypeError, InvalidOperation, AttributeError):
                    continue                                # a line that cannot be read is left out, never guessed
                out.append((closed, pips, gbp, is_paper, r))
        return out

    @staticmethod
    def _query(text: str) -> dict:
        """name=value pairs after the "?" (plain dates and 0/1 only: nothing needs decoding)."""
        out: dict = {}
        for part in text.split("&"):
            name, eq, value = part.partition("=")
            if name and eq:
                out.setdefault(name, []).append(value)
        return out

    def history(self, query: str) -> tuple[int, dict]:
        from zoneinfo import ZoneInfo
        q = self._query(query)
        tz = self.s.hours.timezone
        uk = ZoneInfo(tz) if isinstance(tz, str) else tz
        try:
            first = date.fromisoformat(q["from"][0]) if "from" in q else None
            last = date.fromisoformat(q["to"][0]) if "to" in q else None
        except ValueError:
            return 400, {"ok": False, "error": "from and to must be dates (YYYY-MM-DD)"}
        if first and last and first > last:
            return 400, {"ok": False, "error": "from is after to"}
        paper = q.get("paper", ["0"])[0] == "1"
        rows = self._closed_trades(paper)
        days = [c.astimezone(uk).date() for c, *_ in rows]
        chosen = [(c, p, g, pp, r) for (c, p, g, pp, r), d in zip(rows, days)
                  if (first is None or d >= first) and (last is None or d <= last)]
        chosen.sort(key=lambda x: x[0], reverse=True)

        def totals(items):
            return {"trades": len(items), "wins": sum(g > 0 for _, _, g, _, _ in items),
                    "losses": sum(g < 0 for _, _, g, _, _ in items),
                    "pips": str(sum((p for _, p, _, _, _ in items), Decimal(0))),
                    "gbp": str(sum((g for _, _, g, _, _ in items), Decimal(0)))}
        # the owner's closes by hand are kept apart: never in the bot's totals (owner, 11 November 2026)
        from records.book import is_owner_close
        owner = [x for x in chosen if is_owner_close(x[4])]
        bot = [x for x in chosen if not is_owner_close(x[4])]
        by: dict = {}
        for x in bot:
            by.setdefault(x[4].get("strategy", "?"), []).append(x)
        strategies = sorted(({"strategy": k} | totals(v) for k, v in by.items()), key=lambda b: (-b["trades"], b["strategy"]))
        trades = [{k: r.get(k) for k in self.HISTORY_FIELDS} | {"paper": pp, "half_closed": bool(r.get("half_close")),
                                                                 "closed_by": "owner" if is_owner_close(r) else "bot"}
                  for _, _, _, pp, r in chosen]
        return 200, {"ok": True, "from": first.isoformat() if first else None, "to": last.isoformat() if last else None,
                     "paper": paper, "first_day": min(days).isoformat() if days else None,
                     "paper_trades": sum(1 for x in chosen if x[3]),
                     "totals": totals(bot), "closed_by_owner": totals(owner), "by_strategy": strategies,
                     "trades": trades}

    # ---- the Structural Trade Planner tab (read only) --------------------------------------------------------------

    def stp(self, path: str, query: str) -> tuple[int, Any, str]:
        """(status, JSON data or bytes, content type) for GET /api/stp/<name>. Never raises."""
        from dashboard import stp
        name = path[len("/api/stp/"):]
        try:
            if name.startswith("lib/"):
                f = stp.STATIC.get(name[4:])            # a fixed list of file names: nothing else is served
                if f is None:
                    return 404, {"ok": False}, "application/json"
                return 200, f.read_bytes(), ("text/css; charset=utf-8" if f.suffix == ".css"
                                             else "application/javascript; charset=utf-8")
            if not getattr(getattr(self.s, "switches", None), "planner_observe", False):
                # as the panel (owner's R3): nothing of the planner while PLANNER_OBSERVE is off
                return 404, {"ok": False, "error": "the Structural Trade Planner is off (PLANNER_OBSERVE)"}, "application/json"
            if name == "overview":
                return 200, stp.overview(self.s, self.now()), "application/json"
            if name == "evaluation":
                return 200, stp.evaluation(self.s, self.now()), "application/json"
            if name == "candles":
                code, data = stp.candles(self.s, query, self.now())
            elif name == "history":
                code, data = stp.history(self.s, query)
            elif name == "recommendation":
                code, data = stp.recommendation(self.s, query, self.now())
            else:
                return 404, {"ok": False}, "application/json"
            return code, data, "application/json"
        except Exception as e:                          # noqa: BLE001  the STP tab never breaks the dashboard
            log.warning("Dashboard STP %s failed: %s", name, type(e).__name__)
            return 500, {"ok": False, "error": f"the planner's data could not be read ({type(e).__name__})"}, "application/json"

    # ---- the Market assessment tab (read only) ----------------------------------------------------------------

    def assessment(self, path: str) -> tuple[int, Any, str]:
        """(status, JSON data or bytes, content type) for GET /api/assessment/<name>. Never raises."""
        from dashboard import assessment
        name = path[len("/api/assessment/"):]
        try:
            if name.startswith("lib/"):
                f = assessment.STATIC.get(name[4:])     # a fixed list of file names: nothing else is served
                if f is None:
                    return 404, {"ok": False}, "application/json"
                return 200, f.read_bytes(), ("text/css; charset=utf-8" if f.suffix == ".css"
                                             else "application/javascript; charset=utf-8")
            if name == "overview":
                return 200, assessment.overview(self.s, self.now()), "application/json"
            if name == "pma":
                return 200, assessment.pma_only(self.s, self.now()), "application/json"
            return 404, {"ok": False}, "application/json"
        except Exception as e:                          # noqa: BLE001  the tab never breaks the dashboard
            log.warning("Dashboard assessment %s failed: %s", name, type(e).__name__)
            return 500, {"ok": False, "error": f"the market assessment could not be read ({type(e).__name__})"}, \
                "application/json"

    # ---- the pause switch -------------------------------------------------------------------------------

    def pause(self, session: dict, headers: Any, body: dict) -> tuple[int, dict]:
        if headers.get("X-CSRF-Token") != session.get("csrf"):
            return 403, {"ok": False, "error": "missing or wrong csrf token"}
        origin = headers.get("Origin")
        if origin and origin.split("://", 1)[-1] != headers.get("Host", ""):
            return 403, {"ok": False, "error": "another site may not press the switch"}
        if not isinstance(body.get("paused"), bool):
            return 400, {"ok": False, "error": "paused must be true or false"}
        want = body["paused"]
        f = Path(self.s.trading.pause_file)
        was = f.exists()
        if want != was:
            if want:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(f"paused from the dashboard at {self.now().strftime('%Y-%m-%dT%H:%M:%SZ')}\n")
            else:
                f.unlink()
            self._record(want)
        return 200, {"ok": True, "paused": want}

    def _record(self, paused: bool) -> None:
        from records.book import Book
        try:
            trading_on = bool(json.loads(self.status_file().read_text()).get("trading_on"))
        except (FileNotFoundError, ValueError):
            trading_on = False
        Book(self.s, paper=not trading_on).decision("pause switch", self.now(), paused=paused, by="the dashboard")
        text = ("AutoBot: new trades PAUSED from the dashboard. Open trades are still managed." if paused
                else "AutoBot: new trades RESUMED from the dashboard.")
        log.info(text)
        self.alerts.info(text)


def handler_for(app: Dashboard):
    class Handler(BaseHTTPRequestHandler):
        server_version = "AutoBotDashboard"

        def log_message(self, fmt, *args):              # no request lines in the log (no secrets either way)
            pass

        def _send(self, code: int, data: dict | None = None, cookie: str | None = None) -> None:
            body = b"" if data is None else json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 10_000:
                return {}
            try:
                data = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return {}
            return data if isinstance(data, dict) else {}

        def do_GET(self):
            sess = app.session(self.headers.get("Cookie"))
            if self.path == "/auth-check":
                return self._send(200 if sess else 401)
            if self.path == "/api/status":
                return self._send(200, app.status(sess)) if sess else self._send(401, {"ok": False})
            path, _, query = self.path.partition("?")
            if path.startswith("/api/stp/"):
                if not sess:
                    return self._send(401, {"ok": False})
                code, data, ctype = app.stp(path, query)
                if isinstance(data, bytes):
                    return self._send_bytes(code, data, ctype)
                return self._send(code, data)
            if path.startswith("/api/assessment/"):
                if not sess:
                    return self._send(401, {"ok": False})
                code, data, ctype = app.assessment(path)
                if isinstance(data, bytes):
                    return self._send_bytes(code, data, ctype)
                return self._send(code, data)
            if path == "/api/history":
                if not sess:
                    return self._send(401, {"ok": False})
                code, data = app.history(query)
                return self._send(code, data)
            return self._send(404, {"ok": False})

        def do_POST(self):
            if self.path == "/auth":
                code, data, cookie = app.login(str(self._body().get("password", "")))
                return self._send(code, data, cookie)
            if self.path == "/logout":
                return self._send(200, {"ok": True}, clear_cookie_header())
            sess = app.session(self.headers.get("Cookie"))
            if self.path == "/api/pause":
                if not sess:
                    return self._send(401, {"ok": False})
                code, data = app.pause(sess, self.headers, self._body())
                return self._send(code, data)
            return self._send(404, {"ok": False})

    return Handler


def serve(settings: Any = None, secrets: Any = None, alerts: Any = None) -> ThreadingHTTPServer:
    """The server, listening on 127.0.0.1:dashboard.port (not yet serving)."""
    from alerts.telegram import Alerts
    from config.settings_loader import load_or_exit
    settings = settings or load_or_exit().pairs_on()[0]
    secrets = secrets or load_secrets()
    alerts = alerts if alerts is not None else Alerts.from_env(settings)
    return ThreadingHTTPServer((HOST, settings.dashboard.port), handler_for(Dashboard(settings, secrets, alerts)))


def main() -> int:
    from dashboard.auth import DashboardNotSetUp
    from housekeeping.logs import setup_logging
    from config.settings_loader import load_or_exit
    settings = load_or_exit().pairs_on()[0]
    setup_logging(settings.housekeeping, "dashboard")
    try:
        server = serve(settings)
    except DashboardNotSetUp as e:
        log.error("%s", e)
        print(f"AutoBot dashboard cannot start: {e}", file=sys.stderr)
        return 78                                       # systemd: do not restart (RestartPreventExitStatus)
    log.info("Dashboard data service listening on %s:%d (nginx is the way in).", HOST, settings.dashboard.port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
