"""The portfolio profiles (multi-currency specification section 10): one typed, frozen file per experiment, never .env.

A file in config/profiles/ gives only what differs from base.toml, which has every key. Every key is checked, an unknown or a
missing one is an error, and the resolved profile has a hash that goes with every result. The only mode is REPLAY: nothing in
the live service loads a profile, and one that asks for another mode is refused."""
from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from config.pairs import CURRENCIES, MAJOR_PAIRS

FOLDER = Path(__file__).parent / "profiles"
MODELS = ("long", "intraday", "range")
NEWS = ("FLATTEN_RELEVANT", "HOLD")


class BadProfile(ValueError):
    pass


def _num(lo: str, hi: str):
    def f(v: Any) -> Decimal:
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            raise ValueError(f"must be a number, got {v!r}")
        d = Decimal(str(v))
        if not Decimal(lo) <= d <= Decimal(hi):
            raise ValueError(f"must be between {lo} and {hi}, got {v}")
        return d
    return f


def _int(lo: int, hi: int):
    def f(v: Any) -> int:
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f"must be a whole number from {lo} to {hi}, got {v!r}")
        return v
    return f


def _bool(v: Any) -> bool:
    if not isinstance(v, bool):
        raise ValueError(f"must be true or false, got {v!r}")
    return v


def _in(*ok: Any):
    def f(v: Any) -> Any:
        if v not in ok:
            raise ValueError(f"must be one of {ok}, got {v!r}")
        return v
    return f


def _list(ok: tuple):
    def f(v: Any) -> tuple:
        if not isinstance(v, list) or not v or any(x not in ok for x in v) or len(set(v)) != len(v):
            raise ValueError(f"must be a list, each once, out of {ok}, got {v!r}")
        return tuple(v)
    return f


def _clock(v: Any) -> time:
    return time.fromisoformat(v)


KEYS: dict[str, dict[str, Any]] = {
    "": {"profile": str, "mode": _in("REPLAY"), "models": _list(MODELS), "execution_allowlist": _list(MAJOR_PAIRS),
         "observation_currencies": _list(CURRENCIES)},
    # The recovered numbers of the campaign (24, 2, 15, 400, 2, 0.5) are frozen in market_structure/channel.py; they are named
    # here only so that a profile that claims others is refused.
    "campaign": {"h1_channel_bars": _in(24), "slow_distance_multiplier": _in(2), "slow_distance_min_pips": _in(15),
                 "slow_distance_max_pips": _in(400), "confirm_closes": _in(2), "retreat_fraction": _in(0.5),
                 "early_route": _in("off", "usd", "strength"), "cross_all": _bool, "protection_buffer_pips": _num("0", "20"),
                 "hold_overnight": _bool, "hold_weekend": _bool, "news_policy": _in(*NEWS), "weekly_opposition_allowed": _in(False),
                 "known_room_min_rr": _num("0", "10")},
    "intraday": {"triggers": _list(("ema pullback", "slow grind")), "confirmed_movement_only": _bool, "movement_exit": _bool,
                 "h1_strength": _bool, "known_room_min_rr": _num("0", "10")},
    "strength": {"rank": _bool, "daily_observations": _in(5), "h4_observations": _in(6), "h1_observations": _in(6),
                 "weight_history": _in(60), "top_bottom_rank": _in(3), "exclude_target_edge": _in(True)},
    "risk": {"start_equity_gbp": _num("100", "10000000"), "per_trade_equity_fraction": _num("0.0001", "0.02"),
             "total_stop_risk_fraction": _num("0.0001", "0.1"), "per_currency_risk_fraction": _num("0.0001", "0.1"),
             "gross_notional_multiple": _num("0.1", "30"), "currency_gross_notional_multiple": _num("0.1", "30"),
             "min_free_margin_fraction": _num("0", "1"), "max_positions": _int(1, 7), "max_positions_per_pair": _in(1),
             "daily_loss_halt_fraction": _num("0.001", "1"), "drawdown_halt_fraction": _num("0.01", "1"),
             "quote_age_max_s": _num("0.1", "3"), "adverse_trigger_slippage_max_pips": _num("0", "2"), "spread_max_pips": _num("0.1", "3"),
             "spread_max_h1_atr_fraction": _num("0.01", "0.10"), "slippage_allowance_pips": _num("0", "10")},
    "session": {"timezone": _in("Europe/London"), "new_trades_from": _clock, "new_trades_until": _clock,
                "friday_before_broker_close_minutes": _int(0, 600), "news_before_minutes": _int(15, 240), "news_after_minutes": _int(30, 240)},
}


