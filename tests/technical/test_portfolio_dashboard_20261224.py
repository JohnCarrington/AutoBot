"""The Market assessment tab's part for the other pairs and the portfolio profile (multi-currency specification section 9)."""
import json
from datetime import timedelta
from types import SimpleNamespace as N

from dashboard import assessment
from tests.technical.portfolio_kit import MON, Desk


def test_it_shows_positions_room_and_refusals_and_says_when_there_is_nothing(tmp_path):
    s = N(dashboard=N(status_folder=tmp_path))
    assert assessment.portfolio(s, MON)["available"] is False
    d = Desk().turn().hour().quote()
    d.pairs["GBPUSD"].close(12700)
    d.turn().hour().quote()
    t = d.pairs["GBPUSD"].t
    (tmp_path / "portfolio.json").write_text(json.dumps(d.rt.view(t)))
    got = assessment.portfolio(s, t + timedelta(minutes=3))["data"]
    p = got["profile"]
    assert got["collection"] is None and p["age_minutes"] == 3 and p["mode"] == "REPLAY"
    assert p["positions"][0]["stop"] == "12659.0" and p["reserved"][0]["state"] == "open" and p["refused"][0]["reasons"][0].startswith("PAIR_OWNED")
    assert set(p["currencies"]) == {"GBP", "USD"} and p["currencies"]["GBP"]["exposure_gbp"] == p["reserved"][0]["exposure_gbp"]


def test_a_file_that_is_not_one_is_not_shown(tmp_path):
    (tmp_path / "collection.json").write_text("[1]")
    (tmp_path / "portfolio.json").write_text("{")
    assert assessment.portfolio(N(dashboard=N(status_folder=tmp_path)), MON)["available"] is False
