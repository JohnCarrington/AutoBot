"""Technical tests: every setting loads with the right value, and a missing or
invalid setting stops the bot with a clear message."""

import subprocess
import sys
import tomllib
from datetime import time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from config.switches import SWITCHES
from config.pairs import MAJOR_PAIRS
from config.settings_loader import (
    DEFAULT_PATH,
    SCHEMA,
    SettingsError,
    load_or_exit,
    load_settings,
)

ROOT = Path(__file__).resolve().parents[2]

# The values the owner asked for. If a value in settings.toml changes, this
# table must be changed on purpose too.
EXPECTED = {
    "account": {"account_type": "demo"},
    "prices": {"candle_timeframes": ("tick", "5m", "1h", "4h", "1d", "1w")},
    "trade": {"size_gbp_per_pip": 10},
    "hours": {
        "close_all_trades_at": time(20, 30),
        "hold_overnight": False,
    },
    "news": {
        "big_news_no_new_trades_before_minutes": 15,
        "big_news_no_new_trades_after_minutes": 30,
        "big_news_close_trades_before_minutes": 15,
        "ignore_medium_and_small_news": True,
        "finnhub_url": "https://finnhub.io/api/v1",
        "request_timeout_seconds": 20,
        "refresh_hours": 6,
        "retry_minutes": 60,
        "fetch_days_back": 7,
        "fetch_days_ahead": 14,
        "keep_days": 90,
        "out_of_date_hours": 24,
        "check_minutes": 5,
        "alert_every_hours": 6,
        "folder": Path("/opt/autobot/data/news"),
        "lower_is_better": ("Unemployment Rate", "Jobless Claims", "Claimant Count Change"),
        "country_currencies": {"GB": "GBP", "UK": "GBP", "US": "USD", "EU": "EUR", "EMU": "EUR", "JP": "JPY",
                               "CH": "CHF", "CA": "CAD", "AU": "AUD", "NZ": "NZD"},
        "table_impacts": ("high",),
    },
    "limits": {
        "max_open_trades_per_strategy": 1,
        "bollinger_bounce_extra_opposite_direction_trades": 1,
        "max_open_trades": 7,
    },
    "orders": {"folder": Path("/opt/autobot/data/orders"), "expiry": "DFB", "currency": "GBP",
               "deal_reference_prefix": "ABR", "unclear_checks": 3, "unclear_check_wait_seconds": 2,
               "confirm_attempts": 5, "confirm_wait_seconds": 1, "unresolved_no_record_after_minutes": 30,
               "ig_close_level_checks": 12, "close_retry_seconds": 30,
               "stop_move_attempts": 3},
    "trade_manager": {"folder": Path("/opt/autobot/data/trade_manager")},
    "records": {"folder": Path("/opt/autobot/data/records")},
    "dashboard": {"port": 8766, "session_days": 30, "login_failures_per_minute": 5,
                  "status_folder": Path("/opt/autobot/data/trading"), "status_every_seconds": 5, "status_stale_seconds": 30},
    "trading": {"daily_summary_at": time(20, 35), "pause_file": Path("/opt/autobot/data/control/pause_new_trades")},
    "safety": {"max_total_risk_gbp": 100000, "max_entry_spread_pips": Decimal("3"), "margin_per_trade_gbp": 5000,
               "ig_stop_refusal_reasons": ("ATTACHED_ORDER_LEVEL_ERROR",), "ig_funds_refusal_reasons": ("INSUFFICIENT_FUNDS",),
               "folder": Path("/opt/autobot/data/safety"), "big_friday_move_pips": 80},
    "chart": {"price": "sell"},
    "levels": {
        "line_up_within_pips": 5,
        "turning_levels_lookback_weeks": 2,
        "folder": Path("/opt/autobot/data/levels"),
        "level_decimals": 1,
        "round_number_every_pips": 50,
        "round_numbers_within_pips": 150,
        "sessions_time_zone": "UTC",
        "london_session_from": time(7, 0),
        "london_session_until": time(12, 0),
        "new_york_session_from": time(12, 0),
        "new_york_session_until": time(21, 0),
        "turning_candles_each_side": 3,
        "turning_min_move_pips": 20,
        "turning_move_within_candles": 6,
    },
    "reversal_watch": {
        "times": (time(10), time(11), time(13), time(14), time(16), time(17)),
        "minutes_before": 20,
        "minutes_after": 20,
    },
    "bounce": {
        "pierce_beyond_pips": Decimal("3"),         # owner, 15 November 2026
        "confirmation_within_candles": 3,
        "trail_from_pips": Decimal("12"),
        "trail_candles": 3,
        "near_times": (time(10, 0), time(14, 0), time(16, 0)),
        "near_times_within_minutes": 60,
        # Step 3's Bollinger bounce, restored 6 December 2026 (owner, 11 and 13 November 2026)
        "close_percent_at_opposite_band": 50,
        "break_even_after_pips": Decimal("6"),
        "against_trend_level_within_pips": Decimal("5"),
        "against_trend_max_pips_per_hour": Decimal("5"),
        "against_trend_pace_hours": 2,
    },
    "slow_grind": {"min_pause_candles": 2, "ema_periods": 21, "stop_loss_pips": 15, "take_profit_pips": 20,
                   "lock_from_pips": 15, "lock_at_pips": 10, "week_open_no_new_trades_minutes": 15,
                   "rollover_no_new_trades_from": time(21, 55), "rollover_no_new_trades_until": time(22, 15)},
    "ema_pullback": {
        "setup_expires_after_minutes": 20,
        "entry_beyond_pips": 3,
        "entry_lookback_candles": 5,
        "take_profit_pips": 30,
        "fast_ema_periods": 8, "mid_ema_periods": 13, "slow_ema_periods": 21,
        "hourly_fast_ema_periods": 8, "hourly_mid_ema_periods": 13, "hourly_slow_ema_periods": 20,
        "hourly_slope_candles": 3, "hourly_min_slope_pips_per_hour": Decimal("0.16"),
        "hourly_min_gap_fast_mid_pips": Decimal("0.25"), "hourly_min_gap_mid_slow_pips": Decimal("0.20"),
        "hourly_history_candles": 600,
        "rollover_no_new_trades_from": time(21, 55), "rollover_no_new_trades_until": time(22, 15),
        "intrabar_max_quote_age_seconds": Decimal("3"), "intrabar_max_entry_slippage_pips": Decimal("2"),
    },
    "possible_reversal": {"min_trend_move_pips": 30},
    "breakout": {"trigger_within_candles": 3, "stop_loss_pips": 12, "take_profit_pips": 50},   # stop 12: Step 3
    "structure_watch": {"folder": Path("/opt/autobot/data/structure_watch")},      # owner, 6 December 2026
    "pma_validation": {"unresolved": "admit"},        # owner, 21 December 2026 (RC-5): "Unresolved admits"
    "market_context": {"folder": Path("/opt/autobot/data/market_context")},        # owner, 8 December 2026
    "planner": {"folder": Path("/opt/autobot/data/planner"), "adr_weekdays": 20,         # owner, 17 November 2026
                "h4_swing_candles_each_side": 3, "h4_swing_min_move_pips": 40, "h4_swing_move_within_candles": 6,
                "daily_swing_candles_each_side": 3, "daily_swing_min_move_pips": 110,
                "daily_swing_move_within_candles": 6, "h4_swing_lookback_weeks": 8, "daily_swing_lookback_weeks": 48,
                "historical_daily_swing_lookback_weeks": 156,
                "structure_break_closes": 1, "zone_width_adr_share": Decimal("0.15"), "major_min_families": 3,
                "moderate_min_families": 2, "min_entry_class": "Moderate", "ema_slope_candles": 6,
                "macd_weakening_candles": 3, "no_new_extreme_hourly_candles": 3, "failed_breakout_within_candles": 3,
                "panel_history": 5, "break_beyond_pips": Decimal("3"),
                "min_executable_zone_pips": Decimal("3"),    # owner, 14 December 2026 (OD-Z3)
                "intra_hour_every_minutes": 15, "rollover_warn_after_minutes": 30},   # owner, 18 December 2026
    "stp_projection": {"projected_intermediate_close_share": Decimal("0.3333"),       # owner, 16 December 2026
                       "primary_close_share": Decimal("0.3333"), "tdst_min_reward_to_risk": Decimal("1"),  # (082760d A, H)
                       "tdst_timeframes": ("15m", "1h"), "demark_recent_candles": 9,
                       "demark_timeframes": ("5m", "15m", "30m"), "risk_level_timeframes": ("5m", "15m", "30m", "1h"),
                       "min_stake_gbp_per_pip": Decimal("0.5"), "stake_step_gbp_per_pip": Decimal("0.01")},
    "stp_technical": {"enabled": True, "h1_ema_period": 20, "rsi_periods": 14, "trend_candles": 12,   # issue #3, provisional
                      "avg_range_candles": 14, "stop_buffer_range_share": Decimal("0.3"), "range_lookback_candles": 48,
                      "range_min_tests": 2, "range_max_ema_drift_share": Decimal("0.25"), "min_evidence": 4,
                      "validity_hours": 8},
    # the session strategies (owner, 16 November 2026)
    "pullback_entry": {"wait_candles": 6},
    "stp_authorisation": {"strategies": ("Bollinger bounce", "Bollinger bounce 5m", "level reversal"),
                          "bypass_filters": ("analyser_state", "hourly_context", "rsi_stretch", "counter_trend_tiring",
                                             "one_view")},
    "entry_filters": {"hourly_swing_candles_each_side": 2, "hourly_ema_periods": 50, "hourly_ema_slope_candles": 6,
                      "hourly_context_near_pips": Decimal("5"), "ema8_periods": 8,
                      "ema8_max_distance_pips": Decimal("5"), "rsi_periods": 3, "rsi_sell_below": Decimal("30"),
                      "rsi_buy_above": Decimal("70"), "trend_day_from": time(6, 0), "trend_day_until": time(9, 0),
                      "trend_day_ends_at": time(20, 30)},
    "emerging_ladder": {"first_from_pips": Decimal("10"), "first_stop_pips": Decimal("5"),     # owner, 21 November 2026
                        "second_from_pips": Decimal("15"), "second_stop_pips": Decimal("10")},
    "asian_range_breakout": {"range_from": time(0, 0), "range_until": time(7, 0), "breakout_from": time(7, 0),
                             "breakout_until": time(10, 0), "stop_loss_pips": 12, "trail_from_pips": Decimal("12"),
                             "trail_candles": 3},
    "session_sweep": {"asian_range_from": time(0, 0), "asian_range_until": time(7, 0), "london_range_from": time(7, 0),
                      "london_range_until": time(12, 0), "beyond_pips": Decimal("3"), "confirmation_within_candles": 3,
                      "stop_beyond_furthest_pips": Decimal("1"), "min_stop_pips": 12, "trail_from_pips": Decimal("12"),
                      "trail_candles": 3},
    "new_york_open_reversal": {"move_from": time(7, 0), "move_until": time(13, 30), "min_move_pips": Decimal("30"),
                               "window_from": time(13, 30), "window_until": time(15, 0), "confirmation_within_candles": 3,
                               "no_trade_if_big_news_at": time(13, 30), "stop_loss_pips": 12,
                               "trail_from_pips": Decimal("12"), "trail_candles": 3},
    "trend_day": {"level_above": "R2", "level_below": "S2", "rsi_periods": 14, "rsi_above": 70, "rsi_below": 30,
                  "rsi_history_candles": 1000},
    # LSR and Momentum (owner, 11 December 2026): the research's numbers and the selected UK hours
    "lsr": {"compress_minutes": 30, "compress_range_pips": Decimal("15"), "retreat_pips": Decimal("4"),
            "watch_minutes": 15, "window_coverage_percent": 80, "cooldown_seconds": 1800,
            "entries_from_summer": time(7, 0), "entries_from_winter": time(7, 0),
            "entries_until_summer": time(18, 0), "entries_until_winter": time(18, 0),
            "close_at_summer": time(18, 55), "close_at_winter": time(19, 55), "initial_stop_pips": 18,
            "protect_at_pips": Decimal("20"), "protect_lock_pips": Decimal("10"), "trail_pips": Decimal("35"),
            "broker_min_stop_pips": Decimal("4")},
    "momentum": {"trigger_pips": Decimal("30"), "lookback_minutes": 60, "signal_cooldown_seconds": 60,
                 "session_start_summer": time(5, 0), "session_start_winter": time(5, 0), "opening_lock_minutes": 30,
                 "entries_until_summer": time(18, 0), "entries_until_winter": time(18, 0),
                 "close_at_summer": time(18, 0), "close_at_winter": time(18, 0), "initial_trail_pips": 30,
                 "tight_trail_pips": Decimal("10"), "tighten_at_pips": Decimal("20")},
    "tick_strategies": {"log_folder": Path("/opt/autobot/data/ticks"), "warm_up_hours": 2,
                        "max_gap_seconds": 120, "backstop_min_improvement_pips": Decimal("5"),
                        "backstop_min_seconds": 60},
    "level_reversal": {"level_types": ("S2", "R2", "round_number"), "round_numbers_every_pips": 100, "allowance_pips_r2": 12,
                       "allowance_pips_s2": 12, "allowance_pips_round_number": 5,
                       "stop_beyond_furthest_pips": 6, "take_profit_pips": 20},
    "range_trade": {"close_percent_at_opposite_band": 100, "rejection_candle_within_candles": 1,
                    "trigger_within_candles": 1},
    "indicators": {"bollinger_periods": 20, "bollinger_std_devs": 2, "ema_periods": (7, 13, 21, 100, 200),
                   "macd_fast_periods": 35, "macd_slow_periods": 45, "macd_signal_periods": 30,
                   "rsi_periods": 3, "rsi_upper_line": 70, "rsi_lower_line": 30, "timeframes": ("5m", "1h"),
                   "history_candles": 2000, "warm_up_seed_weight_percent": 2},
    "analyser": {"direction_ema_timeframe": "5m", "direction_ema_periods": 100, "out_of_date_after_minutes": 10},
    "rejection": {"candle_timeframe": "5m", "near_level_within_pips": 3, "max_spread_pips": 3,
                  "reversal_candle_within_candles_of_pierce": 3, "confirmation_candle_within_candles_of_reversal": 3},
    "market_hours": {
        "opens_day": 6,              # Sunday (Monday is 0)
        "opens_at": time(21, 0),
        "opens_time_zone": ZoneInfo("Europe/London"),
        "closes_day": 4,             # Friday
        "closes_at": time(17, 0),
        "closes_time_zone": ZoneInfo("America/New_York"),
    },
    "stream": {
        "reconnect_waits_seconds": (5, 10, 20, 40, 80, 160, 300),
        "no_prices_warning_seconds": 120,
        "healthy_after_minutes": 60,
        "status_log_minutes": 60,
    },
    "candles": {
        "folder": Path("/opt/autobot/data/candles"),
        "hour_starts_at_minute": 0,
        "four_hour_starts_at": time(0, 0),
        "day_starts_at": time(0, 0),
        "week_starts_day": 6,        # Sunday
        "join_opening_stretch": False,
        "wait_for_late_candle_seconds": 300,
        "compress_after_days": 30,
    },
    "housekeeping": {
        "log_folder": Path("/opt/autobot/logs"),
        "log_max_file_mb": 10,
        "log_new_file_every_hours": 24,
        "log_keep_files": 20,
        "log_max_age_days": 30,
        "min_free_disk_mb": 2048,
    },
    "collection": {                                    # multi-currency specification, 24 December 2026
        "enabled": True,
        "registry": Path("/opt/autobot/data/pairs/registry.json"),
        "max_subscriptions": 40,
        "reserved_subscriptions": 2,
        "queue_size": 50000,
        "pair_enabled": {x: "USD" in x for x in MAJOR_PAIRS},        # version 1.3: the seven dollar pairs, each with its own switch
    },
    "history": {
        "folder": Path("/opt/autobot/data/history"),
        "weekly_budget_points": 7000,
        "min_ig_allowance_remaining": 2000,
        "max_points_per_request": 500,
        "min_block_hours": 24,
    },
    "market_states": {
        "narrow_band_max_pips": 14, "narrowing_candles": 6, "flat_max_pips_per_candle": Decimal("0.5"), "flat_slope_candles": 6,
        "ranging_min_band_pips": 6, "ranging_max_band_pips": 18, "ranging_band_flat_max_pips_per_candle": Decimal("0.2"),
        "ranging_both_bands_candles": 24, "weave_candles": 12,
        "ema100_flat_max_pips": 3, "ema100_flat_candles": 12, "consolidation_quiet_candles": 6,
        "consolidation_max_body_pips": 3, "consolidation_colour_max_ratio": 2, "near_band_pips": 1,
        "persistence_candles": 2, "evidence_fades_after_candles": 24, "ema_stacked_candles": 3,
        "failed_bounce_within_pips": 1, "one_way_min_candles": 3, "push_candles": 6,
        "push_colour_body_percent": 70, "push_band_widening_percent": 150, "band_widening_candles": 12,
        "push_ema_fan_pips": 6, "push_riding_band_closes": 3, "spike_range_multiple": 3,
        "spike_average_candles": 20, "indicator_warm_up_candles": 2000,
        "folder": Path("/opt/autobot/data/analyser"),
        "strong_level_types": ("pivot", "R1", "R2", "R3", "S1", "S2", "S3", "round_number",
                               "previous_day_high", "previous_day_low"),
    },
    "alerts": {
        "telegram_url": "https://api.telegram.org",
        "request_timeout_seconds": 15,
        "same_problem_every_minutes": 10,
        "folder": Path("/opt/autobot/data/alerts"),
        "daily_ready_at": time(6, 0),
        "daily_ready_late_by_minutes": 60,
        "sunday_ready_within_minutes": 30,
        "candles_arriving_within_minutes": 10,
    },
    "ig": {
        "demo_base_url": "https://demo-api.ig.com/gateway/deal",
        "slowed_down_waits_seconds": (60, 90, 120, 180),
        "request_timeout_seconds": 30,
    },
}

