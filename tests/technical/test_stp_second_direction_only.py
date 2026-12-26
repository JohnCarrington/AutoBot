"""Acceptance of second-direction ownership, not a modification of exits."""
from datetime import datetime, timezone
from types import SimpleNamespace
from market_structure.dominant import FIRST, REVERSAL, role
from trading.stp_zone_entry import ZoneEntry

def test_only_the_shared_reversal_is_eligible_even_when_raw_label_disagrees():
    notes = []
    shim = SimpleNamespace(_note=lambda *a: notes.append(a))
    live = [{"id": x} for x in ("buy", "sell", "unknown", "missing")]
    opps = {
      "buy": {"shared_role": role("up", "BUY"), "opportunity": "countertrend reversal"},
      "sell": {"shared_role": role("up", "SELL"), "opportunity": "trend continuation"},
      "unknown": {"shared_role": role(None, "SELL"), "opportunity": "countertrend reversal"}
    }
    assert opps["buy"]["shared_role"] == FIRST and opps["sell"]["shared_role"] == REVERSAL
    assert ZoneEntry._first_direction(shim, live, opps, datetime.now(timezone.utc)) == [live[1]]
    assert [a[0] for a in notes] == ["buy", "unknown", "missing"]

def test_second_direction_is_buy_when_shared_parent_is_down():
    shim = SimpleNamespace(_note=lambda *a: None)
    live = [{"id": "buy"}, {"id": "sell"}]
    opps = {"buy": {"shared_role": role("down", "BUY")},
            "sell": {"shared_role": role("down", "SELL")}}
    assert ZoneEntry._first_direction(shim, live, opps, datetime.now(timezone.utc)) == [live[0]]
