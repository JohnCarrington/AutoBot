"""What the broker says about each of the 28 pairs, checked and kept in one file, the pair registry
(settings [collection] registry). Nothing about a pair is assumed: the epic is the one DFB currency market the broker's
search returns for it, and its pip, price scale, smallest stake, smallest stop, margin and currency come from the market's own
details. A pair whose details are missing, or do not agree with each other, is written with its problems and is never collected
or traded (multi-currency specification, sections 3.1 and 9).

Run by the owner:   .venv/bin/python -m ig.instruments [PAIR ...]      (all 28 if none is named)
One search and one market-details call per pair, spaced to stay under the broker's 30 requests a minute; no prices are asked
for, no order is possible from here. It logs in and out as ig.find_market does."""
from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from config.pairs import MAJOR_PAIRS, Pair, normal_pip
from housekeeping.files import safe_write

UTC = timezone.utc
SPACING_SECONDS = 2.5
REAL_PRICES = {"JPY": (Decimal(20), Decimal(500)), "": (Decimal("0.2"), Decimal(5))}     # which price scale can be meant
DFB = "DFB"


def _dec(x: Any) -> Decimal | None:
    try:
        d = Decimal(str(x))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


@dataclass(frozen=True)
class Instrument:
    """One pair as the broker described it. Decimals are kept as text in the file."""
    pair: str
    epic: str = ""
    name: str = ""
    expiry: str = ""
    kind: str = ""
    pip_size: str = ""
    price_scale: int = 0
    currency: str = ""                      # what a stake is in (GBP for a spread bet)
    min_stake: str = ""                     # per point
    stake_step: str = ""                    # per point; empty: the broker does not say, the smallest stake is used as the step
    min_stop: str = ""
    min_stop_unit: str = ""                 # POINTS or PERCENTAGE
    margin_fraction: str = ""               # of the exposure
    streaming: bool = False
    status: str = ""
    checked_utc: str = ""
    problems: tuple = field(default_factory=tuple)

    @property
    def usable(self) -> bool:
        return not self.problems and bool(self.epic)

    def as_pair(self) -> Pair:
        if not self.usable:
            raise ValueError(f"{self.pair}: {'; '.join(self.problems) or 'not confirmed by the broker'}")
        return Pair(self.pair, self.epic, Decimal(self.pip_size), self.price_scale, observe_only=True)

    @property
    def points_per_pip(self) -> Decimal:
        return Decimal(self.pip_size) * self.price_scale

    def min_stop_points(self, price: Decimal) -> Decimal | None:
        v = _dec(self.min_stop)
        if v is None or self.min_stop_unit not in ("POINTS", "PERCENTAGE"):
            return None
        return v if self.min_stop_unit == "POINTS" else Decimal(price) * v / 100


def pick(pair: str, found: list) -> tuple[Any | None, str]:
    """The one daily-funded-bet currency market of this pair among the search results."""
    want = (f"{pair[:3]}/{pair[3:]}", pair)
    got = [m for m in found if m.instrument_type == "CURRENCIES" and m.expiry == DFB
           and any(re.match(rf"{re.escape(w)}(?![A-Z])", m.name.upper()) for w in want)]
    exact = [m for m in got if m.name.upper() in want]
    got = exact or got
    epics = {m.epic for m in got}
    if len(epics) != 1:
        return None, (f"the broker's search has no {want[0]} DFB currency market" if not epics else
                      f"the broker's search has {len(epics)} different {want[0]} DFB markets: {', '.join(sorted(epics))}")
    return got[0], ""


