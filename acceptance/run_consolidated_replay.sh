#!/usr/bin/env bash
# Run sequentially in a newly created output root; no broker connection or live data writes.
set -euo pipefail
if [ "$#" -lt 3 ]; then
    echo "Usage: $0 FROZEN_INPUT_ROOT NEW_OUTPUT_ROOT YYYY-MM-DD [YYYY-MM-DD ...]" >&2
    exit 2
fi
inputs="$(realpath "$1")"
out="$(realpath -m "$2")"
shift 2
if [ ! -d "$inputs/data/candles/GBPUSD" ] || [ ! -d "$inputs/data/ticks/GBPUSD" ]; then
    echo "Missing frozen GBPUSD candles or ticks" >&2
    exit 2
fi
if [ -e "$out" ]; then
    echo "Output root must be new" >&2
    exit 2
fi
case "$out/" in "$inputs/"*) echo "Output root must be separate from inputs" >&2; exit 2;; esac
mkdir -p "$out"
cd "$(dirname "$0")/.."
export ACCEPTANCE_INPUTS="$inputs"
export ACCEPTANCE_WORKERS=1 ACCEPTANCE_NO_REUSE=market_structure.htf:Live.warmed
export ACCEPTANCE_SWITCHES="$PWD/deploy/v115-consolidated.env.example"
unset AUTOBOT_ENTRY_RESEARCH AUTOBOT_ENTRY_REPAIR
for day in "$@"; do
    [[ "$day" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { echo "Invalid date: $day" >&2; exit 2; }
    test -f "$inputs/data/ticks/GBPUSD/$day.csv"
    python -u acceptance/box.py "$out/box-$day" "${day}T00:00:00Z"
    python -u acceptance/replay_strategy_management.py "$out/box-$day" "${day}T00:00:00Z" "${day}T21:00:00Z" "$out/results-$day" --fast --light
done
