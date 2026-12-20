"""Synthetic checks of the frozen v2 scorer's code paths (no real reference, no real measure)."""
import io
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import htf_prereg_v2 as P  # noqa: E402
import htf_validation as V  # noqa: E402
import adapters as A  # noqa: E402

UTC = timezone.utc
T = lambda *a: datetime(*a, tzinfo=UTC)  # noqa: E731


def _zip(tmp, members):
    p = tmp / "a.zip"
    with zipfile.ZipFile(p, "w") as z:
        for k, v in members.items():
            z.writestr(k, v)
    return p


def test_archive_selects_structural_input_files_only(tmp_path):
    p = _zip(tmp_path, {"x/input/development_h4.csv": "end\n", "x/input/development_reference.csv": "a\n",
                        "x/input/later_expected_bars.csv": "a\n", "x/output/trade_replay_pnl.csv": "a\n",
                        "x/input/management_results.csv": "a\n", "x/README.md": "a"})
    used, skipped = P.load_archive(p)
    assert set(used) == {"development_h4.csv", "development_reference.csv", "later_expected_bars.csv"}
    assert set(skipped) == {"x/output/trade_replay_pnl.csv", "x/input/management_results.csv", "x/README.md"}


def test_daily_turns_origin_from_h4_bar():
    used = {"development_h4.csv": b"end,open,high,low,close,bars\n2025-01-02 04:00:00+00:00,1,3,0.5,2,48\n",
            "development_reference.csv": b"direction,start_h4_end_utc,end_h4_end_utc\n"
                                         b"UP,2025-01-02 04:00:00+00:00,2025-02-01 00:00:00+00:00\n"}
    t = P.daily_turns(used)
    assert t[0]["direction"] == "up" and t[0]["origin"] == Decimal("0.5") and t[0]["turn"] == T(2025, 1, 2, 4)


def test_alternation_keeps_more_extreme_earlier_on_tie():
    class S:
        def __init__(self, k, p):
            self.kind, self.price = k, p
    xs = [S("high", 5), S("high", 7), S("low", 3), S("low", 3), S("high", 6)]
    out = P.alternate_swings(xs)
    assert [(x.kind, x.price) for x in out] == [("high", 7), ("low", 3), ("high", 6)] and out[1] is xs[2]


def test_score_and_pass_rule_paths():
    s = A.settings()
    mins = V.Minutes(s)
    turns = [dict(turn=T(2025, 6, 2, 12), direction="up", origin=Decimal(100), ref_end=None),
             dict(turn=T(2025, 6, 16, 12), direction="down", origin=Decimal(200), ref_end=None)]
    fast, slow = V.Timeline(), V.Timeline()
    fast.put(T(2025, 6, 4), "up", Decimal(150))
    fast.put(T(2025, 6, 18), "down", Decimal(180))
    slow.put(T(2025, 6, 10), "up", Decimal(170))
    slow.put(T(2025, 6, 12), "down", Decimal(160))           # a false change (up leg in force, not held)
    slow.put(T(2025, 6, 13), "up", Decimal(165))
    a = P.score(fast, turns, T(2025, 6, 1), T(2025, 6, 30), mins, Decimal(1))
    b = P.score(slow, turns, T(2025, 6, 1), T(2025, 6, 30), mins, Decimal(1))
    assert a["recognised"] == 2 and a["false_changes"] == 0 and a["per_turn"][0]["delay_pips"] == 50.0
    assert b["false_changes"] == 1 and b["missed"] == 1
    assert a["per_turn"][1]["censored"] is True
    assert P.dominates(a, b)["passes"] is True and P.dominates(b, a)["passes"] is False
