#!/bin/sh
# Hourly prospective record of the trend termination methodologies, then outcome resolution and the daily review.
# Research only: reads the candle store read-only; writes only under ~/research/termination_observation.
# Installed in the autobot user's crontab:  4 * * * * <this file>     (skips itself while the market is closed)
cd "$(dirname "$0")" || exit 1
ulimit -v 3000000
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p "$HOME/research/termination_observation"
LOG="$HOME/research/termination_observation/observe.log"
PY="$HOME/venvs/research-numpy/bin/python"
nice -n 15 "$PY" -W ignore observe.py >> "$LOG" 2>&1
nice -n 15 "$PY" -W ignore score.py >> "$LOG" 2>&1
