"""Technical: the tick strategies' pure parts (strategies/tick; owner, 11 December 2026), known answers on made-up ticks
in the broker's Decimal points (1 point = 1 pip), as live. The 50-day parity with the research is
tests/functional/test_tick_strategies_parity.py.

LSR: the signal and its side, the v1_fix ambiguity rule, the cooldown counting every signal, the 80 % window coverage,
the entry window on the UK clock (BST and GMT), and its exits (initial stop, protection +20 to +10, the 35 trail, a
sell's trail measured on the ask against the bid's trough). Momentum: the opening lock (first entry 05:30 UK), the end
of entries, the BUY priority, the 60-second cooldown, and the non-latching ratchet at peaks of +25 and +35."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D

from strategies.tick import NS
from strategies.tick.lsr import LSRDetector, LSRExit, LSRParams
from strategies.tick.momentum import MomentumDetector, MomentumExit, MomentumParams
from strategies.tick.session import Seasonal, is_summer, ns_of, uk_ns

UK = __import__("zoneinfo").ZoneInfo("Europe/London")
WINTER = date(2026, 12, 9)          # a Wednesday, GMT
SUMMER = date(2026, 7, 8)           # a Wednesday, BST
P1 = D(1)


def at(d, hh, mm, ss=0):
    return uk_ns(d, time(hh, mm, ss))


def feed(det, ticks):
    """ticks: (ns, bid); every signal returned."""
    return [s for s in (det.on_tick(t, b) for t, b in ticks) if s is not None]


# ---- the clock -----------------------------------------------------------------------------------------------

def test_seasons_and_exact_times():
    assert not is_summer(WINTER) and is_summer(SUMMER)
    assert is_summer(date(2026, 3, 29)) and not is_summer(date(2026, 10, 25))      # the change Sundays
    assert datetime.fromtimestamp(at(SUMMER, 7, 0) / NS, timezone.utc).hour == 6     # 07:00 BST = 06:00 UTC
    assert datetime.fromtimestamp(at(WINTER, 7, 0) / NS, timezone.utc).hour == 7
    t = datetime(2026, 12, 9, 7, 0, 0, 123000, tzinfo=timezone.utc)
    assert ns_of(t) == at(WINTER, 7, 0) + 123_000_000


# ---- LSR recognition ---------------------------------------------------------------------------------------------

def lsr_day(d, high_at_min=20, drop=D(4), start=(6, 30), step_s=10):
    """Bid 100 flat from `start` UK, one tick at 103 (the high, 3 above: no retreat yet) at 06:30 + high_at_min, flat
    100 again; then at 07:10 a tick `drop` below the high."""
    t0 = at(d, *start)
    ticks = []
    for k in range(0, 40 * 60, step_s):
        ts = t0 + k * NS
        b = D(103) if k == high_at_min * 60 else D(100)
        ticks.append((ts, b))
    ticks.append((t0 + 40 * 60 * NS, D(103) - drop))
    return ticks


def test_lsr_sell_four_pips_back_from_a_recent_high_inside_a_15_pip_range():
    sig = feed(LSRDetector(LSRParams(), P1), lsr_day(WINTER, high_at_min=30))
    assert len(sig) == 1 and sig[0].side == -1 and sig[0].hi == 103 and sig[0].lo == 100
    assert sig[0].ts == at(WINTER, 7, 10)


def test_lsr_no_signal_when_the_high_is_older_than_15_minutes_or_the_retreat_short():
    assert not [s for s in feed(LSRDetector(LSRParams(), P1), lsr_day(WINTER, high_at_min=20)) if s.side == -1]
    assert not feed(LSRDetector(LSRParams(), P1), lsr_day(WINTER, high_at_min=30, drop=D("3.9")))


def test_lsr_no_signal_when_the_range_is_wider_than_15():
    ticks = lsr_day(WINTER, high_at_min=30)
    ticks[66] = (ticks[66][0], D("87.9"))        # 06:41: 15.1 below the 07:00 high, older than 15 minutes then
    assert not feed(LSRDetector(LSRParams(), P1), ticks)


def test_lsr_entry_window_is_uk_time_in_both_seasons():
    for d in (WINTER, SUMMER):
        det = LSRDetector(LSRParams(), P1)
        assert not det.in_window(at(d, 6, 59, 59)) and det.in_window(at(d, 7, 0))
        assert det.in_window(at(d, 17, 59, 59)) and not det.in_window(at(d, 18, 0))
    # the conditions met at 06:59 fire on the first tick at 07:00 (the gate opening, as researched)
    t0 = at(WINTER, 6, 25)
    ticks = [(t0 + k * 10 * NS, D(110) if k == 180 else D(100)) for k in range(0, 205)]   # high at 06:55
    ticks += [(at(WINTER, 6, 59, 30), D(106)), (at(WINTER, 7, 0, 1), D(106))]
    sig = feed(LSRDetector(LSRParams(), P1), ticks)
    assert [s.ts for s in sig] == [at(WINTER, 7, 0, 1)]


def test_lsr_cooldown_counts_every_signal():
    det = LSRDetector(LSRParams(), P1)
    ticks = lsr_day(WINTER, high_at_min=30)
    assert len(feed(det, ticks)) == 1
    t = ticks[-1][0]
    again = [(t + k * NS, D("98.5")) for k in range(1, 60)]      # 4.5 back from the high, within 30 minutes
    assert not feed(det, again)
    assert det.cooldown_until() == t + 1800 * NS


def test_lsr_window_must_cover_80_percent_of_30_minutes():
    t0 = at(WINTER, 6, 50)                               # ticks only from 06:50: at 07:10 the window spans 20 minutes
    ticks = [(t0 + k * 10 * NS, D(103) if k == 60 else D(100)) for k in range(0, 120)] + [(t0 + 1200 * NS, D(99))]
    assert not feed(LSRDetector(LSRParams(), P1), ticks)


def test_lsr_both_sides_eligible_the_more_recent_extreme_decides():
    t0 = at(WINTER, 6, 25)
    ticks = [(t0 + k * 10 * NS, D(100)) for k in range(0, 211)]     # to 07:00:00
    ticks[190] = (ticks[190][0], D(92))     # the low at 06:56:40
    ticks[200] = (ticks[200][0], D(104))    # the high at 06:58:20, more recent
    sig = feed(LSRDetector(LSRParams(), P1), ticks)       # at 07:00, 100: 4 below the high and 8 above the low
    assert len(sig) == 1 and sig[0].side == -1 and sig[0].ambiguous and sig[0].ts == at(WINTER, 7, 0)


# ---- LSR exits -----------------------------------------------------------------------------------------------

def test_lsr_initial_stop_protection_and_trail():
    p = LSRParams()
    ex = LSRExit(p, P1, +1, D(1001), D(1000))                # bought at the ask 1001, bid 1000
    assert ex.on_tick(D(984), D(985)) is None                # -17
    assert ex.on_tick(D(983), D(984)) == "initial_stop"     # -18
    ex = LSRExit(p, P1, +1, D(1001), D(1000))
    assert ex.on_tick(D(1021), D(1022)) is None and ex.protected     # +20: protected, stop to entry + 10
    assert ex.stop_level() == D(1011)
    assert ex.on_tick(D(1012), D(1013)) is None
    assert ex.on_tick(D(1011), D(1012)) == "protect_hit"
    ex = LSRExit(p, P1, +1, D(1001), D(1000))
    ex.on_tick(D(1060), D(1061))                             # best bid 1060
    assert ex.stop_level() == D(1025)                        # the 35 trail beyond the +10 lock
    assert ex.on_tick(D(1026), D(1027)) is None
    assert ex.on_tick(D(1025), D(1026)) == "trail_hit"


def test_lsr_sell_trail_is_the_ask_against_the_bid_trough():
    ex = LSRExit(LSRParams(), P1, -1, D(1000), D(1000))      # sold at the bid 1000
    ex.on_tick(D(950), D("951.5"))                           # trough bid 950, +48.5 on the ask
    assert ex.stop_level() == D(985)                         # trough + 35, held on the ask
    assert ex.on_tick(D("983.5"), D(985)) == "trail_hit"     # the ask 35 above the bid trough


# ---- Momentum recognition ------------------------------------------------------------------------------------

def mom_ticks(d, rise_at, start=(4, 0), step_s=10):
    t0 = at(d, *start)
    end = rise_at
    ticks, t = [], t0
    while t < end:
        ticks.append((t, D(100)))
        t += step_s * NS
    ticks.append((end, D(130)))
    return ticks


def test_momentum_opening_lock_first_entry_0530_uk_both_seasons():
    for d in (WINTER, SUMMER):
        assert not feed(MomentumDetector(MomentumParams(), P1), mom_ticks(d, at(d, 5, 29, 59)))
        sig = feed(MomentumDetector(MomentumParams(), P1), mom_ticks(d, at(d, 5, 30)))
        assert len(sig) == 1 and sig[0].side == +1 and sig[0].ts == at(d, 5, 30)


def test_momentum_entries_end_at_1800_uk_inclusive():
    d = WINTER
    assert feed(MomentumDetector(MomentumParams(), P1), mom_ticks(d, at(d, 18, 0), start=(16, 30)))
    assert not feed(MomentumDetector(MomentumParams(), P1), mom_ticks(d, at(d, 18, 0, 1), start=(16, 30)))


def test_momentum_lookback_excludes_the_current_tick_and_needs_30_pips():
    d = WINTER
    ticks = mom_ticks(d, at(d, 9, 0), start=(7, 30))
    ticks[-1] = (ticks[-1][0], D("129.9"))
    assert not feed(MomentumDetector(MomentumParams(), P1), ticks)


def test_momentum_buy_priority_and_60_second_cooldown():
    d = WINTER
    t0 = at(d, 8, 0)
    ticks = [(t0 + k * 10 * NS, D(100)) for k in range(0, 300)]          # flat 100 to 08:49:50
    T = t0 + 3000 * NS
    ticks.append((T, D(160)))                                # 60 above the low: a BUY
    ticks.append((T + 61 * NS, D(130)))                      # 30 above the low AND 30 below the high: the BUY wins
    det = MomentumDetector(MomentumParams(), P1)
    sig = feed(det, ticks)
    assert [(s.side, s.ts) for s in sig] == [(+1, T), (+1, T + 61 * NS)]
    assert not feed(det, [(T + 91 * NS, D(131)), (T + 120 * NS, D(131))])   # within 60 seconds of the last signal
    assert feed(det, [(T + 121 * NS, D(131))])                              # 60 seconds after: again


# ---- the Momentum ratchet (non-latching) -----------------------------------------------------------------------

def test_momentum_ratchet_peak_25_falls_back_to_the_30_trail():
    ex = MomentumExit(MomentumParams(), P1, +1, D(1000), D(1000))
    assert ex.on_tick(D(1025), D(1026)) is None and ex.R == 10      # +25: the tight trail
    assert ex.on_tick(D(1016), D(1017)) is None and ex.R == 30      # +16: back to 30, 9 below the peak: holds
    assert ex.on_tick(D(996), D(997)) is None
    assert ex.on_tick(D(995), D(996)) == "ratchet_trail"            # 30 below the peak of 1025
    assert ex.stop_level() == D(995)


def test_momentum_ratchet_peak_35_exits_10_back():
    ex = MomentumExit(MomentumParams(), P1, +1, D(1000), D(1000))
    ex.on_tick(D(1035), D(1036))
    assert ex.on_tick(D(1026), D(1027)) is None                     # +26, 9 back
    assert ex.on_tick(D(1025), D(1026)) == "ratchet_trail"          # +25 >= 20: R 10, 10 back


def test_momentum_sell_ratchet_on_the_ask_from_the_bid_trough():
    ex = MomentumExit(MomentumParams(), P1, -1, D(1000), D(1000))
    assert ex.on_tick(D(990), D("991.5")) is None
    assert ex.stop_level() == D(1020)                               # the bid trough + 30, held on the ask
    assert ex.on_tick(D("1018.4"), D("1019.9")) is None             # the ask 29.9 above the trough 990
    assert ex.on_tick(D("1018.5"), D(1020)) == "ratchet_trail"      # 30 above it


def test_latching_is_only_a_research_option():
    assert MomentumParams().latching is False
    ex = MomentumExit(MomentumParams(latching=True), P1, +1, D(1000), D(1000))
    ex.on_tick(D(1025), D(1026))
    assert ex.on_tick(D(1015), D(1016)) == "ratchet_trail"          # latched: 10 back from 1025


def test_from_settings_matches_the_research_numbers():
    from tests.stp.harness import live_settings
    s = live_settings()
    lp, mp = LSRParams.from_settings(s), MomentumParams.from_settings(s)
    assert (lp.compress_min, lp.compress_rng_pip, lp.retreat_pip, lp.watch_min, lp.coverage, lp.cooldown_s) == \
        (30, 15, 4, 15, D("0.8"), 1800)
    assert (lp.init_sl, lp.protect_at, lp.protect_lock, lp.trail_pip, lp.broker_min_stop) == (18, 20, 10, 35, 4)
    assert lp.entries_from == Seasonal(time(7), time(7)) and lp.entries_until == Seasonal(time(18), time(18))
    assert lp.close_at == Seasonal(time(18, 55), time(19, 55))
    assert (mp.R_pip, mp.K_min, mp.lock_min, mp.cooldown_s, mp.initial_R, mp.tight_R, mp.ratchet_at) == \
        (30, 60, 30, 60, 30, 10, 20)
    assert mp.session_start == Seasonal(time(5), time(5)) and mp.entries_until == Seasonal(time(18), time(18))
    assert mp.close_at == Seasonal(time(18), time(18)) and mp.latching is False