ALL_VALUES = [
    (section, key, value)
    for section, items in EXPECTED.items()
    for key, value in items.items()
]


@pytest.fixture(scope="module")
def settings(tmp_path_factory):
    return load_settings(switches_from=_env(tmp_path_factory.mktemp("env"), SWITCHES_OK))


# ---- every setting loads with the right value -------------------------------

@pytest.mark.parametrize("section,key,expected", ALL_VALUES,
                         ids=[f"{s}.{k}" for s, k, _ in ALL_VALUES])
def test_setting_has_the_right_value(settings, section, key, expected):
    assert getattr(getattr(settings, section), key) == expected


def test_timezone_is_uk_time(settings):
    tz = settings.hours.timezone
    assert str(tz) == "Europe/London"
    from datetime import datetime
    # GMT in winter, BST in summer.
    assert datetime(2026, 1, 15, 12, tzinfo=tz).utcoffset().total_seconds() == 0
    assert datetime(2026, 7, 15, 12, tzinfo=tz).utcoffset().total_seconds() == 3600


def test_every_setting_in_the_file_is_tested():
    """Nothing in settings.toml escapes the value checks above."""
    with DEFAULT_PATH.open("rb") as f:
        raw = tomllib.load(f)
    in_file = {(s, k) for s, items in raw.items() for k in items}
    tested = {(s, k) for s, k, _ in ALL_VALUES} | {("hours", "timezone"), ("pairs", "GBPUSD"),
                                                   ("pairs", "EURUSD"), ("pairs", "USDJPY")}
    in_env = {tuple(name.split(".")) for name, _ in SWITCHES.values() if "." in name}     # owner, 23 December 2026
    assert len(in_env) == 15 and not in_file & in_env, "a value kept in .env must not also be in settings.toml"
    assert in_file | in_env == tested
    watched = {"epic", "pip_size", "price_scale", "observe_only"}                 # owner, specification v1.15 section 7
    assert set(raw["pairs"]) == {"GBPUSD", "EURUSD", "USDJPY"} and set(raw["pairs"]["EURUSD"]) == set(raw["pairs"]["USDJPY"]) == watched
    assert set(raw["pairs"]["GBPUSD"]) == {"epic", "pip_size", "price_scale"}


