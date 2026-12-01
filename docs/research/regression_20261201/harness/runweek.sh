#!/bin/bash
cd "$(dirname "$0")"
P=/opt/autobot/.venv/bin/python
for n in "$@"; do nice -n 19 $P -I -B run.py sb/$n sb/$n/switches.env 2026-11-23T00:00:00Z 2026-11-27T21:00:00Z out_$n.json > log_$n.txt 2>&1; echo "$n done: $(tail -1 log_$n.txt)"; done
