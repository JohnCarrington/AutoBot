# AutoBot v1.15 — Slow Grind range-exit experiment (26 December 2026)

**Offline experiment only; do not deploy.** Baseline: consolidated candidate ce83969ad76e346d9101bc4d7c626ab6b4d55c7a. No production or candidate branch modified.

## Configurations

Combined: baseline 10-pip SL / 40-pip TP; refuse only Slow Grind when its known Major/Moderate destination near edge is less than 1.5R (15 pips) away; leave absent destination to the existing authority. For an open range-origin Slow Grind trade, trail by 10 pips from +20 pips while the range premise is active; retain any tightened stop after confirmed passage. Close at the next executable tick after a confirmed fresh rejection at that trade’s structural destination. Existing news, daily closure, seven-position aggregate cap, and all other strategy signal/management rules unchanged.

Management only: same trailing and confirmed destination rejection; original admission code restored byte-for-byte. Full replays on dates with effective added room refusals; the other completed combined days have no such refusal or assessment error, so the additional read-only admission gate has no effect and their exact ledgers are reused for this variant. This is not eight newly executed full runs for the management-only variant.

## Results

| Period | Full replay ticks | Baseline pips | Combined pips | Change | Management only pips | Change |
|---|---:|---:|---:|---:|---:|---:|
| benchmark | 378,934 | +787.75 | +753.85 | -33.90 | +777.45 | -10.30 |
| independent | 206,388 | -366.10 | -366.10 | +0.00 | -366.10 | +0.00 |

| UTC date (2025) | Original total | Combined total | Management only total | Slow Grind original | Slow Grind combined | Slow Grind management only | Other strategies exact (combined / management only) |
|---|---:|---:|---:|---:|---:|---:|---|
| 2025-12-15 | -19.85 | +38.55 | +36.05 | -20.80 | +37.60 | +35.10 | yes / yes |
| 2025-12-16 | +211.60 | +119.30 | +145.40 | +155.10 | +62.80 | +88.90 | yes / yes |
| 2025-12-17 | +490.00 | +490.00 | +490.00 | +0.00 | +0.00 | +0.00 | yes / yes |
| 2025-12-18 | +69.30 | +69.30 | +69.30 | +26.80 | +26.80 | +26.80 | yes / yes |
| 2025-12-19 | +36.70 | +36.70 | +36.70 | -10.10 | -10.10 | -10.10 | yes / yes |
| 2025-12-09 | -81.60 | -81.60 | -81.60 | +0.00 | +0.00 | +0.00 | yes / yes |
| 2025-12-10 | -57.30 | -57.30 | -57.30 | +0.00 | +0.00 | +0.00 | yes / yes |
| 2025-12-11 | -227.20 | -227.20 | -227.20 | -20.10 | -20.10 | -20.10 | yes / yes |

The full combined variant replayed 585,322 ticks, checked exact historical tick hashes, verified every opened position closed and peak positions did not exceed seven. Nine December tick capture starts at 05:00 UTC before the entry window. The source is unchanged from acceptance, historical bid/offer fills with spread, daily warm-up, news archive with assumed fetch times, no broker executions. A first 18 Dec concurrent run terminated at start of afternoon due to memory exhaustion; all its partial results were excluded and the date rerun on its own.

## Additional fixed-entry diagnostic (not a full portfolio replay)

Trailing only, with original entry fills, baseline existing exits and trade list fixed while processing genuine recorded ticks and finished-candle context, yielded the following Slow Grind totals. It does not re-evaluate opportunities released by earlier exits or position-cap interactions; no portfolio deployment inference.

| Period | SG before | SG trailing-only after | Change |
|---|---:|---:|---:|
| benchmark | +151.00 | +140.10 | -10.90 |
| independent | -20.10 | -20.10 | +0.00 |

## Evidence and reproduction

To repeat, use a separate worktree at the baseline; apply exactly one patch from this research branch with git apply acceptance/slow_grind_combined_20261226.patch or git apply acceptance/slow_grind_management_only_20261226.patch (copy the patch from this branch into the worktree first). Use the frozen original benchmark and independent input trees and the existing acceptance/run_consolidated_replay.sh with the fresh output root and dates. Never run using production configuration. Both patch checks succeeded. Both variants passed 38 focused regression tests, including the existing management and consolidated policy tests. The old broad regression failures have not been resolved by this experiment.

Evidence JSON includes completed reference and experiment ledgers, and exact comparisons excluding only sequential order-reference labels. No tuning on the independent dates.
