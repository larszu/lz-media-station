#!/bin/bash
# LZ Media Station - Waechter fuer Server und Kiosk-Browser (#77)
#
#   waechter.sh server    haelt main.py am Laufen
#   waechter.sh kiosk     haelt Chromium im Vollbild am Laufen
#   waechter.sh stop      beendet beide Waechter samt Server und Kiosk
#
# WARUM EIN SKRIPT UND KEIN SYSTEMD-DIENST. start.sh startete beides genau
# einmal beim Anmelden. Endete der Server oder stuerzte Chromium ab, blieb die
# Station bis zur naechsten Anmeldung tot. Der Waechter kommt mit dem normalen
# Update auf die Station, ohne dass die Einrichtung (install_pi.sh) etwas an
# laufenden Installationen umstellt. Wer den Dienst lz-media-station.service
# eingerichtet hat, behaelt ihn: antwortet die Station schon, startet der
# Waechter keinen zweiten Server.
#
# EIN HAENGENDER TAB ist kein beendeter Browser: stuerzt nur der Tab ab, laeuft
# Chromium mit einer Fehlerseite weiter. Der Server merkt das daran, dass der
# Browser auf diesem Geraet verstummt (/api/betrieb/kiosk), der Waechter fragt
# ihn und startet den Browser neu. Wer am Geraet die Verwaltung offen hat,
# wird dabei nicht unterbrochen.

cd "$(dirname "$0")" || exit 1

ART="${1:-}"
LAUF="${LZ_LAUF_DIR:-${XDG_RUNTIME_DIR:-/tmp}}"
LOG="${LZ_LOG_DIR:-/tmp}"
PAUSE_MIN="${LZ_PAUSE_MIN:-5}"      # Sekunden bis zum Neustart
PAUSE_MAX="${LZ_PAUSE_MAX:-60}"     # Obergrenze, wenn es immer wieder sofort scheitert
STABIL="${LZ_STABIL:-30}"           # so lange gelaufen = kein Dauerabsturz
PORT="$(sed -n 's/.*"web_port": *\([0-9][0-9]*\).*/\1/p' config.json 2>/dev/null | head -1)"
URL="${LZ_URL:-http://127.0.0.1:${PORT:-5000}}"
PROFIL="${HOME}/.lz-chromium-profile"
KIND=""

erreichbar() { curl -fsS -m 5 "$URL/api/status" >/dev/null 2>&1; }
haengt()     { curl -fsS -m 5 "$URL/api/betrieb/kiosk" 2>/dev/null | grep -q '"haengt": *true'; }
melde()      { echo "$(date '+%F %T') [Waechter $ART] $1"; }

# Schlafen, das sich von einem Signal unterbrechen laesst.
schlafe() { sleep "$1" & wait $! 2>/dev/null; }

pidfile() { echo "$LAUF/lz-waechter-$1.pid"; }

# Laeuft unter der gemerkten Nummer noch ein Waechter? Nummern werden wieder
# vergeben, deshalb zaehlt nur ein Prozess, der auch so heisst.
lebt() {
    local p
    p="$(cat "$(pidfile "$1")" 2>/dev/null)" || return 1
    [ -n "$p" ] && ps -p "$p" -o args= 2>/dev/null | grep -q "waechter.sh $1"
}

beende_waechter() {
    lebt "$1" || { rm -f "$(pidfile "$1")"; return 0; }
    local p i
    p="$(cat "$(pidfile "$1")")"
    kill "$p" 2>/dev/null
    for i in 1 2 3 4 5 6 7 8 9 10; do
        kill -0 "$p" 2>/dev/null || break
        sleep 1
    done
    rm -f "$(pidfile "$1")"
}

beende_kind() {
    [ -n "$KIND" ] || return 0
    kill "$KIND" 2>/dev/null
    local i
    for i in 1 2 3 4 5; do
        kill -0 "$KIND" 2>/dev/null || break
        sleep 1
    done
    kill -9 "$KIND" 2>/dev/null
    wait "$KIND" 2>/dev/null
    KIND=""
}

aufraeumen() {
    trap - TERM INT
    beende_kind
    [ "$(cat "$(pidfile "$ART")" 2>/dev/null)" = "$$" ] && rm -f "$(pidfile "$ART")"
    exit 0
}

# Das Log des letzten Laufs bleibt als .alt liegen: ohne das waere nach dem
# Neustart genau die Meldung weg, die den Absturz erklaert.
neues_log() { [ -f "$1" ] && mv -f "$1" "$1.alt"; : > "$1"; }