def test_gbpusd_is_the_one_pair_that_can_be_traded(settings):
    from decimal import Decimal
    assert [n for n, p in settings.pairs.items() if not p.observe_only] == ["GBPUSD"]
    assert settings.for_pair("EURUSD").market.points_per_pip == settings.for_pair("USDJPY").market.points_per_pip == 1
    g = settings.for_pair("GBPUSD")
    assert (g.market.pair, g.market.epic) == ("GBPUSD", "CS.D.GBPUSD.TODAY.IP")
    assert (g.market.pip_size, g.market.price_scale, g.market.points_per_pip) == (Decimal("0.0001"), 10000, 1)
    assert g.pair.real_price(Decimal("13354.4")) == Decimal("1.33544")


def test_settings_cannot_be_changed_while_running(settings):
    with pytest.raises(AttributeError):
        settings.trade.size_gbp_per_pip = 50
    with pytest.raises(AttributeError):
        settings.trade = None


# ---- missing or invalid settings stop the bot -------------------------------

def _raw():
    with DEFAULT_PATH.open("rb") as f:
        return tomllib.load(f)


def _to_toml(data):
    def val(v):
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, str):
            return f'"{v}"'
        if isinstance(v, list):
            return "[" + ", ".join(val(x) for x in v) + "]"
        return str(v)
    lines = []
    for section, items in data.items():
        if not isinstance(items, dict):
            lines.append(f"{section} = {val(items)}")
    for section, items in data.items():
        if isinstance(items, dict):
            lines.append(f"[{section}]")
            lines += [f"{k} = {val(v)}" for k, v in items.items() if not isinstance(v, dict)]
            for name, sub in items.items():
                if isinstance(sub, dict):
                    lines.append(f"[{section}.{name}]")
                    lines += [f"{k} = {val(v)}" for k, v in sub.items()]
    return "\n".join(lines) + "\n"


