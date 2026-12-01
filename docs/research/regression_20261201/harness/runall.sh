#!/bin/bash
cd "$(dirname "$0")"
P=/opt/autobot/.venv/bin/python
run(){ nice -n 19 $P -I -B run.py sb/$1 sb/$1/switches.env $2 $3 out_$1$4.json > log_$1$4.txt 2>&1; echo "$1$4 done: $(tail -1 log_$1$4.txt)"; }
for n in "$@"; do run $n 2026-11-30T00:00:00Z 2026-12-01T14:25:00Z ""; done
wait
