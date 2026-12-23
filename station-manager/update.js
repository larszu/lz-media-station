// Updates des Station Managers in drei getrennten Schritten (#93):
// pruefen — laden — installieren. Jeden loest der Mensch aus; nichts laedt
// still im Hintergrund, und ohne Netz laeuft die App unveraendert weiter.
//
// WAS HIER GEPRUEFT WIRD. Angeboten wird nur das Paket, das zu System,
// Prozessor und Installationsart passt, aus dem offiziellen Release und mit
// genau dem erwarteten Namen. Die Datei muss Groesse und SHA-256 haben, die
// GitHub fuer sie nennt — nach dem Laden und noch einmal direkt vor dem
// Oeffnen. Passt etwas nicht, wird sie geloescht und nichts installiert.
//
// WAS NICHT. Ein vom Hersteller signiertes Manifest gibt es noch nicht; die
// Pruefsumme kommt aus derselben Quelle wie die Datei. Sie schuetzt vor
// kaputten und vertauschten Dateien, nicht vor einem gekaperten GitHub-Konto.
//
// Ohne Electron, damit `node --test` alles gegen einen kleinen Server prueft.
'use strict';
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const REPO = 'larszu/lz-media-station';
const API = `https://api.github.com/repos/${REPO}/releases/latest`;
const DATEIEN = `https://github.com/${REPO}/releases/download/`;
const SEITE = `https://github.com/${REPO}/releases/latest`;
const NAME = 'LZ.Media.Station.Manager';
const GROESSE_MAX = 1024 * 1024 * 1024;

function zerlege(version) {
    const m = /^v?(\d+)\.(\d+)\.(\d+)$/.exec(String(version || '').trim());
    return m ? m.slice(1).map(Number) : null;
}

/** Ist `a` neuer als `b`? Unlesbare und Vorab-Versionen sind nie neuer. */
function neuer(a, b) {
    const x = zerlege(a), y = zerlege(b);
    if (!x || !y) return false;
    for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i];
    return false;
}

/** Welches Paket gehoert auf diesen Rechner? {name, art} oder null. */
function paketFuer(version, { plattform, arch, portabel }) {
    if (plattform === 'win32' && arch === 'x64') {
        return portabel ? { name: `${NAME}.${version}.exe`, art: 'datei' }
                        : { name: `${NAME}.Setup.${version}.exe`, art: 'setup' };
    }
    if (plattform === 'darwin' && arch === 'arm64') return { name: `${NAME}-${version}-arm64.dmg`, art: 'dmg' };
    if (plattform === 'darwin' && arch === 'x64') return { name: `${NAME}-${version}.dmg`, art: 'dmg' };
    if (plattform === 'linux' && arch === 'x64') return { name: `${NAME}-${version}.AppImage`, art: 'datei' };
    return null;
}