def _write(tmp_path, data):
    p = tmp_path / "settings.toml"
    p.write_text(_to_toml(data))
    return p


def test_round_trip_helper_gives_a_valid_file(tmp_path):
    load_settings(_write(tmp_path, _raw()))


ALL_KEYS = [(s, k) for s, fields in SCHEMA.items() for k in fields]


@pytest.mark.parametrize("section,key", ALL_KEYS, ids=[f"{s}.{k}" for s, k in ALL_KEYS])
def test_missing_setting_is_named(tmp_path, section, key):
    data = _raw()
    del data[section][key]
    with pytest.raises(SettingsError, match=rf"Missing setting \[{section}\] {key}\."):
        load_settings(_write(tmp_path, data))


@pytest.mark.parametrize("section", list(SCHEMA))
def test_missing_section_is_named(tmp_path, section):
    data = _raw()
    del data[section]
    with pytest.raises(SettingsError, match=rf"Missing section \[{section}\]\."):
        load_settings(_write(tmp_path, data))


INVALID = [
    ("account", "account_type", "live", "must be 'demo'"),
    ("prices", "candle_timeframes", ["5m", "2h"], "not a known candle size"),
    ("hours", "timezone", "UTC", "must be 'Europe/London'"),
    ("hours", "hold_overnight", True, "must be false"),
    ("news", "big_news_no_new_trades_before_minutes", -1, "must be between"),
    ("news", "ignore_medium_and_small_news", "yes", "must be true or false"),
    ("limits", "max_open_trades_per_strategy", 0, "must be between"),
    ("levels", "line_up_within_pips", "5", "must be a whole number"),
    ("levels", "turning_levels_lookback_weeks", 0, "must be between"),
    ("levels", "folder", "data/levels", "must be a full folder path"),
    ("chart", "price", "mid", "must be one of 'sell', 'buy'"),
    ("levels", "sessions_time_zone", "Europe/London", "must be 'UTC'"),
    ("levels", "london_session_from", "7am", 'UTC time written "HH:MM"'),
    ("levels", "turning_candles_each_side", 0, "must be between"),
    ("levels", "turning_min_move_pips", 0, "must be between"),
    ("levels", "round_number_every_pips", 0, "must be between"),
    ("reversal_watch", "times", ["11:00", "10:00"], "in order with no repeats"),
    ("reversal_watch", "times", [], "non-empty list"),
    ("reversal_watch", "minutes_before", 500, "must be between"),
    ("rejection", "reversal_candle_within_candles_of_pierce", 0, "must be between"),
    ("bounce", "confirmation_within_candles", 0, "must be between"),
    ("slow_grind", "min_pause_candles", 0, "must be between"),
    ("ema_pullback", "setup_expires_after_minutes", 0, "must be between"),
    ("possible_reversal", "min_trend_move_pips", 0, "must be between"),
    ("range_trade", "close_percent_at_opposite_band", 150, "must be between"),
    ("bounce", "trail_from_pips", -1, "must be between"),
    ("bounce", "near_times", ["14:00", "10:00"], "in order with no repeats"),
    ("bounce", "near_times_within_minutes", -5, "must be between"),
    ("range_trade", "trigger_within_candles", 0, "must be between"),
    ("indicators", "bollinger_periods", 1, "must be between"),
    ("indicators", "bollinger_std_devs", 2.5, "must be a whole number"),
    ("indicators", "ema_periods", [], "non-empty list"),
    ("indicators", "rsi_upper_line", 40, "must be between"),
    ("indicators", "timeframes", ["5m", "2h"], "not a known candle size"),
    ("indicators", "warm_up_seed_weight_percent", 0, "must be between"),
    ("analyser", "direction_ema_timeframe", "1d", "must be one of"),
    ("analyser", "out_of_date_after_minutes", 0, "must be between"),
    ("rejection", "candle_timeframe", "1m", "must be one of"),
    ("rejection", "near_level_within_pips", -1, "must be between"),
    ("rejection", "max_spread_pips", 0, "must be between"),
    ("ig", "demo_base_url", "https://api.ig.com/gateway/deal", "must be 'https://demo-api.ig.com/gateway/deal'"),
    ("ig", "slowed_down_waits_seconds", [], "non-empty list"),
    ("ig", "slowed_down_waits_seconds", [60, 0], "must be between"),
    ("ig", "request_timeout_seconds", 0, "must be between"),
    ("market_hours", "opens_day", "Sun", "must be a day name"),
    ("market_hours", "closes_at", "21:59", "5-minute mark"),
    ("market_hours", "closes_time_zone", "UTC", "must be 'Europe/London' or 'America/New_York'"),
    ("market_hours", "opens_time_zone", "Asia/Tokyo", "must be 'Europe/London' or 'America/New_York'"),
    ("stream", "reconnect_waits_seconds", [], "non-empty list"),
    ("stream", "no_prices_warning_seconds", 0, "must be between"),
    ("candles", "folder", "data/candles", "full folder path"),
    ("candles", "hour_starts_at_minute", 7, "multiple of 5"),
    ("candles", "day_starts_at", "22:03", "5-minute mark"),
    ("candles", "week_starts_day", "Funday", "must be a day name"),
    ("candles", "compress_after_days", 0, "must be between"),
    ("housekeeping", "log_max_file_mb", 0, "must be between"),
    ("housekeeping", "log_keep_files", 0, "must be between"),
    ("housekeeping", "min_free_disk_mb", 0, "must be between"),
    ("collection", "enabled", "yes", "true or false"),
    ("collection", "registry", "data/pairs.json", "full folder path"),
    ("collection", "max_subscriptions", 0, "must be between"),
    ("collection", "queue_size", 10, "must be between"),
    ("collection", "pair_enabled", {"GBPUSD": True}, "missing"),
    ("history", "weekly_budget_points", 9000, "must be between"),
    ("history", "max_points_per_request", 0, "must be between"),
    ("history", "min_block_hours", 0, "must be between"),
    ("history", "folder", "history", "full folder path"),
    ("market_states", "flat_max_pips_per_candle", "0.5", "must be a number"),
    ("market_states", "ranging_band_flat_max_pips_per_candle", 0, "must be between"),
    ("market_states", "persistence_candles", 0, "must be between"),
    ("market_states", "one_way_min_candles", 0, "must be between"),
    ("market_states", "one_way_min_candles", 51, "must be between"),
    ("market_states", "folder", "analyser", "full folder path"),
    ("market_states", "strong_level_types", ["pivot", "middle_band"], "is not a level type"),
    ("market_states", "strong_level_types", [], "non-empty list"),
    ("news", "finnhub_url", "https://finnhub.io/api/v2", "must be 'https://finnhub.io/api/v1'"),
    ("news", "refresh_hours", 0, "must be between"),
    ("news", "retry_minutes", 1, "must be between"),
    ("news", "country_currencies", ["GB:GBP"], 'must look like "GB=GBP"'),
    ("news", "table_impacts", ["huge"], "Finnhub impacts"),
    ("alerts", "telegram_url", "http://api.telegram.org", "must be 'https://api.telegram.org'"),
    ("alerts", "same_problem_every_minutes", 0, "must be between"),
    ("alerts", "daily_ready_at", "6am", 'written "HH:MM"'),
    ("alerts", "folder", "alerts", "full folder path"),
]