starte_server() {
    neues_log "$LOG/lz_main.log"
    "${LZ_PYTHON:-python3}" main.py >"$LOG/lz_main.log" 2>&1 </dev/null &
    KIND=$!
}

finde_browser() {
    if [ -n "${LZ_CHROME:-}" ]; then echo "$LZ_CHROME"
    # Chromium direkt aus /usr/lib/chromium starten, um den chromium-browser
    # Wrapper und dessen /etc/chromium.d/* Flags zu umgehen, die auf Pi/Wayland
    # zu grauem Renderer-Bild führen (--enable-gpu-rasterization,
    # --use-angle=gles, --force-renderer-accessibility,
    # --enable-remote-extensions). Wir setzen nur die Flags, die wir wollen.
    elif [ -x /usr/lib/chromium/chromium ]; then echo /usr/lib/chromium/chromium
    else command -v chromium || command -v chromium-browser
    fi
}

starte_kiosk() {
    neues_log "$LOG/chromium.log"
    # Ein Rest des alten Laufs haelt das Profil fest; der neue Start gaebe
    # seine Adresse nur dorthin ab und waere sofort wieder zu Ende.
    pkill -f -- "--user-data-dir=$PROFIL" >/dev/null 2>&1
    unset CHROMIUM_FLAGS
    mkdir -p "$PROFIL"
    "$BROWSER" \
        --ozone-platform=wayland \
        --enable-features=UseOzonePlatform \
        --kiosk \
        --start-fullscreen \
        --noerrdialogs \
        --disable-infobars \
        --disable-session-crashed-bubble \
        --disable-features=Translate,TranslateUI,MediaRouter,DialMediaRouteProvider \
        --disable-translate \
        --lang=de-DE \
        --password-store=basic \
        --use-mock-keychain \
        --no-first-run \
        --no-default-browser-check \
        --disable-component-update \
        --disable-background-networking \
        --autoplay-policy=no-user-gesture-required \
        --user-data-dir="$PROFIL" \
        --disable-gpu-driver-bug-workarounds \
        "http://localhost:${PORT:-5000}/" \
        </dev/null >"$LOG/chromium.log" 2>&1 &
    KIND=$!
}

schleife() {
    local pause="$PAUSE_MIN" seit lief
    while :; do
        if [ "$ART" = server ]; then
            # Antwortet schon jemand (Dienst, von Hand gestartet): nur zusehen.
            if erreichbar; then schlafe "$PAUSE_MIN"; continue; fi
        else
            # Ohne Server zeigte Chromium seine eigene Fehlerseite und bliebe dort.
            until erreichbar; do schlafe 2; done
        fi
        seit=$SECONDS
        "starte_$ART"
        melde "gestartet (Prozess $KIND)"
        while kill -0 "$KIND" 2>/dev/null; do
            if [ "$ART" = kiosk ] && haengt; then
                melde "der Browser meldet sich nicht mehr - Neustart"
                beende_kind
                break
            fi
            schlafe "$PAUSE_MIN"
        done
        [ -n "$KIND" ] && wait "$KIND" 2>/dev/null
        KIND=""
        # Scheitert es immer wieder sofort, wird die Pause laenger - sonst
        # dreht ein kaputter Stand den Pi heiss.
        lief=$((SECONDS - seit))
        [ "$lief" -ge "$STABIL" ] && pause="$PAUSE_MIN"
        melde "nach $lief s beendet, naechster Versuch in $pause s"
        schlafe "$pause"
        if [ "$lief" -lt "$STABIL" ]; then
            pause=$((pause * 2))
            [ "$pause" -gt "$PAUSE_MAX" ] && pause="$PAUSE_MAX"
        fi
    done
}

case "$ART" in
    server)
        lebt server && exit 0
        ;;
    kiosk)
        BROWSER="$(finde_browser)"
        [ -n "$BROWSER" ] || { melde "Chromium nicht gefunden."; exit 1; }
        # Ein neuer Aufruf (Desktop-Symbol, neue Anmeldung) loest den alten ab.
        beende_waechter kiosk
        ;;
    stop)
        beende_waechter kiosk
        beende_waechter server
        exit 0
        ;;
    *)
        echo "Aufruf: waechter.sh server|kiosk|stop" >&2
        exit 2
        ;;
esac

echo "$$" > "$(pidfile "$ART")"
trap aufraeumen TERM INT
schleife
