#!/bin/bash
# watchdog: kill the replay scope if production's available memory falls under 1200 MB or a 5m candle is stored late (>60 s after its 5-minute mark)
scope=$1
while systemctl --user is-active -q "$scope"; do
  av=$(free -m | awk '/Mem:/{print $7}')
  if [ "$av" -lt 1200 ]; then echo "$(date -u +%T) KILL: available ${av} MB"; systemctl --user kill -s KILL "$scope"; break; fi
  s=$(( $(date +%s) % 300 ))
  if [ $s -gt 75 ] && [ $s -lt 90 ]; then
    last=$(journalctl -u autobot-prices --since "-90s" --no-pager -q 2>/dev/null | grep -c "Stored 5m")
    if [ "$last" -eq 0 ] && [ "$(date -u +%u)" -le 5 ]; then echo "$(date -u +%T) KILL: no 5m candle stored at the last mark"; systemctl --user kill -s KILL "$scope"; break; fi
  fi
  sleep 5
done