def read(pair: str, epic: str, body: dict, now: datetime) -> Instrument:
    """The broker's market details of one epic, checked."""
    i, r, snap = (body.get(k) or {} for k in ("instrument", "dealingRules", "snapshot"))
    bad: list[str] = []
    if i.get("epic") != epic:
        bad.append(f"the details are of {i.get('epic')!r}, not {epic!r}")
    if i.get("type") != "CURRENCIES":
        bad.append(f"it is a {i.get('type')!r} market, not CURRENCIES")
    if i.get("expiry") != DFB:
        bad.append(f"its expiry is {i.get('expiry')!r}, not {DFB}")
    pip = normal_pip(pair)
    said = re.match(r"\s*([0-9.]+)", str(i.get("onePipMeans") or ""))
    if said is None or _dec(said[1]) != pip:
        bad.append(f"the broker says one pip is {i.get('onePipMeans')!r}; expected {pip}")
    scale, price = int(1 / pip), _dec(snap.get("bid"))
    lo, hi = REAL_PRICES["JPY" if pair.endswith("JPY") else ""]
    if price is None:
        bad.append("no price in the details: the price scale cannot be checked")
    elif not lo <= price / scale <= hi:
        bad.append(f"its price {price} is not {pair[:3]}/{pair[3:]} x {scale}: price scale unknown")
    money = [c for c in i.get("currencies") or [] if c.get("isDefault")] or (i.get("currencies") or [])[:1]
    code = str(money[0].get("code", "")) if money else ""
    if not code:
        bad.append("the stake's currency is not given")
    rule = lambda k: (r.get(k) or {})                                                       # noqa: E731
    stake, stop = _dec(rule("minDealSize").get("value")), _dec(rule("minNormalStopOrLimitDistance").get("value"))
    unit = str(rule("minNormalStopOrLimitDistance").get("unit") or "")
    if stake is None or stake <= 0:
        bad.append("the smallest stake is not given")
    if stop is None or stop < 0 or unit not in ("POINTS", "PERCENTAGE"):
        bad.append("the smallest stop distance is not given")
    margin = _dec(i.get("marginFactor"))
    if margin is None or margin <= 0 or i.get("marginFactorUnit") != "PERCENTAGE":
        bad.append("the margin rate is not given")
    if i.get("stopsLimitsAllowed") is False or i.get("forceOpenAllowed") is False:
        bad.append("stops or force open are not allowed on it")
    if not i.get("streamingPricesAvailable"):
        bad.append("no streaming prices")
    t = lambda d: "" if d is None else format(d, "f")                                       # noqa: E731
    return Instrument(pair, epic, str(i.get("name") or ""), str(i.get("expiry") or ""), str(i.get("type") or ""), str(pip),
                      scale, code, t(stake), "", t(stop), unit, t(None if margin is None else margin / 100),
                      bool(i.get("streamingPricesAvailable")), str(snap.get("marketStatus") or ""),
                      now.strftime("%Y-%m-%dT%H:%M:%SZ"), tuple(bad))


def discover(client: Any, pairs: tuple = MAJOR_PAIRS, *, now: Callable[[], datetime] = lambda: datetime.now(UTC),
             sleep: Callable[[float], None] = time.sleep) -> list[Instrument]:
    from ig.markets import search_markets
    out = []
    for k, pair in enumerate(pairs):
        if k:
            sleep(SPACING_SECONDS)
        m, why = pick(pair, search_markets(client, f"{pair[:3]}/{pair[3:]}"))
        if m is None:
            out.append(Instrument(pair, checked_utc=now().strftime("%Y-%m-%dT%H:%M:%SZ"), problems=(why,)))
            continue
        sleep(SPACING_SECONDS)
        r = client.request("GET", f"/markets/{quote(m.epic)}", "3", what="reading a market's details")
        out.append(read(pair, m.epic, r.json() or {}, now()))
    epics = [i.epic for i in out if i.epic]
    return [i if epics.count(i.epic) < 2 else
            Instrument(**{**asdict(i), "problems": (*i.problems, "another pair has the same epic")}) for i in out]


def save(path: Path, found: list[Instrument]) -> None:
    """Pairs looked up now replace their older answers; the others stay as they are."""
    have = {i.pair: i for i in load(path).values()} | {i.pair: i for i in found}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [asdict(have[p]) for p in sorted(have)]
    safe_write(path, (json.dumps({"schema": 1, "pairs": rows}, indent=1) + "\n").encode())


def load(path: Path) -> dict[str, Instrument]:
    """Every pair in the registry file, usable or not. No file: none. A damaged file is an error, never a guess."""
    path = Path(path)
    if not path.exists():
        return {}
    d = json.loads(path.read_text())
    if d.get("schema") != 1:
        raise ValueError(f"{path}: schema {d.get('schema')!r} is not known")
    return {r["pair"]: Instrument(**{**r, "problems": tuple(r["problems"])}) for r in d["pairs"]}


def main(argv: list[str]) -> int:
    from config.settings_loader import load_or_exit
    from ig.check import _never_wait, _report_calls
    from ig.client import IGClient
    from ig.errors import IGLoginFailure, stop_bot
    from ig.secrets import ENV_PATH, load_credentials
    pairs = tuple(a.upper() for a in argv) or MAJOR_PAIRS
    if unknown := [p for p in pairs if p not in MAJOR_PAIRS]:
        print(f"Not one of the 28 pairs: {', '.join(unknown)}")
        return 2
    settings = load_or_exit()
    creds = load_credentials(ENV_PATH)
    client = IGClient(settings.ig, creds, retries=False, sleep=_never_wait)
    try:
        client.login()
        client.choose_account(client.list_accounts())
        found = discover(client, pairs)
    except IGLoginFailure as failure:
        stop_bot(failure)
    finally:
        client.logout()
        _report_calls(client, print)
    save(Path(settings.collection.registry), found)
    for i in found:
        print(f"  {i.pair}  {i.epic or '-':<28} {'confirmed' if i.usable else 'NOT USED: ' + '; '.join(i.problems)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
