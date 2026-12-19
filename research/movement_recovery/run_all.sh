#!/bin/bash
# After the Friday 22:00 UTC close only (owner constraint). Research copy only; nothing under /opt/autobot is written.
set -u
cd "$(dirname "$0")"
WT=../..
now=$(date -u +%s); close=$(date -u -d "2026-12-18 22:05" +%s)
[ $now -lt $close ] && sleep $((close-now))
echo "start $(date -u)"; free -m | head -2
cp -a /opt/autobot/data/candles/GBPUSD/. $WT/data/candles/GBPUSD/
cp -a /opt/autobot/data/ticks/GBPUSD/. $WT/data/ticks/GBPUSD/
PY="nice -n 19 $WT/.venv/bin/python -I"
$PY test_adapters.py 2>&1 | tail -3
$PY study.py diagnosis 2026-12-07T00:00:00+00:00 2026-12-18T22:00:00+00:00
$PY study.py diagnosis_ticks 2026-12-14T00:00:00+00:00 2026-12-18T22:00:00+00:00 --ticks
$PY chart.py diagnosis
$PY chart.py diagnosis_ticks 2026-12-14 2026-12-15 2026-12-16 2026-12-17 2026-12-18
sha256sum PREREGISTRATION.md
$PY study.py holdout 2026-11-16T00:00:00+00:00 2026-11-27T22:00:00+00:00
$PY chart.py holdout
echo "done $(date -u)"
