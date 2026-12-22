#!/bin/bash
# LZ Media Station - Robustes Startskript für Raspberry Pi Kiosk

cd "$(dirname "$0")" || exit 1
echo "[LZ] Starte Media Station..."

# Diese Umgebung hat sich im SSH-Test als stabil erwiesen.
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export WAYLAND_DISPLAY="wayland-0"

# Server zuerst und unabhaengig vom Schirm: Verwaltung und Station Manager
# sollen die Station auch erreichen, wenn kein Bildschirm da ist. Der Waechter
# startet ihn nach einem Absturz neu und laesst einen laufenden in Ruhe.
setsid nohup /bin/bash ./waechter.sh server >>/tmp/lz_waechter.log 2>&1 </dev/null &

# Beim Login kann Autostart vor dem Wayland-Socket laufen.
for i in $(seq 1 30); do
    [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ] && break
    sleep 1
done
if [ ! -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; then
    echo "[LZ] Wayland-Socket nicht verfügbar, Chromium-Start übersprungen."
    # Boot-Race: Session ist oft noch nicht komplett oben. Einmal verzögert neu versuchen.
    nohup /bin/bash -lc "sleep 25; $(cd "$(dirname "$0")" && pwd)/start.sh" >/tmp/lz_retry.log 2>&1 &
    exit 0
fi

# Labwc/pcmanfm Desktop-Session braucht nach dem Wayland-Socket noch ein paar
# Sekunden, bis sie bereit ist und keine Pi-Standarddialoge mehr aufpoppen.
sleep 5

# Pi-Standard-Dialoge entsorgen, damit sie nicht über dem Kiosk landen:
# - pprompt.sh: SSH/Default-Passwort-Warnung
# - piwiz: Welcome-Wizard
# - zenity/yad: generische Modaldialoge der Session
pkill -f 'pprompt'   2>/dev/null || true
pkill -f 'piwiz'     2>/dev/null || true
pkill -f 'zenity'    2>/dev/null || true
pkill -f 'yad'       2>/dev/null || true

# Kiosk-Browser: der Waechter wartet auf den Server, startet Chromium und
# startet ihn neu, wenn er abstuerzt oder sein Tab haengt. Ein schon laufender
# Kiosk wird dabei abgeloest.
setsid nohup /bin/bash ./waechter.sh kiosk >>/tmp/lz_waechter.log 2>&1 </dev/null &
echo "[LZ] Server und Kiosk laufen unter waechter.sh (Log: /tmp/lz_waechter.log)"

exit 0
