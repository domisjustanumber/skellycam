#!/bin/bash
# script-purpose: local-study (does the screen stay on in a recording and go off after it; reads only, changes no setting)
# Usage: watch_screen_in_recording.sh FOLDER [SECONDS_OF_RECORDING] [SECONDS_AFTER]. The app runs, its window is connected and the
# cameras are open (`python screen_check_api.py connect`). It writes FOLDER/watch.log. The run of ADR-PYJ0 used this script and
# screen_check_api.py with their folders written in the files, and with a count of the server processes in the log.
P=$1; H=$(dirname "$0"); L=$P/watch.log; say() { echo "$(date +%T) $*" >> $L; sync $L; }
inh() { gdbus call --session --dest org.gnome.SessionManager --object-path /org/gnome/SessionManager --method org.gnome.SessionManager.IsInhibited 8 | tr -d '(),'; }
idle() { gdbus call --session --dest org.gnome.Mutter.IdleMonitor --object-path /org/gnome/Mutter/IdleMonitor/Core --method org.gnome.Mutter.IdleMonitor.GetIdletime | grep -oE '[0-9]+' | tail -n 1 | awk '{print int($1/1000)}'; }
S=$(loginctl list-sessions --no-legend | awk '{print $1}' | head -1)
look() { now="block=$(inh) screen=$(cat /sys/class/drm/card*-eDP*/dpms) light=$(cat /sys/class/backlight/*/brightness) $(loginctl show-session $S -p LockedHint)"; i=$(idle); [ "$now" != "$last" ] && say "$now idle ${i}s"; [ "${i:-0}" -lt "${pi:-0}" ] && say "INPUT: idle was ${pi}s, is ${i}s"; pi=$i; last=$now; [ $((n++ % 60)) = 0 ] && say "idle ${i}s"; }
part() { end=$((SECONDS+$1)); while [ $SECONDS -lt $end ]; do look; [ "$2" = off ] && [ "$(cat /sys/class/drm/card*-eDP*/dpms)" = Off ] && return; sleep 5; done; }
say "before the recording"; look
say "$(python3 -I $H/screen_check_api.py start screen_check $P/rec 2>&1 | cut -c1-300)"; sleep 2; look
part ${2:-1080}
say "$(python3 -I $H/screen_check_api.py stop 2>&1 | cut -c1-600)"; for i in 1 2 3 4 5; do look; sleep 1; done
part ${3:-1080} off; sleep 5; look; say "end of the watch"
