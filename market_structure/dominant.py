"""Which way the market is dominated, and which strategy may own a plan (specification v1.15 sections 4.1, 5.5; P1).

Weekly is the parent. While its own protection holds, a Daily direction the other way is a correction or a developing
change, never a new parent. With only one of the two directional, that one is used at its own scale. With neither,
nothing is guessed. The 4-hour and hourly movements are described inside the result; they do not change it."""
from __future__ import annotations

UP, DOWN = "up", "down"
FIRST, REVERSAL, UNOWNED = "first direction", "reversal", "unowned"


def dominant(weekly: str | None, daily: str | None) -> dict:
    w, d = (x if x in (UP, DOWN) else None for x in (weekly, daily))
    if w is not None:
        rel = ("no Daily direction" if d is None else "Daily agrees" if d == w else
               "Daily opposes: a correction or developing change inside the Weekly direction")
        return {"direction": w, "scale": "1w", "weekly": w, "daily": d, "why": f"Weekly {w}, protection intact; {rel}"}
    if d is not None:
        return {"direction": d, "scale": "1d", "weekly": None, "daily": d, "why": f"Daily {d}; Weekly has no direction"}
    return {"direction": None, "scale": None, "weekly": None, "daily": None, "why": "neither Weekly nor Daily is directional"}


def role(direction: str | None, trade: str) -> str:
    """The owner of a plan that trades `trade` (BUY/SELL): the first direction, the reversal, or nobody."""
    if direction not in (UP, DOWN):
        return UNOWNED
    return FIRST if (trade.upper() == "BUY") == (direction == UP) else REVERSAL