@pytest.mark.parametrize("section,key,bad,reason", INVALID,
                         ids=[f"{s}.{k}={b!r}" for s, k, b, _ in INVALID])
def test_invalid_setting_is_named_with_reason(tmp_path, section, key, bad, reason):
    data = _raw()
    data[section][key] = bad
    with pytest.raises(SettingsError) as e:
        load_settings(_write(tmp_path, data))
    msg = str(e.value)
    assert f"Invalid setting [{section}] {key}:" in msg
    assert reason in msg


def test_unknown_setting_is_rejected(tmp_path):
    data = _raw()
    data["trade"]["stop_loss_pip"] = 6  # typo
    with pytest.raises(SettingsError, match=r"Unknown setting \[trade\] stop_loss_pip\."):
        load_settings(_write(tmp_path, data))


def test_unknown_section_is_rejected(tmp_path):
    data = _raw()
    data["extras"] = {"x": 1}
    with pytest.raises(SettingsError, match=r"Unknown section \[extras\]\."):
        load_settings(_write(tmp_path, data))


def test_all_problems_reported_together(tmp_path):
    data = _raw()
    del data["limits"]["max_open_trades"]
    data["levels"]["line_up_within_pips"] = "five"
    with pytest.raises(SettingsError) as e:
        load_settings(_write(tmp_path, data))
    msg = str(e.value)
    assert "has 2 problem(s)" in msg
    assert "Missing setting [limits] max_open_trades." in msg
    assert "Invalid setting [levels] line_up_within_pips" in msg


# ---- the .env switches ------------------------------------------------------

SWITCHES_OK = {"PAIRS_ON": "GBPUSD", "NEW_TRADES_FROM": "06:00", "NEW_TRADES_UNTIL": "20:30",
               "STRATEGY_SLOW_GRIND": "on", "STRATEGY_EMA_PULLBACK": "on",
               "STRATEGY_BOLLINGER_BOUNCE": "off", "STRATEGY_RANGE_TRADE": "on",
               "STOP_LOSS_PIPS": "6", "STOP_LOSS_PIPS_EMA_PULLBACK": "12", "TAKE_PROFIT_PIPS": "100",
    "SIZE_GBP_PER_PIP": "10", "CLOSE_ALL_TRADES_AT": "20:30", "TAKE_PROFIT_PIPS_EMA_PULLBACK": "30",
    "STOP_LOSS_PIPS_SLOW_GRIND": "15", "TAKE_PROFIT_PIPS_SLOW_GRIND": "20", "STOP_LOSS_PIPS_BREAKOUT": "12",
    "TAKE_PROFIT_PIPS_BREAKOUT": "50", "STOP_LOSS_PIPS_ASIAN_RANGE_BREAKOUT": "12",
    "STOP_LOSS_PIPS_NEW_YORK_OPEN_REVERSAL": "12", "MIN_STOP_PIPS_SESSION_SWEEP": "12",
    "STOP_BEYOND_FURTHEST_PIPS_SESSION_SWEEP": "1", "STOP_BEYOND_FURTHEST_PIPS_LEVEL_REVERSAL": "6",
    "TAKE_PROFIT_PIPS_LEVEL_REVERSAL": "20", "STOP_LOSS_PIPS_LSR": "18", "INITIAL_TRAIL_PIPS_MOMENTUM": "30",
    "STRATEGY_BREAKOUT": "off",
               "STRATEGY_LEVEL_REVERSAL": "on", "TRADING": "off", "STRATEGY_BOLLINGER_BOUNCE_5M": "on",
               "STRATEGY_ASIAN_RANGE_BREAKOUT": "on", "STRATEGY_SESSION_SWEEP": "on",
               "STRATEGY_NEW_YORK_OPEN_REVERSAL": "on"}


def _env(tmp_path, values, secrets=True):
    lines = ["IG_PASSWORD=pretend#secret-value"] if secrets else []
    lines += [f"{k}={v}" for k, v in values.items()]
    p = tmp_path / "switches.env"
    p.write_text("\n".join(lines) + "\n")
    return p