/** Der Aenderungstext eines Releases ohne GitHub-Beiwerk. */
function aenderungen(text) {
    return String(text || '').split(/\r?\n/)
        .filter(z => !/^\s*\*\*Full Changelog\*\*/.test(z) && !/^#+\s*What's Changed\s*$/.test(z))
        .map(z => z.replace(/ by @[\w[\]-]+ in https:\/\/\S+$/, '').replace(/^#+\s*/, '').replace(/^\s*[*-]\s+/, '• ').trimEnd())
        .join('\n').replace(/\n{3,}/g, '\n\n').trim().slice(0, 4000);
}

/** Die Antwort von GitHub in das uebersetzen, was die App wissen muss. */
function liesRelease(release, aktuell, rechner, dateien = DATEIEN) {
    if (!release || typeof release !== 'object' || !zerlege(release.tag_name) || release.draft || release.prerelease) {
        throw new Error('Die Antwort nennt keinen gültigen Release');
    }
    const version = zerlege(release.tag_name).join('.');
    const basis = { version, datum: String(release.published_at || '').slice(0, 10) || null,
                    aenderungen: aenderungen(release.body), datei: null, hinweis: null };
    if (!neuer(version, aktuell)) return { ...basis, stand: 'aktuell' };
    const paket = paketFuer(version, rechner);
    if (!paket) return { ...basis, stand: 'verfuegbar', hinweis: 'Für dieses System gibt es kein Paket.' };
    const treffer = (Array.isArray(release.assets) ? release.assets : []).filter(a => a && a.name === paket.name);
    const sha = treffer.length === 1 && /^sha256:([0-9a-f]{64})$/.exec(String(treffer[0].digest || ''));
    const url = treffer.length === 1 ? String(treffer[0].browser_download_url || '') : '';
    const groesse = treffer.length === 1 ? treffer[0].size : 0;
    if (!sha || url !== `${dateien}v${version}/${paket.name}`
        || !Number.isInteger(groesse) || groesse <= 0 || groesse > GROESSE_MAX) {
        return { ...basis, stand: 'verfuegbar', hinweis: 'Das Paket lässt sich nicht prüfen. Bitte über die Release-Seite laden.' };
    }
    return { ...basis, stand: 'verfuegbar', datei: { ...paket, url, groesse, sha256: sha[1] } };
}

function pruefsumme(pfad) {
    return new Promise((resolve, reject) => {
        const h = crypto.createHash('sha256');
        fs.createReadStream(pfad).on('error', reject).on('data', d => h.update(d)).on('end', () => resolve(h.digest('hex')));
    });
}

/** Ein Name im Zielordner, der nichts ueberschreibt. */
function freierPfad(ordner, name) {
    const { name: stamm, ext } = path.parse(name);
    for (let n = 1; ; n++) {
        const p = path.join(ordner, n === 1 ? name : `${stamm}-${n}${ext}`);
        if (!fs.existsSync(p)) return p;
    }
}

/**
 * @param o.aktuell   laufende Version
 * @param o.rechner   {plattform, arch, portabel}
 * @param o.ordner    wohin geladen wird
 * @param o.hole      fetch-Funktion (Electron: net.fetch, kennt den Proxy des Systems)
 * @param o.beschaeftigt  () => true, solange eine Uebertragung laeuft
 * @param o.melde     bekommt den Zustand bei jeder Aenderung
 */
function erzeuge({ aktuell, rechner, ordner, hole, melde = () => {}, beschaeftigt = () => false, api = API, dateien = DATEIEN, geschuetzt = false }) {
    let z = { stand: 'unbekannt', aktuell, seite: geschuetzt ? null : SEITE };
    let pfad = null, abbruch = null;

    const zustand = () => {
        const { datei, ...rest } = z;
        return { ...rest, datei: datei ? { name: datei.name, art: datei.art, groesse: datei.groesse } : null,
                 pfad: z.stand === 'geladen' ? pfad : null };
    };
    const setze = (neu) => { z = { ...z, ...neu }; melde(zustand()); return zustand(); };

    async function pruefen() {
        if (geschuetzt) return setze({ stand: "fehler", grund: "Geschützter Update-Kanal noch nicht verfügbar; bestehende Version bleibt installiert.", seite: null });
        // Ein geladenes oder ladendes Paket bleibt, was es ist.
        if (z.stand === 'laedt' || z.stand === 'geladen') return zustand();
        let r;
        try {
            r = await hole(api, { headers: { Accept: 'application/vnd.github+json', 'User-Agent': 'LZ-Media-Station-Manager' },
                                  signal: AbortSignal.timeout(15000) });
        } catch {
            return setze({ stand: 'offline', grund: null });
        }
        try {
            if (!r.ok) throw new Error(`HTTP ${r.status}`);
            return setze({ grund: null, ...liesRelease(await r.json(), aktuell, rechner, dateien) });
        } catch (e) {
            return setze({ stand: 'fehler', grund: e.message });
        }
    }

    async function laden() {
        const { datei } = z;
        if (z.stand !== 'verfuegbar' || !datei) return zustand();
        const ziel = freierPfad(ordner, datei.name);
        const teil = `${ziel}.teil`;
        abbruch = new AbortController();
        setze({ stand: 'laedt', geladen: 0, grund: null });
        let aus = null;
        try {
            const r = await hole(datei.url, { signal: abbruch.signal });
            if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
            fs.mkdirSync(ordner, { recursive: true });
            aus = await fs.promises.open(teil, 'w');
            const h = crypto.createHash('sha256');
            let geladen = 0, gemeldet = Date.now();
            for await (const stueck of r.body) {
                const b = Buffer.from(stueck);
                geladen += b.length;
                if (geladen > datei.groesse) throw new Error('Die Datei ist größer als angekündigt');
                h.update(b);
                await aus.write(b);
                if (Date.now() - gemeldet > 250) { gemeldet = Date.now(); setze({ geladen }); }
            }
            await aus.close(); aus = null;
            if (geladen !== datei.groesse) throw new Error('Die Datei ist unvollständig');
            if (h.digest('hex') !== datei.sha256) throw new Error('Die Prüfsumme stimmt nicht');
            fs.renameSync(teil, ziel);
            pfad = ziel;
            return setze({ stand: 'geladen', geladen });
        } catch (e) {
            if (aus) await aus.close().catch(() => {});
            fs.rmSync(teil, { force: true });
            return setze({ stand: 'verfuegbar', geladen: 0,
                           grund: abbruch.signal.aborted ? null : e.message });
        } finally {
            abbruch = null;
        }
    }

    const abbrechen = () => { if (abbruch) abbruch.abort(); return true; };

    /** Darf sich die App jetzt beenden? Mitten in einer Uebertragung nicht. */
    function darfBeenden() {
        const frei = !beschaeftigt();
        const grund = frei ? null : 'Gerade werden Dateien an Stationen übertragen. Bitte warte, bis das fertig ist.';
        if (z.stand === 'geladen' && z.grund !== grund) setze({ grund });
        return frei;
    }

    /** Direkt vor dem Oeffnen: ist es noch die geprueft geladene Datei? */
    async function freigeben() {
        if (z.stand !== 'geladen') return null;
        // Nur beim Windows-Setup beendet sich die App von selbst.
        if (z.datei.art === 'setup' && !darfBeenden()) return null;
        let summe = null;
        try { summe = await pruefsumme(pfad); } catch { /* weg oder nicht lesbar */ }
        if (summe === z.datei.sha256) return { pfad, art: z.datei.art };
        if (summe) fs.rmSync(pfad, { force: true });
        pfad = null;
        setze({ stand: 'verfuegbar', geladen: 0, grund: 'Die geladene Datei wurde verändert oder gelöscht. Bitte neu laden.' });
        return null;
    }

    return { pruefen, laden, abbrechen, freigeben, darfBeenden, zustand };
}

module.exports = { erzeuge, liesRelease, neuer, paketFuer, aenderungen, SEITE };
