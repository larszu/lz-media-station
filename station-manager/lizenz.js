// Free/Pro je Station (lizenz.py der Station). Der Manager prueft KEINE
// Lizenzdatei: die Lizenz gilt je Standort und liegt auf der Station; sie
// meldet Edition, gesperrte Funktionen und Bestand in /api/identity.
// Eine Station vor 3.2 meldet nichts davon — dann sperrt der Manager nichts.
'use strict';
const { VERKAUFSBUILD, RELEASE_DATUM } = require('./verkaufsprofil');
function datum(x) {
    if (typeof x !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(x)) return false;
    const t = new Date(x + 'T00:00:00Z');
    return Number.isFinite(t.getTime()) && t.toISOString().slice(0,10) === x;
}
if (VERKAUFSBUILD && !datum(RELEASE_DATUM)) throw Error('Verkaufsbuild ohne gültiges RELEASE_DATUM — nicht starten');

function gesperrt(station, funktion) {
    const l = station && station.lizenz;
    return !!(l && Array.isArray(l.gesperrt) && l.gesperrt.includes(funktion));
}

function imBestand(station, funktion) {
    const b = station && station.lizenz && station.lizenz.bestand;
    return !!(b && b[funktion] > 0);
}

/** Darf der Manager diese Station verwalten (schreiben)? Lesen geht immer. */
function hatGueltigeLizenzMeldung(station) {
    const l = station && station.lizenz;
    return !!(l && l.verkaufsbuild === true && l.lizenzpflicht === true &&
        ['free', 'pro'].includes(l.edition) && Array.isArray(l.gesperrt) &&
        l.gesperrt.every(x => typeof x === 'string') && l.bestand && typeof l.bestand === 'object' && !Array.isArray(l.bestand) &&
        Object.values(l.bestand).every(n => Number.isSafeInteger(n) && n >= 0));
}
// The station verifies its signature and reports the entitlement cutoff. A newer Manager must
// not derive new Pro features from an older station still legitimately reporting Pro.
function managerPro(station, releaseDatum) {
    const l=station && station.lizenz;
    return hatGueltigeLizenzMeldung(station) && l.edition === 'pro' && datum(l.updates_bis) && datum(releaseDatum) && l.updates_bis >= releaseDatum;
}
function verwaltungGesperrt(station, verkauft = VERKAUFSBUILD, releaseDatum = RELEASE_DATUM) {
    if (verkauft) {
        if (!hatGueltigeLizenzMeldung(station)) return true;
        const l = station.lizenz;
        return (!managerPro(station, releaseDatum) || gesperrt(station, 'verwaltung')) && !imBestand(station, 'verwaltung');
    }
    return gesperrt(station, 'verwaltung') && !imBestand(station, 'verwaltung');
}

/** Gruppen und Tags: Vorhandenes bleibt, aendern und entfernen gehen immer;
 *  eine Gruppe oder einen Tag NEU vergeben braucht Pro auf der Station. */
function gruppenErlaubt(station, ordnung, aenderung, verkauft = VERKAUFSBUILD, releaseDatum = RELEASE_DATUM) {
    if (verkauft ? (managerPro(station, releaseDatum) && !gesperrt(station, 'gruppen')) : !gesperrt(station, 'gruppen')) return true;
    const jetzt = ordnung || {};
    if (typeof aenderung.gruppe === 'string' && aenderung.gruppe.trim() && !jetzt.gruppe) return false;
    if (aenderung.tagDazu && !(jetzt.tags || []).includes(String(aenderung.tagDazu).trim())) return false;
    return true;
}

function edition(station) {
    const l = station && station.lizenz;
    return l ? (l.edition === 'pro' ? 'Pro' : 'Free') : null;
}

function istLesen(method, action) {
    // Reject path tricks for the two explicit mutating recovery/preview exceptions.
    return ['GET', 'HEAD', 'OPTIONS'].includes(String(method).toUpperCase()) ||
        ((action === 'lizenz' || action === 'anzeige/screenshot/anfordern') && (method === 'POST' || (action === 'lizenz' && method === 'DELETE')));
}
module.exports = { gesperrt, verwaltungGesperrt, gruppenErlaubt, edition, istLesen, hatGueltigeLizenzMeldung };
