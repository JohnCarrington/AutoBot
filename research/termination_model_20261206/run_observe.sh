#!/bin/sh
# Hourly prospective record of the termination model (research only; read-only on the candle store; writes only under
# ~/research/termination_observation). Suggested crontab (owner's decision):  4 * * * 0-5 <this file>
cd "$(dirname "$0")" || exit 1
ulimit -v 2500000
exec nice -n 15 "$HOME/venvs/research-numpy/bin/python" -W ignore observe.py >> "$HOME/research/termination_observation/observe.log" 2>&1