def test_switches_load_with_their_values(tmp_path):
    st = load_settings(switches_from=_env(tmp_path, SWITCHES_OK))
    sw = st.switches
    assert sw.pairs_on == ("GBPUSD",)
    assert (sw.new_trades_from, sw.new_trades_until) == (time(6, 0), time(20, 30))
    assert (sw.slow_grind, sw.ema_pullback, sw.bollinger_bounce, sw.range_trade) == (True, True, False, True)
    assert (sw.stop_loss_pips, sw.stop_loss_pips_ema_pullback, sw.take_profit_pips) == (6, 12, 100)
    assert [p.market.pair for p in st.pairs_on()] == ["GBPUSD"]


def test_the_breakout_switch_is_required_and_cannot_be_on_before_its_stop_and_take_profit_are_chosen(tmp_path):
    values = {k: v for k, v in SWITCHES_OK.items() if k != "STRATEGY_BREAKOUT"}
    with pytest.raises(SettingsError, match="Missing switch STRATEGY_BREAKOUT"):
        load_settings(switches_from=_env(tmp_path, values))
    on = _env(tmp_path, {**SWITCHES_OK, "STRATEGY_BREAKOUT": "on"})
    st = load_settings(switches_from=on)                       # the owner's values: 6 and 50
    assert st.switches.breakout is True and (st.breakout.stop_loss_pips, st.breakout.take_profit_pips) == (12, 50)
    for key in ("STOP_LOSS_PIPS_BREAKOUT", "TAKE_PROFIT_PIPS_BREAKOUT"):       # required even with the breakout off
        with pytest.raises(SettingsError, match=f"Invalid switch {key}"):
            load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, key: "0"}))


def test_the_slow_grind_settings_load_with_the_owners_values(tmp_path):
    sg = load_settings(switches_from=_env(tmp_path, SWITCHES_OK)).slow_grind
    assert (sg.min_pause_candles, sg.stop_loss_pips, sg.take_profit_pips, sg.lock_from_pips, sg.lock_at_pips) == (2, 15, 20, 15, 10)
    assert (sg.week_open_no_new_trades_minutes, sg.rollover_no_new_trades_from, sg.rollover_no_new_trades_until) == (
        15, time(21, 55), time(22, 15))


def test_the_ema_pullback_rollover_window_loads_and_must_make_sense(tmp_path):
    ep = load_settings().ema_pullback
    assert (ep.rollover_no_new_trades_from, ep.rollover_no_new_trades_until) == (time(21, 55), time(22, 15))
    data = _raw()
    data["ema_pullback"]["rollover_no_new_trades_until"] = "21:55"
    with pytest.raises(SettingsError, match=r"\[ema_pullback\] rollover_no_new_trades_from must be earlier"):
        load_settings(_write(tmp_path, data))


def test_the_slow_grind_lock_and_rollover_window_must_make_sense(tmp_path):
    data = _raw()
    data["slow_grind"]["lock_at_pips"] = 15
    with pytest.raises(SettingsError, match=r"\[slow_grind\] lock_at_pips must be smaller than lock_from_pips"):
        load_settings(_write(tmp_path, data))
    data = _raw()
    data["slow_grind"]["rollover_no_new_trades_until"] = "21:55"
    with pytest.raises(SettingsError, match="rollover_no_new_trades_from must be earlier"):
        load_settings(_write(tmp_path, data))
    data = _raw()
    data["slow_grind"]["stop_loss_pips"] = 0
    with pytest.raises(SettingsError, match="stop_loss_pips"):
        load_settings(_write(tmp_path, data))


def test_the_level_reversal_switch_is_required_and_loads(tmp_path):
    values = {k: v for k, v in SWITCHES_OK.items() if k != "STRATEGY_LEVEL_REVERSAL"}
    with pytest.raises(SettingsError, match="Missing switch STRATEGY_LEVEL_REVERSAL"):
        load_settings(switches_from=_env(tmp_path, values))
    assert load_settings(switches_from=_env(tmp_path, SWITCHES_OK)).switches.level_reversal is True
    assert load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "STRATEGY_LEVEL_REVERSAL": "off"})).switches.level_reversal is False



def test_the_bounces_near_times_switch_is_off_if_left_out_and_loads(tmp_path):
    """BOUNCE_ONLY_NEAR_TIMES (15 November 2026). The hourly-ranging switch is not in first-build-plus: it needs the
    hourly read (owner, 19 November 2026)."""
    sw = load_settings(switches_from=_env(tmp_path, SWITCHES_OK)).switches
    assert sw.bounce_only_near_times is False and not hasattr(sw, "bounce_only_when_hourly_ranging")
    sw = load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "BOUNCE_ONLY_NEAR_TIMES": "on"})).switches
    assert sw.bounce_only_near_times is True
    with pytest.raises(SettingsError, match="Invalid switch BOUNCE_ONLY_NEAR_TIMES.*must be on or off"):
        load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "BOUNCE_ONLY_NEAR_TIMES": "yes"}))


def test_the_first_builds_bounce_switch_is_required_and_loads(tmp_path):
    values = {k: v for k, v in SWITCHES_OK.items() if k != "STRATEGY_BOLLINGER_BOUNCE_5M"}
    with pytest.raises(SettingsError, match="Missing switch STRATEGY_BOLLINGER_BOUNCE_5M"):
        load_settings(switches_from=_env(tmp_path, values))
    assert load_settings(switches_from=_env(tmp_path, SWITCHES_OK)).switches.bollinger_bounce_5m is True
    off = {**SWITCHES_OK, "STRATEGY_BOLLINGER_BOUNCE_5M": "off"}
    assert load_settings(switches_from=_env(tmp_path, off)).switches.bollinger_bounce_5m is False



def test_the_planner_observe_switch_is_off_if_left_out_and_loads(tmp_path):
    """The Structural Trade Planner runs only while PLANNER_OBSERVE is on; off if left out (owner, 17 November 2026)."""
    assert load_settings(switches_from=_env(tmp_path, SWITCHES_OK)).switches.planner_observe is False
    on = load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "PLANNER_OBSERVE": "on"})).switches
    assert on.planner_observe is True
    with pytest.raises(SettingsError, match="Invalid switch PLANNER_OBSERVE.*must be on or off"):
        load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "PLANNER_OBSERVE": "yes"}))

@pytest.mark.parametrize("key,bad", [("level_above", "S2"), ("level_above", "R4"), ("level_below", "R2"), ("rsi_above", 40),
                                     ("rsi_below", 60), ("rsi_periods", 1)])
def test_the_trend_day_settings_are_checked(tmp_path, key, bad):
    data = _raw()
    data["trend_day"][key] = bad
    with pytest.raises(SettingsError, match=key):
        load_settings(_write(tmp_path, data))