@dataclass(frozen=True)
class Profile:
    name: str
    values: Mapping[str, Mapping[str, Any]]
    sha256: str
    file: str = ""

    def __getattr__(self, section: str) -> Any:
        try:
            return _Section(object.__getattribute__(self, "values")[section])
        except KeyError:
            raise AttributeError(section) from None

    @property
    def top(self) -> Any:
        return _Section(self.values[""])


class _Section:
    def __init__(self, d: Mapping[str, Any]):
        self.__dict__["d"] = d

    def __getattr__(self, k: str) -> Any:
        try:
            return self.__dict__["d"][k]
        except KeyError:
            raise AttributeError(k) from None

    def __setattr__(self, k: str, v: Any) -> None:
        raise AttributeError("a profile cannot be changed")


def resolve(name: str, raw: Mapping[str, Any], file: str = "") -> Profile:
    out: dict[str, Any] = {}
    top = {k: v for k, v in raw.items() if not isinstance(v, dict)}
    parts = {"": top} | {k: v for k, v in raw.items() if isinstance(v, dict)}
    bad = [f"[{x}] is not a section" for x in parts if x not in KEYS]
    for sec, keys in KEYS.items():
        got = parts.get(sec, {})
        bad += [f"{sec}.{k}: unknown" for k in got if k not in keys]
        done = {}
        for k, check in keys.items():
            if k not in got:
                bad.append(f"{sec}.{k}: missing")
                continue
            try:
                done[k] = check(got[k])
            except (ValueError, ArithmeticError, TypeError) as e:
                bad.append(f"{sec}.{k}: {e}")
        out[sec] = MappingProxyType(done)
    if not bad:
        t, c, r = out[""], out["campaign"], out["risk"]
        if t["profile"] != name:
            bad.append(f"the file is {name}, its profile {t['profile']}")
        if set(t["observation_currencies"]) != set(CURRENCIES) and (out["strength"]["rank"] or c["early_route"] == "strength"):
            bad.append("the currency strength needs all eight currencies observed")
        if c["early_route"] == "usd" and t["execution_allowlist"] != ("GBPUSD",):
            bad.append("the dollar comparison is recovered for GBPUSD only")
        if "range" in t["models"] and t["execution_allowlist"] != ("GBPUSD",):
            bad.append("the range model is validated for GBPUSD only")
        if r["per_trade_equity_fraction"] > r["per_currency_risk_fraction"] or r["per_currency_risk_fraction"] > r["total_stop_risk_fraction"]:
            bad.append("the risk limits must grow from one trade to one currency to all")
    if bad:
        raise BadProfile(f"{name}: " + "; ".join(bad))
    text = json.dumps({s: {k: (sorted(v) if isinstance(v, frozenset) else str(v)) for k, v in d.items()} for s, d in out.items()},
                      sort_keys=True)
    return Profile(name, MappingProxyType(out), hashlib.sha256(text.encode()).hexdigest(), file)


def load(name: str, folder: Path = FOLDER) -> Profile:
    base = tomllib.loads((folder / "base.toml").read_text())
    own = {} if name == "base" else tomllib.loads((folder / f"{name}.toml").read_text())
    raw = {k: (dict(v) if isinstance(v, dict) else v) for k, v in base.items()}
    for k, v in own.items():
        if isinstance(v, dict):
            raw.setdefault(k, {}).update(v)
        else:
            raw[k] = v
    raw["profile"] = own.get("profile", name)
    return resolve(name, raw, str(folder / f"{name}.toml"))


def names(folder: Path = FOLDER) -> list[str]:
    return sorted(p.stem for p in folder.glob("*.toml") if p.stem != "base")
