# GBP/USD profitability research, 25 December 2026
Research only: nothing here is imported by the live service. Plan (fixed before results): PLAN.md. Every trade: results/*.csv; exact configuration and summary: results/*.json.

    PY=~/venvs/research-numpy/bin/python                     # Python 3.12 with numpy
    $PY -m research.profitability.parity                     # must print PARITY OK (approved-rules baseline, 12-17 July 2026)
    $PY -m research.profitability.weeks                      # test periods, from the market only
    $PY -m research.profitability.stage12                    # baselines, currency readings, direction of the price after each signal
    $PY -m research.profitability.stage2_exits EMA_B         # one change at a time; also SG
    $PY -m research.profitability.stage3 EMA_B months        # also SG
    $PY -m research.profitability.filter_test                # currency filters, resampling whole days
    $PY -m research.profitability.stage_ema_six
    $PY -m research.profitability.stage4                     # January 2024 to September 2026 for the one rule promoted
    $PY -m research.profitability.signals                    # ATR trail signals (needs the 22 December study's worktree, b4fe6b8)
    $PY -m research.profitability.stage_trend                # ATR x8 and swing, 2024 to 2026
    Y=2024 $PY -m research.profitability.atr_reconcile       # against the 24 December control
    $PY -m research.profitability.stage_trend2 seen          # and: holdout
    $PY -m research.profitability.holdout_clean

`export.py` made data/inputs.npz once from the recorded feed (~/research/movement_v13_20261225/feed). Inputs stay on the server in
~/research/profitability_20261225/data; their hashes are in results/inputs_sha256.txt. Raw ticks: ~/research/multipair_history_20261225/ticks/<PAIR>/<YYYYMM>.npy,
int64 rows of (UTC milliseconds, bid, offer), prices in tenths of a pip; integrity: results/tick_manifest.csv.