@pytest.mark.parametrize("bad", [[], ["S1"], ["S2", "S2"], "S2"])
def test_the_level_reversal_level_types_are_checked(tmp_path, bad):
    data = _raw()
    data["level_reversal"]["level_types"] = bad
    with pytest.raises(SettingsError, match="level_types"):
        load_settings(_write(tmp_path, data))


def test_the_ema_pullback_stop_loss_switch_is_required(tmp_path):
    values = {k: v for k, v in SWITCHES_OK.items() if k != "STOP_LOSS_PIPS_EMA_PULLBACK"}
    with pytest.raises(SettingsError, match="Missing switch STOP_LOSS_PIPS_EMA_PULLBACK"):
        load_settings(switches_from=_env(tmp_path, values))


def test_the_stop_loss_and_take_profit_are_no_longer_in_the_settings_file(tmp_path):
    """They moved to .env (STOP_LOSS_PIPS, TAKE_PROFIT_PIPS): left in settings.toml they are refused."""
    for key in ("stop_loss_pips", "take_profit_pips"):
        data = _raw()
        assert key not in data["trade"]
        data["trade"][key] = 6
        with pytest.raises(SettingsError, match=rf"Unknown setting \[trade\] {key}\."):
            load_settings(_write(tmp_path, data))


@pytest.mark.parametrize("key,name", [(k, n) for k, (n, _) in SWITCHES.items() if "." in n])
def test_every_env_value_is_the_only_source_of_its_setting(tmp_path, key, name):
    """The .env value reaches settings.<section>.<name>; the same key in settings.toml is refused (no second source)
    and without .env the setting does not exist at all (no fallback)."""
    section, attr = name.split(".")
    other = {"SIZE_GBP_PER_PIP": "7", "CLOSE_ALL_TRADES_AT": "20:45"}.get(key, "17")
    st = load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, key: other}))
    assert getattr(getattr(st, section), attr) == (time(20, 45) if key == "CLOSE_ALL_TRADES_AT" else int(other))
    assert not hasattr(st.switches, name)
    data = _raw()
    data[section][attr] = 17
    with pytest.raises(SettingsError, match=rf"Unknown setting \[{section}\] {attr}\."):
        load_settings(_write(tmp_path, data))
    assert not hasattr(getattr(load_settings(), section), attr)


def test_the_settings_alone_have_no_switches_and_no_market():
    st = load_settings()
    assert not hasattr(st, "switches") and not hasattr(st, "market")


@pytest.mark.parametrize("key,bad,reason", [
    ("PAIRS_ON", "", "must name at least one pair"),
    ("PAIRS_ON", "GBP/USD", "is not a pair name"),
    ("PAIRS_ON", "GBPUSD,GBPUSD", "must not repeat"),
    ("NEW_TRADES_FROM", "6am", 'written "HH:MM"'),
    ("NEW_TRADES_UNTIL", "24:00", 'written "HH:MM"'),
    ("STRATEGY_SLOW_GRIND", "yes", "must be on or off"),
    ("STRATEGY_RANGE_TRADE", "", "must be on or off"),
    ("STRATEGY_LEVEL_REVERSAL", "yes", "must be on or off"),
    ("STOP_LOSS_PIPS", "0", "must be between 1 and 100 pips"),
    ("STOP_LOSS_PIPS", "6.5", "must be a whole number of pips"),
    ("STOP_LOSS_PIPS", "six", "must be a whole number of pips"),
    ("STOP_LOSS_PIPS_EMA_PULLBACK", "0", "must be between 1 and 100 pips"),
    ("STOP_LOSS_PIPS_EMA_PULLBACK", "101", "must be between 1 and 100 pips"),
    ("STOP_LOSS_PIPS_EMA_PULLBACK", "12.5", "must be a whole number of pips"),
    ("TAKE_PROFIT_PIPS", "1001", "must be between 1 and 1000 pips"),
    ("TAKE_PROFIT_PIPS", "-100", "must be a whole number of pips"),
    ("SIZE_GBP_PER_PIP", "ten", "must be a whole number of pounds"),
    ("SIZE_GBP_PER_PIP", "0", "must be between"),
    ("SIZE_GBP_PER_PIP", "-6", "must be a whole number of pounds"),
    ("SIZE_GBP_PER_PIP", "6.5", "must be a whole number of pounds"),
    ("SIZE_GBP_PER_PIP", "nan", "must be a whole number of pounds"),
    ("SIZE_GBP_PER_PIP", "inf", "must be a whole number of pounds"),
    ("CLOSE_ALL_TRADES_AT", "2030", 'written "HH:MM"'),
    *[(k, bad, why) for k, (name, _) in SWITCHES.items() if "." in name and "PIPS" in k
      for bad, why in (("0", "must be between"), ("", "must be a whole number of pips"),
                       ("nan", "must be a whole number of pips"), ("1.5", "must be a whole number of pips"))],
])
def test_an_invalid_switch_is_named_with_its_reason(tmp_path, key, bad, reason):
    with pytest.raises(SettingsError) as e:
        load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, key: bad}))
    assert f"Invalid switch {key}" in str(e.value) and reason in str(e.value)


@pytest.mark.parametrize("key", list(SWITCHES_OK))
def test_a_missing_switch_is_named(tmp_path, key):
    values = {k: v for k, v in SWITCHES_OK.items() if k != key}
    with pytest.raises(SettingsError, match=f"Missing switch {key} in"):
        load_settings(switches_from=_env(tmp_path, values))


def test_a_switched_on_pair_must_have_its_settings(tmp_path):
    with pytest.raises(SettingsError, match="names EURCHF, which has no \\[pairs.<PAIR>\\] section"):
        load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "PAIRS_ON": "GBPUSD,EURCHF"}))
    for watched in ("EURUSD", "USDJPY"):
        with pytest.raises(SettingsError, match=f"names {watched}, which is only watched and can never be traded"):
            load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "PAIRS_ON": f"GBPUSD,{watched}"}))


def test_trading_hours_must_be_in_order(tmp_path):
    with pytest.raises(SettingsError, match="NEW_TRADES_FROM .* must be earlier than NEW_TRADES_UNTIL"):
        load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "NEW_TRADES_FROM": "21:00"}))


def test_close_time_not_before_last_new_trade(tmp_path):
    with pytest.raises(SettingsError, match="CLOSE_ALL_TRADES_AT must not be earlier than NEW_TRADES_UNTIL"):
        load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "NEW_TRADES_UNTIL": "21:00"}))


def test_a_missing_env_file_is_named(tmp_path):
    with pytest.raises(SettingsError, match="does not exist"):
        load_settings(switches_from=tmp_path / "nope.env")


