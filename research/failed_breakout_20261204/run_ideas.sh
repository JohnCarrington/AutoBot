#!/bin/bash
cd /home/autobot/research/failed_breakout_20261204
W=/home/autobot/research/missed_opportunities_20261203/watch.sh
systemd-run --user --unit=r7-ideas -p CPUQuota=50% -p MemoryMax=1500M --working-directory=$PWD nice -n 19 /opt/autobot/.venv/bin/python ideas_hist.py 2023-12-31 2026-11-08 ideas.jsonl
sleep 3; $W r7-ideas.service >> watch.txt 2>&1
systemd-run --user --unit=r7-ideas-snap -p CPUQuota=50% -p MemoryMax=1500M --working-directory=$PWD nice -n 19 /opt/autobot/.venv/bin/python ideas_hist.py 2026-11-15 2026-11-29 ideas_snap.jsonl /home/autobot/research/remaining_travel_20261204/snap/candles/GBPUSD
sleep 3; $W r7-ideas-snap.service >> watch.txt 2>&1
echo IDEASDONE >> watch.txt
