#!/bin/zsh
# Runs when the Mac starts / logs in (launchd com.activeetf.catchup, RunAtLoad).
# If a weekday's scheduled update was missed because the Mac was off, run it now:
#   ETF update after 08:30, foreign flows after 16:00 and again after 18:30.
# (Missed times during sleep are run by launchd itself on wake; this covers power-off.)
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
[ "$(date +%u)" -le 5 ] || exit 0
# wait for the network after boot (up to 5 min)
for i in {1..30}; do curl -s -m 5 -o /dev/null https://github.com && break; sleep 10; done
today=$(date +%Y-%m-%d); now=$(date +%H%M)
last() { cat "logs/last_ok_$1" 2>/dev/null || echo "0000-00-00 00:00"; }
echo "--- $(date '+%Y-%m-%d %H:%M') catch-up check (etf last $(last update), supply last $(last supply))" >> logs/update.log
if [ "$now" -ge 0830 ] && [[ "$(last update)" < "$today 08:30" ]]; then
  zsh scripts/run_update.sh catch-up
fi
if { [ "$now" -ge 1830 ] && [[ "$(last supply)" < "$today 18:30" ]]; } || \
   { [ "$now" -ge 1600 ] && [[ "$(last supply)" < "$today 16:00" ]]; }; then
  zsh scripts/run_supply.sh catch-up
fi
