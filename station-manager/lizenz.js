// Free/Pro je Station (lizenz.py der Station). Der Manager prueft KEINE
// Lizenzdatei: die Lizenz gilt je Standort und liegt auf der Station; sie
// meldet Edition, gesperrte Funktionen und Bestand in /api/identity.
// Eine Station vor 3.2 meldet nichts davon — dann sperrt der Manager nichts.
'use strict';

function gesperrt(station, funktion) {
    const l = station && station.lizenz;
    return !!(l && Array.isArray(l.gesperrt) && l.gesperrt.includes(funktion));
}

function imBestand(station, funktion) {
    const b = station && station.lizenz && station.lizenz.bestand;
    return !!(b && b[funktion] > 0);
}

/** Darf der Manager diese Station verwalten (schreiben)? Lesen geht immer. */
function verwaltungGesperrt(station) {
    return gesperrt(station, 'verwaltung') && !imBestand(station, 'verwaltung');
}

/** Gruppen und Tags: Vorhandenes bleibt, aendern und entfernen gehen immer;
 *  eine Gruppe oder einen Tag NEU vergeben braucht Pro auf der Station. */
function gruppenErlaubt(station, ordnung, aenderung) {
    if (!gesperrt(station, 'gruppen')) return true;
    const jetzt = ordnung || {};
    if (typeof aenderung.gruppe === 'string' && aenderung.gruppe.trim() && !jetzt.gruppe) return false;
    if (aenderung.tagDazu && !(jetzt.tags || []).includes(String(aenderung.tagDazu).trim())) return false;
    return true;
}

function edition(station) {
    const l = station && station.lizenz;
    return l ? (l.edition === 'pro' ? 'Pro' : 'Free') : null;
}

module.exports = { gesperrt, verwaltungGesperrt, gruppenErlaubt, edition };
