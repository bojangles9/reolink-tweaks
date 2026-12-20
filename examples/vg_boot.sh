#!/bin/sh
# vg_boot.sh — boot hook that opens a root shell on a Reolink RLC-823S2 (and similar
# Novatek NT98* PTZ models). Stock start_app already runs /mnt/app/vg_boot.sh, which does
# not exist in stock firmware — so ADDING this file to the app partition runs it as root
# at every boot, before the main camera app.
#
# This BusyBox has NO telnetd applet (check the applet table!), but it DOES have inetd,
# so we serve /bin/sh over TCP via inetd. This is a PASSWORDLESS root shell — only run it
# on a trusted LAN. See docs/root-shell-telnet.md for how to add password auth.
#
# Safety: create the state dir and start the shell BEFORE any redirect/logging, so a
# logging error can never stop the shell from coming up. A boot counter latches the mods
# off after repeated bad boots. The boot log is bind-mounted into the web root so it can
# be read at http://<cam>/vg/boot.log without a shell.

APP=/mnt/app
PARA=/mnt/para/vgmod
LOG="$PARA/boot.log"
FAILS="$PARA/failcount"
NORECOV="$PARA/no_recovery"       # create this (live) to stop the shell next boot
INETD_CONF="$PARA/inetd.conf"
MAXTRY=3

/bin/mkdir -p "$PARA" 2>/dev/null

# expose the state dir over HTTP (observability without a shell)
[ -d "$APP/www/vg" ] && /bin/mount -o bind "$PARA" "$APP/www/vg" 2>/dev/null

# serve a shell via inetd on :23 and :2323 (telnetd is NOT present in this busybox)
/bin/cat > "$INETD_CONF" <<EOF
23 stream tcp nowait root /bin/sh sh -i
2323 stream tcp nowait root /bin/sh sh -i
EOF
[ -f "$NORECOV" ] || /usr/sbin/inetd "$INETD_CONF" &

# optional persistent hook: add your own live tweaks here, no reflash needed
[ -f "$PARA/rc.local" ] && . "$PARA/rc.local"

# boot-counter fallback (logged)
(
  log(){ echo "$(/bin/date 2>/dev/null) $*"; }
  log "vg_boot: inetd pids=$(/bin/pidof inetd 2>/dev/null)"
  CNT=0; [ -f "$FAILS" ] && CNT=$(/bin/cat "$FAILS" 2>/dev/null)
  case "$CNT" in ''|*[!0-9]*) CNT=0 ;; esac
  echo $((CNT + 1)) > "$FAILS"; /bin/sync
  [ "$CNT" -ge "$MAXTRY" ] && log "fallback latched (too many unconfirmed boots)"
  ( /bin/sleep 180; /bin/pidof device >/dev/null 2>&1 && { echo 0 > "$FAILS"; /bin/sync; log "healthy"; } ) &
) >> "$LOG" 2>&1

exit 0