def test_switch_problems_never_show_the_secrets(tmp_path):
    with pytest.raises(SettingsError) as e:
        load_settings(switches_from=_env(tmp_path, {**SWITCHES_OK, "STRATEGY_SLOW_GRIND": "maybe"}))
    assert "pretend#secret-value" not in str(e.value) and "IG_PASSWORD" not in str(e.value)


def test_load_or_exit_reads_the_switches(tmp_path, monkeypatch):
    from config.env_file import ENV_PATH_VAR
    monkeypatch.setenv(ENV_PATH_VAR, str(_env(tmp_path, {**SWITCHES_OK, "NEW_TRADES_FROM": "07:15"})))
    assert load_or_exit().switches.new_trades_from == time(7, 15)
    monkeypatch.setenv(ENV_PATH_VAR, str(_env(tmp_path, {"PAIRS_ON": "GBPUSD"})))
    with pytest.raises(SystemExit, match="AutoBot cannot start: The switches have 31 problem"):
        load_or_exit()


@pytest.mark.parametrize("name,given,reason", [
    ("GBPUSD", {"epic": "CS.D.GBPUSD.TODAY.IP", "pip_size": 0.0001, "price_scale": 10000}, "must be written in quotes"),
    ("GBPUSD", {"epic": "CS.D.GBPUSD.TODAY.IP", "pip_size": "0", "price_scale": 10000}, "must be above 0"),
    ("GBPUSD", {"epic": "GBPUSD", "pip_size": "0.0001", "price_scale": 10000}, "must be an IG epic"),
    ("GBPUSD", {"epic": "CS.D.GBPUSD.TODAY.IP", "pip_size": "0.0001", "price_scale": 0}, "must be between"),
    ("GBPUSD", {"epic": "CS.D.GBPUSD.TODAY.IP", "pip_size": "0.0001"}, "Missing setting [pairs.GBPUSD] price_scale"),
    ("GBP_USD", {"epic": "CS.D.GBPUSD.TODAY.IP", "pip_size": "0.0001", "price_scale": 10000}, "6 capital letters"),
])
def test_an_invalid_pair_is_named_with_its_reason(tmp_path, name, given, reason):
    data = _raw()
    data["pairs"] = {name: given}
    with pytest.raises(SettingsError) as e:
        load_settings(_write(tmp_path, data))
    assert reason in str(e.value)


def test_two_pairs_cannot_share_an_epic(tmp_path):
    data = _raw()
    data["pairs"]["EURUSD"] = dict(data["pairs"]["GBPUSD"])
    with pytest.raises(SettingsError, match="same epic"):
        load_settings(_write(tmp_path, data))


@pytest.mark.parametrize("section,key,value,message", [
    ("stream", "reconnect_waits_seconds", [60, 5], "must go up"),
    ("candles", "four_hour_starts_at", "01:00", "must line up with day_starts_at"),
    ("candles", "day_starts_at", "00:05", "must start on an hour boundary"),
    ("market_hours", "closes_day", "Sunday", "must be different days"),
    ("history", "weekly_budget_points", 400, "must not be bigger than weekly_budget_points"),
    ("levels", "london_session_until", "07:00", "london_session_from must be earlier than london_session_until"),
    ("levels", "new_york_session_from", "21:30", "new_york_session_from must be earlier than new_york_session_until"),
    ("indicators", "ema_periods", [13, 7, 21, 100, 200], "ema_periods must go up"),
    ("indicators", "timeframes", ["tick", "5m", "1h"], "cannot include 'tick'"),
    ("indicators", "macd_fast_periods", 45, "macd_fast_periods must be smaller"),
    ("indicators", "history_candles", 150, "history_candles must be at least 200"),
    ("analyser", "direction_ema_timeframe", "4h", "must be one of \\[indicators\\] timeframes"),
    ("analyser", "direction_ema_periods", 50, "must be one of \\[indicators\\] ema_periods"),
])
def test_candle_and_stream_settings_must_fit_together(tmp_path, section, key, value, message):
    data = _raw()
    data[section][key] = value
    with pytest.raises(SettingsError, match=message):
        load_settings(_write(tmp_path, data))


def test_missing_file_is_named(tmp_path):
    with pytest.raises(SettingsError, match="Settings file not found"):
        load_settings(tmp_path / "nope.toml")


def test_broken_file_is_named(tmp_path):
    p = tmp_path / "settings.toml"
    p.write_text("[trade\nstop_loss_pips = 6\n")
    with pytest.raises(SettingsError, match="is not valid TOML"):
        load_settings(p)


def test_load_or_exit_stops_with_message(tmp_path):
    data = _raw()
    del data["limits"]["max_open_trades"]
    with pytest.raises(SystemExit) as e:
        load_or_exit(_write(tmp_path, data))
    assert str(e.value).startswith("AutoBot cannot start: ")
    assert "Missing setting [limits] max_open_trades." in str(e.value)


def test_bot_process_stops_with_clear_message(tmp_path):
    """Run the settings check as a real program with a bad file: it must exit
    with an error code and print the reason."""
    data = _raw()
    data["limits"]["max_open_trades"] = "six"
    bad = _write(tmp_path, data)
    r = subprocess.run(
        [sys.executable, "-m", "config"],
        cwd=ROOT, env={"AUTOBOT_SETTINGS": str(bad), "PATH": "/usr/bin:/bin", "AUTOBOT_ENV_FILE": "/nonexistent"},
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 1
    assert "AutoBot cannot start" in r.stderr
    assert "Invalid setting [limits] max_open_trades: must be a whole number" in r.stderr
    assert "Settings OK" not in r.stdout


def test_bot_process_starts_with_good_settings(pretend_switches):
    r = subprocess.run(
        [sys.executable, "-m", "config"],
        cwd=ROOT, env={"PATH": "/usr/bin:/bin", "AUTOBOT_ENV_FILE": str(pretend_switches)},
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, r.stderr
    assert "Settings OK." in r.stdout
    # Times print as HH:MM and lists print plainly, as written in settings.toml.
    assert "  [.env switches] new_trades_from = 06:00\n" in r.stdout
    assert "  [.env switches] new_trades_until = 20:30\n" in r.stdout
    assert "  [.env switches] pairs_on = GBPUSD\n" in r.stdout
    assert "  [pairs.GBPUSD] epic = CS.D.GBPUSD.TODAY.IP\n" in r.stdout
    assert "  [hours] close_all_trades_at = 20:30\n" in r.stdout
    assert ("  [reversal_watch] times = 10:00, 11:00, 13:00, 14:00, 16:00, 17:00\n"
            in r.stdout)
    assert "  [prices] candle_timeframes = tick, 5m, 1h, 4h, 1d, 1w\n" in r.stdout
    assert "datetime" not in r.stdout
