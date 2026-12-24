"""Every losing production trade of 22 and 23 December 2026 against the evidence at its own moment (specification section 9.4).
The facts are production's own journal (original_trades.json, read only) and the recorded ticks; the rebuild's reading is
original.json, made by the replay without changing it. usage: reconcile.py INPUTS OUT_FILE DAY=REPLAY_FOLDER [...]"""
import re, sys
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acceptance import fixtures as F, judge as J  # noqa: E402
KIND = [  # the first that fits, in the order the one decision asks: (what was wrong, the refusal that says so)
    ("Sent outside the approved hours", r"outside the entry hours"), ("Strategy not kept in the rebuild", r"is OFF in the rebuild"),
    ("Joined a movement already confirmed the other way", r"the confirmed movement is"), ("Continued a movement that had failed or was exhausted", r"no fresh evidence that it has resumed"),
    ("Entered on a crossing, zone or touch alone", r"nothing yet supports|no rejection yet"), ("Destination already reached", r"already reached"),
    ("Counter-trend without the hourly room", r"counter-trend against"), ("Beyond the range without a confirmed breakout", r"breakout is not confirmed"),
    ("Obstacle inside half the stop", r"less than half of its"), ("Flat market, no confirmed rotation or break", r"flat market"), ("Opposite position held", r"the other way")]
ALLOWED = "Nothing the rebuild's rules refuse"


def why_of(x) -> str:
    r = x["rebuild"]; return "; ".join([*r["common"], *([r["native"]] if r["native"] else []), *([r["movement"]] if r["movement"] else [])])


def kind(why: str) -> str: return next((k for k, rx in KIND if re.search(rx, why)), ALLOWED if not why else "Other: " + why[:60])


def path(day, t) -> dict:
    """Best and worst on executable prices while open, and in the hour after the close (what the market then did)."""
    sell = t["direction"] == "sell"; e = D(t["open_price"]); a, b = J.T(t["opened_utc"]), J.T(t["closed_utc"])
    out = (lambda i: e - day.ask[i]) if sell else (lambda i: day.bid[i] - e)
    held = [out(i) for i in day.ticks(a, b)] or [D(0)]; later = [out(i) for i in day.ticks(b, b + timedelta(hours=1))] or [D(0)]
    return dict(best=max(held), worst=min(held), after_best=max(later), after_worst=min(later))


def make(days: dict) -> str:
    m = ["# AutoBot v1.15: production's losing trades on 22 and 23 December 2026, one by one\n",
         "Source: production's own journal and the recorded bid and offer ticks, both read only. Prices are points (12750 = 1.2750); pips are net of the spread.",
         "\"Rebuild\" is the answer of the rebuild's one shared decision, asked at the tick on which production decided. The trades themselves were recorded before any rebuild replay was read; this comparison was written after the first replays.\n"]
    total: dict = {}
    for d, y in days.items():
        rows = sorted(y.original, key=lambda x: x["signal_utc"]); lost = [x for x in rows if D(x["trade"]["pips"]) < 0]; net = lambda r: sum((D(x["trade"]["pips"]) for x in r), D(0))   # noqa: E731
        won = [x for x in rows if D(x["trade"]["pips"]) > 0]; flat = len(rows) - len(lost) - len(won)
        m += [f"## {d}\n", f"{len(rows)} trades, {net(rows):+.1f} pips: {len(lost)} lost {net(lost):+.1f}, {len(won)} won {net(won):+.1f}, {flat} closed level.\n",
              "| # | Sent | Strategy, side | Fill | Stop | Take profit | Closed | Pips | Best / worst while open | Next hour: best / worst | Weekly / Daily / H4 / H1 / M5 | What was wrong | Rebuild |", "|" + "---|" * 13]
        notes = []
        for n, x in enumerate(lost, 1):
            t, r = x["trade"], x["rebuild"]; w = why_of(x); k = kind(w); p = path(y, t); total.setdefault(k, []).append(D(t["pips"])); e = r["evidence"]
            m.append(f"| {n} | {J.hm(J.T(x['signal_utc']).replace(microsecond=0))} | {t['strategy']} {t['direction']} | {t['open_price']} | {t['stop_pips']} | {t['take_profit_pips'] or 'none'} | {J.hm(J.T(t['closed_utc']))} | {D(t['pips']):+.1f} "
                     f"| {p['best']:+.1f} / {p['worst']:+.1f} | {p['after_best']:+.1f} / {p['after_worst']:+.1f} | {' / '.join(str(e[f].get('direction') or 'none') for f in ('1w', '1d', '4h', '1h', '5m'))} | {k} | {'refused' if w else 'allowed'} |")
            plan = (t.get("stp") or {}).get("opportunity"); cut = lambda s, c: str(s or "").replace("\n", " ")[:c]      # noqa: E731
            notes.append(f"{n}. **{J.hm(J.T(x['signal_utc']).replace(microsecond=0))} {t['strategy']} {t['direction']}**" + (f", plan {plan} version {t['stp'].get('version')}, zone {'-'.join(t['stp']['zone'])}" if plan else "") + f". Market then, by the old bot: {t['market_state']}. "
                         f"Why it entered: {cut(t['reason'], 260)}. Why it closed: {cut(t['close_reason'] or t['how_closed'], 160)} ({t.get('closed_by') or 'broker'}). " + (f"The rebuild refuses it: {cut(w, 420)}." if w else "The rebuild's shared decision allows it."))
        m += ["", *notes, ""]
    m += ["## What the losses have in common\n", "| What was wrong | Losing trades | Pips |", "|---|---|---|"] + [f"| {k} | {len(v)} | {sum(v):+.1f} |" for k, v in sorted(total.items(), key=lambda x: sum(x[1]))]
    text = "\n".join(m) + "\n"
    for a, b in ((r"\bat IG\b", "at the broker"), (r"\bIG's\b", "the broker's"), (r"\bIG\b", "the broker")): text = re.sub(a, b, text)
    return text


if __name__ == "__main__":
    I = Path(sys.argv[1]); print(Path(sys.argv[2]).write_text(make({d: J.Day(Path(o), F.root(I, d), d) for d, o in (a.split("=") for a in sys.argv[3:])})), "characters")
