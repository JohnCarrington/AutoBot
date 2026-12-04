#!/bin/bash
cd /home/autobot/research/trend_exhaustion_20261204
until ! systemctl --user is-active -q r6-states; do sleep 30; done
systemd-run --user --unit=r6-snap -p CPUQuota=50% -p MemoryMax=1500M --working-directory=$PWD nice -n 19 /opt/autobot/.venv/bin/python states_hist.py 2026-11-15 2026-11-29 states_snap.jsonl /home/autobot/research/remaining_travel_20261204/snap/candles/GBPUSD
sleep 3; /home/autobot/research/missed_opportunities_20261203/watch.sh r6-snap.service >> watch.txt 2>&1
echo SNAPDONE >> watch.txt
