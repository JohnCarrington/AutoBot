#!/bin/bash
# Recreate the read-only data snapshot the replays used (taken 2026-12-01T14:29:14Z), next to the harness scripts.
# Copies from production read-only; then verify against ../evidence/inputs/DATA_SNAPSHOT_SHA256SUMS. Files that grew
# after the snapshot (today's candles, the planner journal) will differ: cut them back to the snapshot time, or use the
# backup of /opt/autobot/data taken at the next maintenance. Nothing here contacts IG or writes to /opt/autobot.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HERE/snap/data"
cd /opt/autobot/data && cp -a candles levels analyser news history planner "$HERE/snap/data/"
mkdir -p "$HERE/snap/data/"{orders,trade_manager,records,safety,trading,control,alerts}
cd "$HERE/snap/data" && sha256sum -c --quiet "$HERE/../evidence/inputs/DATA_SNAPSHOT_SHA256SUMS" || echo "some files differ from the snapshot (see above)"
