// Rauchtest: der Station Manager laeuft wirklich — Hauptprozess, Preload,
// Fenster, HTTP, eingebettete Verwaltung. `node --test` prueft nur reine
// Logik; ein Electron-Sprung faellt dort nicht auf (#73).
//
//     npm run test:rauch            (Linux ohne Bildschirm: xvfb-run -a npm run test:rauch)
//
// Es geht nichts ins Netz: die mDNS-Suche ist ersetzt, die einzige Station
// ist ein kleiner Server auf 127.0.0.1, und die Daten liegen in einem
// Wegwerf-Ordner — nicht in dem der installierten App.
'use strict';
const { app, BrowserWindow, shell } = require('electron');
const assert = require('node:assert');
const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const Module = require('node:module');
const os = require('node:os');
const path = require('node:path');

const ordner = fs.mkdtempSync(path.join(os.tmpdir(), 'lz-manager-rauch-'));
app.setPath('userData', ordner);
app.setPath('downloads', path.join(ordner, 'downloads'));

// Updates: ein erfundener Release mit einem winzigen Paket; geoeffnet wird nichts.
const update = require('../update.js');
const PAKET = Buffer.alloc(300000, 'LZ');
const paket = update.paketFuer('99.0.0', { plattform: process.platform, arch: process.arch });
const geoeffnet = [];
shell.openPath = async (p) => { geoeffnet.push(p); return ''; };
shell.showItemInFolder = (p) => { geoeffnet.push(p); };
app.quit = () => { geoeffnet.push('quit'); };

const laden = Module._load;
Module._load = function (name, ...rest) {
    if (name === 'bonjour-service') {
        return { Bonjour: class { find() { return { stop() {} }; } destroy() {} } };
    }
    return laden.call(this, name, ...rest);
};

const PIN = '4711';
const gesehen = [];
let laeuft = true;
let hochladen = null;   // haelt die Antwort auf eine Uebertragung fest

const station = http.createServer((req, res) => {
    gesehen.push({ weg: `${req.method} ${req.url}`, manager: req.headers['x-lz-manager'], pin: req.headers['x-lz-pin'] });
    const json = (status, body) => { res.writeHead(status, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(body)); };
    if (req.url === '/admin') { res.writeHead(200, { 'Content-Type': 'text/html' }); return res.end('<title>Verwaltung</title><p id="da">Verwaltung</p>'); }
    if (req.url === '/api/identity') return json(200, { id: 'rauch', name: 'Rauchstation', version: '9.9.9', health: 'ok', health_anzahl: 0 });
    if (req.url === '/api/status') return json(200, { state: laeuft ? 'near' : 'idle', active: laeuft, anzeige: { anzahl: 1, online: 1 } });
    if (req.url === '/api/scene') return json(200, { zone: 'near', layout_id: 'zone-near', layout: { name: 'Nah' } });
    if (req.url === '/latest') {
        return json(200, { tag_name: 'v99.0.0', published_at: '2027-01-05T10:00:00Z', body: '* Neuer Knopf', assets: paket ? [{
            name: paket.name, size: PAKET.length, browser_download_url: `http://127.0.0.1:${station.address().port}/download/v99.0.0/${paket.name}`,
            digest: `sha256:${crypto.createHash('sha256').update(PAKET).digest('hex')}` }] : [] });
    }
    if (req.url.startsWith('/download/')) { res.writeHead(200); return res.end(PAKET); }
    if (req.url.startsWith('/api/upload/')) { req.resume(); hochladen = () => json(200, { ok: true }); return; }
    if (req.url === '/api/layouts') return json(200, { layouts: { 'zone-near': { name: 'Nah' } }, zonen: {} });
    if (req.url === '/api/stop' && req.method === 'POST') {
        if (req.headers['x-lz-pin'] !== PIN) return json(401, { error: 'Anmeldung erforderlich', zugang: 'pin' });
        laeuft = false;
        return json(200, { ok: true });
    }
    return json(404, { error: 'gibt es nicht' });
});

async function warte(bedingung, was, grenze = 30000) {
    const ende = Date.now() + grenze;
    while (Date.now() < ende) {
        if (await bedingung()) return;
        await new Promise(r => setTimeout(r, 100));
    }
    throw new Error(`nicht eingetreten: ${was}`);
}

