from datetime import datetime, timedelta, timezone
from stp.approach_history import ApproachHistory, recover_approach

T = datetime(2025, 12, 9, 15, tzinfo=timezone.utc)


def test_prepublication_falling_and_rising_approach():
    h = ApproachHistory(3)
    h.record(T, "110.1")
    h.record(T + timedelta(minutes=5), "104")
    assert h.evidence(100, 107, T + timedelta(minutes=5))["direction"] == "falling"
    h.record(T + timedelta(minutes=6), "96.9")
    h.record(T + timedelta(minutes=7), "101")
    assert h.evidence(100, 107, T + timedelta(minutes=7))["direction"] == "rising"


def test_unknown_exact_margin_stale_and_out_of_order():
    h = ApproachHistory(3)
    h.record(T, "110")
    h.record(T + timedelta(minutes=1), "103")
    assert h.evidence(100, 107, T + timedelta(minutes=1)) is None
    h.record(T + timedelta(minutes=2), "111")
    h.record(T + timedelta(minutes=63), "103")
    assert h.evidence(100, 107, T + timedelta(minutes=63)) is None
    h.record(T + timedelta(minutes=62), "96")
    assert h.evidence(100, 107, T + timedelta(minutes=63)) is None
    assert h.evidence(100, 107, T + timedelta(minutes=64)) is None


def test_evidence_only_overrides_unknown_and_zone_is_exact():
    h = ApproachHistory(3)
    h.record(T, "111")
    at = T + timedelta(minutes=1)
    h.record(at, "103")
    assert recover_approach("rising", h, 100, 107, at) == ("rising", None)
    assert recover_approach("falling", h, 100, 107, at) == ("falling", None)
    direction, witness = recover_approach("undetermined", h, 100, 107, at)
    assert direction == "falling" and witness["tick_utc"] == T.isoformat()
    assert recover_approach("undetermined", h, 100, 110, at) == ("undetermined", None)
    assert recover_approach("undetermined", None, 100, 107, at) == ("undetermined", None)
