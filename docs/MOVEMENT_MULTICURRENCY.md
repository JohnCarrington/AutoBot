# Movement-based multi-currency build (specification of 24 December 2026)

Built on `rebuild/v1.15-20261224` (85a21eb). v1.15 is the default and unchanged: nothing here opens a trade unless a profile is
loaded, a profile can only be loaded by the replay, and the safety rules refuse a portfolio order on any account without one.
**Not deployed, not activated. Every profile rule marked P is a proposal that needs the owner's approval before any demo use.**

Labels: **B** v1.15 baseline, **R** recovered research (reproduced), **P** proposed policy, **U** not available, so not tested.

| Part | Where | Label |
|---|---|---|
| 28 pairs, the broker's own market details | `config/pairs.py`, `ig/instruments.py` (`python -m ig.instruments`, owner-run) | P |
| 5-minute candles of every confirmed pair, bigger candles built from them | `prices/collector.py` on the existing stream, feed and store | P |
| Ticks only for set-ups and open positions, positions first | `ig/stream.py want_ticks/drop_ticks`, `Collector.want/release` | P |
| Permanent tick segments: numbered lines, hourly gzip, checksum, gap list, reading back | `prices/tick_log.py` (schema 2; the older lines still read) | B, extended |
| Checked copy to another disk; never deletes or overwrites | `prices/archive.py check`, `copy FOLDER` | P |
| Eight-currency strength, leaving the pair itself out | `trading/strength.py` | P |
| Hourly channel: slow direction, early turn, failed turn | `market_structure/channel.py` | R, event for event |
| One pair's assessment: Weekly, Daily, 4-hour, hourly, 5-minute; movement identity; protected levels; obstacles; missing data | `market_structure/pair_assessment.py` | B + P |
| Frozen, hashed, replay-only profiles | `config/profile.py`, `config/profiles/` | P |
| Campaign and intraday rules | `trading/campaign.py` | P on B/R triggers |
| Whole-account risk decision, session clock | `trading/portfolio.py` | P |
| Order of work, journal, restart, broker port | `trading/portfolio_runtime.py`; orders go through `orders/sender.py` and `safety/rules.py` | P |
| Dashboard: other pairs and the profile | Market assessment tab, last card | P |
| Financial tests | `financial/` | |

## Collection

`[collection]` in `config/settings.toml`. It starts only when the registry exists, which only `python -m ig.instruments` writes (one
login, at the broker's pace, by the owner). Without it the service is as before. It runs on its own thread with its own bounded
queue: a slow disk or a failing pair marks that pair incomplete and never delays GBPUSD, and trading that stops does not stop the
collecting. 27 candle subscriptions and GBPUSD's own leave room for ticks under the limit of 40 (`max_subscriptions`).

## Profiles

`LONG_SLOW` (B), `LONG_CROSS` (C), `LONG_RANK`, `LONG_RANK_GBP`, `LONG_NO_RANK` (D), `INTRADAY`, `INTRADAY_NATIVE`,
`INTRADAY_MOVEMENT_EXIT` (E), `PORTFOLIO` (F); the predeclared comparisons `LONG_CROSS_ALL`, `LONG_NEWS_HOLD`, `LONG_DAILY_FLAT`,
`LONG_WEEKEND`. Overnight and several days are allowed for campaigns, always with a stop at the broker; weekends are not.

## Choices the specification left open

* The size is the most the risk target allows, and no more than an empty account could hold in one currency (1.5 times the account).
  With a 15-pip stop the second is the smaller one: 0.25% of £10,000 would be 1.9 times the account. Room used by other
  positions refuses a trade; it never makes it smaller.
* A stake step the broker does not publish is taken as its smallest stake.
* A signal is decided on the first quote at least a second later; a campaign signal lives an hour, a native trigger three seconds.
* Missing hourly candles stop new trades until 24 whole hours have followed. The first hour of a week may be missing.
* After a movement failed, the slow direction confirmed again, a new movement, or closes beyond the failed furthest price reopen it.

## Running the financial tests

    python -m financial.assess OUT/assess START WEEKS       (blocks of weeks, side by side)
    python -m financial.triggers OUT/triggers START WEEKS
    python -m financial.feed OUT/assess OUT/triggers FRED OUT/feed.pickle
    python -m financial.replay OUT/feed.pickle OUT/runs PROFILE COST
    python -m financial.results OUT/runs OUT/results
    python -m financial.control STUDY YEAR OUT.json ; python -m financial.equal_risk RUNS OUT.json
    python -m financial.recent DATA OUT assess | triggers | feed FRED | run PROFILE COST

They need numpy (not a dependency of the bot). `tests/technical/test_financial_replay_20261224.py` is skipped without it.

**The archive ticks' clock.** The frozen correction manifest is an hour out between the American and the British clock changes and five
hours out in January and February 2026. On all 565 weekdays with candles, and at the American releases, the stamps are London's
clock less five hours; `financial/market.py lag_seconds` uses that. Research that used the manifest's lag in those weeks compared
prices with the wrong hour's candles.