async function pruefe(port) {
    await warte(() => BrowserWindow.getAllWindows().length === 1, 'Fenster offen');
    const fenster = BrowserWindow.getAllWindows()[0];
    const fehler = [];
    fenster.webContents.on('console-message', (e) => { if (e.level === 'error') fehler.push(e.message); });
    fenster.webContents.on('preload-error', (_e, _pfad, err) => fehler.push(`Preload: ${err.message}`));
    const js = (code) => fenster.webContents.executeJavaScript(code);
    await warte(() => !fenster.webContents.isLoading(), 'Oberflaeche geladen');

    assert.strictEqual(await js('typeof window.station.listStations'), 'function', 'Preload-Bruecke fehlt');
    assert.strictEqual(await js('typeof window.require'), 'undefined', 'Node ist im Fenster erreichbar');
    await warte(() => js('!!document.querySelector(".station")'), 'Kachel der Station');
    await warte(() => js('document.querySelector(".station").textContent.includes("Rauchstation")'), 'Name in der Kachel');
    await warte(() => js('document.querySelector(".station .dot").classList.contains("online")'), 'Station online');
    await warte(() => js('document.getElementById("about-version").textContent.length > 1'), 'Version in „Über“');

    // Stop: die Station verlangt eine PIN, der Dialog fragt, der Aufruf geht noch einmal.
    await js('document.querySelector(".station [data-act=stop]").click()');
    await warte(() => js('!document.getElementById("pin-dialog").classList.contains("hidden")'), 'PIN-Dialog');
    await js(`document.getElementById("pin-wert").value = "${PIN}"; document.getElementById("pin-ok").click()`);
    await warte(() => !laeuft, 'Station angehalten');
    assert.ok(gesehen.some(g => g.weg === 'POST /api/stop' && g.pin === PIN && g.manager), 'PIN oder Kennung fehlt im Aufruf');
    assert.strictEqual(JSON.parse(fs.readFileSync(path.join(ordner, 'pins.json'), 'utf8'))[`127.0.0.1:${port}`], PIN);

    // Die eingebettete Verwaltung (webview).
    await js('document.querySelector(".station [data-act=open]").click()');
    await warte(() => gesehen.some(g => g.weg === 'GET /admin'), 'Verwaltung geholt');
    await warte(() => js('document.getElementById("detail-frame").executeJavaScript("!!document.getElementById(\'da\')").catch(() => false)'), 'Verwaltung sichtbar');
    await js('document.getElementById("detail-close").click()');

    // „App beenden“ nach einem Update wartet auf eine laufende Uebertragung.
    const video = path.join(ordner, 'a.mp4'); fs.writeFileSync(video, 'x');
    await js(`window.station.listStations().then(l => { window.fertig = window.station.uploadTo([l[0].id], 'videos', [${JSON.stringify(video)}]); })`);
    await warte(() => hochladen, 'Uebertragung laeuft');
    await js('window.station.beenden()');
    assert.ok(!geoeffnet.includes('quit'), 'die App hat sich mitten in der Uebertragung beendet');
    hochladen(); await js('window.fertig');
    await js('window.station.beenden()');
    assert.ok(geoeffnet.includes('quit'), 'nach der Uebertragung beendet sie sich nicht');
    geoeffnet.length = 0;

    // Update: jeder Schritt erst auf Knopfdruck.
    const text = () => js('document.getElementById("update-text").textContent');
    assert.ok(!gesehen.some(g => g.weg === 'GET /latest'), 'es wurde ungefragt nach Updates gesucht');
    await js('document.getElementById("update-oeffnen").click()');
    await warte(async () => (await text()).includes('99.0.0'), 'Update gemeldet');
    assert.ok(!gesehen.some(g => g.weg.startsWith('GET /download/')), 'es wurde ungefragt geladen');
    if (paket) {
        await js('document.getElementById("update-los").click()');
        await warte(() => js(`window.station.updateStand().then(z => z.stand === 'geladen')`), 'Update geladen');
        assert.deepStrictEqual(geoeffnet, [], 'es wurde ungefragt installiert');
        await js('document.getElementById("update-los").click()');
        await warte(() => geoeffnet.length > 0, 'Installation angestossen');
        assert.strictEqual(path.basename(geoeffnet[0]), paket.name);
    }
    if (process.env.LZ_RAUCH_BILD) fs.writeFileSync(process.env.LZ_RAUCH_BILD, (await fenster.webContents.capturePage()).toPNG());

    assert.deepStrictEqual(fehler, [], 'Fehler in der Konsole');
}

const schluss = (code) => { try { fs.rmSync(ordner, { recursive: true, force: true }); } catch { /* egal */ } app.exit(code); };
setTimeout(() => { console.error('Rauchtest: Zeit abgelaufen'); schluss(1); }, 120000).unref();

station.listen(0, '127.0.0.1', () => {
    const { port } = station.address();
    fs.writeFileSync(path.join(ordner, 'stations.json'), JSON.stringify([{ host: '127.0.0.1', port }]));
    process.env.LZ_UPDATE_API = `http://127.0.0.1:${port}/latest`;
    // LZ_RAUCH_MAIN: statt des Quelltexts das gepackte Programm pruefen,
    // etwa dist/mac-arm64/….app/Contents/Resources/app.asar/main.js
    require(process.env.LZ_RAUCH_MAIN ? path.resolve(process.env.LZ_RAUCH_MAIN) : '../main.js');
    app.whenReady().then(() => pruefe(port)).then(
        () => { console.log(`Rauchtest: ok (Electron ${process.versions.electron})`); schluss(0); },
        (e) => { console.error('Rauchtest:', e); schluss(1); });
});
