'use strict';
const test = require('node:test');
const assert = require('node:assert');
const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const U = require('../update.js');

const MAC = { plattform: 'darwin', arch: 'arm64' };
const PAKET = Buffer.from('ein Paket '.repeat(5000));
const SHA = crypto.createHash('sha256').update(PAKET).digest('hex');
const NAME = 'LZ.Media.Station.Manager-3.3.0-arm64.dmg';

// Ein kleiner Release-Server; `aendere` verdreht die Antwort je Test.
async function umgebung(t, { aendere = (r) => r, paket = PAKET, status = 200, aktuell = '3.2.2', langsam = false, rechner = MAC, beschaeftigt } = {}) {
    const ordner = fs.mkdtempSync(path.join(os.tmpdir(), 'lz-update-'));
    const aufrufe = [];
    const server = http.createServer((req, res) => {
        aufrufe.push(req.url);
        if (req.url === '/latest') {
            res.writeHead(status);
            return res.end(JSON.stringify(aendere({
                tag_name: 'v3.3.0', published_at: '2027-01-05T10:00:00Z', body: '', draft: false, prerelease: false,
                assets: [{ name: NAME, size: PAKET.length, digest: `sha256:${SHA}`,
                           browser_download_url: `${dateien}v3.3.0/${NAME}` }],
            })));
        }
        res.writeHead(200);
        if (!langsam) return res.end(paket);
        res.write(paket.subarray(0, 1000));
    });
    await new Promise(r => server.listen(0, '127.0.0.1', r));
    const wurzel = `http://127.0.0.1:${server.address().port}/`;
    const dateien = `${wurzel}download/`;
    t.after(() => { server.closeAllConnections(); server.close(); fs.rmSync(ordner, { recursive: true, force: true }); });
    const staende = [];
    const u = U.erzeuge({ aktuell, rechner, beschaeftigt, ordner, hole: fetch, api: `${wurzel}latest`, dateien,
                          melde: (z) => staende.push(z.stand) });
    return { u, ordner, aufrufe, staende, server };
}

test('neuer: vergleicht Zahlen, nicht Text', () => {
    assert.ok(U.neuer('3.10.0', '3.9.9'));
    assert.ok(U.neuer('v4.0.0', '3.9.9'));
    assert.ok(!U.neuer('3.2.2', '3.2.2'));
    assert.ok(!U.neuer('3.2.1', '3.2.2'));
    assert.ok(!U.neuer('4.0.0-beta.1', '3.2.2'));
    assert.ok(!U.neuer('', '3.2.2'));
});

test('jedes System bekommt genau sein Paket', () => {
    const name = (r) => (U.paketFuer('3.2.2', r) || {}).name;
    // Die Namen aus dem echten Release v3.2.2.
    assert.strictEqual(name({ plattform: 'win32', arch: 'x64' }), 'LZ.Media.Station.Manager.Setup.3.2.2.exe');
    assert.strictEqual(name({ plattform: 'win32', arch: 'x64', portabel: true }), 'LZ.Media.Station.Manager.3.2.2.exe');
    assert.strictEqual(name({ plattform: 'darwin', arch: 'arm64' }), 'LZ.Media.Station.Manager-3.2.2-arm64.dmg');
    assert.strictEqual(name({ plattform: 'darwin', arch: 'x64' }), 'LZ.Media.Station.Manager-3.2.2.dmg');
    assert.strictEqual(name({ plattform: 'linux', arch: 'x64' }), 'LZ.Media.Station.Manager-3.2.2.AppImage');
    assert.strictEqual(name({ plattform: 'linux', arch: 'arm64' }), undefined);
});

test('Aenderungen ohne GitHub-Beiwerk', () => {
    assert.strictEqual(U.aenderungen("## What's Changed\n* Neuer Knopf by @larszu in https://github.com/x/y/pull/95\n\n\n**Full Changelog**: https://github.com/x"),
        '• Neuer Knopf');
});

test('Pruefen laedt nichts', async (t) => {
    const { u, aufrufe, ordner } = await umgebung(t);
    const z = await u.pruefen();
    assert.strictEqual(z.stand, 'verfuegbar');
    assert.strictEqual(z.version, '3.3.0');
    assert.strictEqual(z.datum, '2027-01-05');
    assert.deepStrictEqual(aufrufe, ['/latest']);
    assert.deepStrictEqual(fs.readdirSync(ordner), []);
});

test('Laden legt die gepruefte Datei ab, freigeben prueft noch einmal', async (t) => {
    const { u, ordner } = await umgebung(t);
    await u.pruefen();
    const z = await u.laden();
    assert.strictEqual(z.stand, 'geladen');
    assert.deepStrictEqual(fs.readdirSync(ordner), [NAME]);
    assert.deepStrictEqual(await u.freigeben(), { pfad: path.join(ordner, NAME), art: 'dmg' });
});

test('ohne Pruefen und ohne Laden gibt es nichts zu installieren', async (t) => {
    const { u, aufrufe } = await umgebung(t);
    assert.strictEqual((await u.laden()).stand, 'unbekannt');
    assert.strictEqual(await u.freigeben(), null);
    assert.deepStrictEqual(aufrufe, []);
});

test('falsche Pruefsumme: nichts bleibt liegen, die App sagt warum', async (t) => {
    const falsch = Buffer.from(PAKET); falsch[7] ^= 1;
    const { u, ordner } = await umgebung(t, { paket: falsch });
    await u.pruefen();
    const z = await u.laden();
    assert.strictEqual(z.stand, 'verfuegbar');
    assert.match(z.grund, /Prüfsumme/);
    assert.deepStrictEqual(fs.readdirSync(ordner), []);
    assert.strictEqual(await u.freigeben(), null);
});

test('zu kurze und zu lange Dateien fallen durch', async (t) => {
    for (const [paket, grund] of [[PAKET.subarray(0, 100), /unvollständig/], [Buffer.concat([PAKET, PAKET]), /größer/]]) {
        const { u, ordner } = await umgebung(t, { paket });
        await u.pruefen();
        assert.match((await u.laden()).grund, grund);
        assert.deepStrictEqual(fs.readdirSync(ordner), []);
    }
});

test('nach dem Laden veraenderte Datei wird nicht geoeffnet', async (t) => {
    const { u, ordner } = await umgebung(t);
    await u.pruefen(); await u.laden();
    fs.appendFileSync(path.join(ordner, NAME), 'x');
    assert.strictEqual(await u.freigeben(), null);
    assert.strictEqual(u.zustand().stand, 'verfuegbar');
    assert.deepStrictEqual(fs.readdirSync(ordner), []);
});

test('laeuft eine Uebertragung, beendet sich die App fuer das Setup nicht', async (t) => {
    let laeuft = true;
    const name = 'LZ.Media.Station.Manager.Setup.3.3.0.exe';
    const { u, ordner } = await umgebung(t, { rechner: { plattform: 'win32', arch: 'x64' }, beschaeftigt: () => laeuft,
        aendere: (r) => { r.assets[0].name = name; r.assets[0].browser_download_url = r.assets[0].browser_download_url.replace(NAME, name); return r; } });
    await u.pruefen(); await u.laden();
    assert.strictEqual(await u.freigeben(), null);
    assert.strictEqual(u.zustand().stand, 'geladen', 'das Paket bleibt bereit');
    assert.match(u.zustand().grund, /übertragen/);
    assert.strictEqual(u.darfBeenden(), false);
    laeuft = false;
    assert.deepStrictEqual(await u.freigeben(), { pfad: path.join(ordner, name), art: 'setup' });
    assert.strictEqual(u.zustand().grund, null);
});

test('fremde Adresse, fehlende Pruefsumme, falsches Paket: kein Laden aus der App', async (t) => {
    const faelle = [
        (r) => { r.assets[0].browser_download_url = 'https://boese.example/x.dmg'; return r; },
        (r) => { delete r.assets[0].digest; return r; },
        (r) => { r.assets[0].name = 'LZ.Media.Station.Manager-3.3.0.dmg'; return r; },
        (r) => { r.assets = []; return r; },
    ];
    for (const aendere of faelle) {
        const { u, aufrufe } = await umgebung(t, { aendere });
        const z = await u.pruefen();
        assert.strictEqual(z.stand, 'verfuegbar');
        assert.strictEqual(z.datei, null);
        assert.ok(z.hinweis);
        await u.laden();
        assert.deepStrictEqual(aufrufe, ['/latest']);
    }
});

test('Vorabversion und Unsinn sind kein Update', async (t) => {
    for (const aendere of [(r) => ({ ...r, prerelease: true }), (r) => ({ ...r, draft: true }), () => ({}), () => null]) {
        const { u } = await umgebung(t, { aendere });
        assert.strictEqual((await u.pruefen()).stand, 'fehler');
    }
});

test('dieselbe oder eine aeltere Version ist aktuell', async (t) => {
    for (const aktuell of ['3.3.0', '3.4.0']) {
        const { u } = await umgebung(t, { aktuell });
        assert.strictEqual((await u.pruefen()).stand, 'aktuell');
    }
});

test('ohne Netz offline, bei HTTP-Fehler fehlgeschlagen', async (t) => {
    const a = await umgebung(t, { status: 403 });
    const z = await a.u.pruefen();
    assert.strictEqual(z.stand, 'fehler');
    assert.match(z.grund, /403/);
    const b = await umgebung(t);
    b.server.closeAllConnections();
    await new Promise(r => b.server.close(r));
    assert.strictEqual((await b.u.pruefen()).stand, 'offline');
});

test('Abbrechen raeumt auf, danach geht es von vorn', async (t) => {
    const { u, ordner } = await umgebung(t, { langsam: true });
    await u.pruefen();
    const laeuft = u.laden();
    while (!fs.readdirSync(ordner).length) await new Promise(r => setTimeout(r, 10));
    assert.strictEqual((await u.pruefen()).stand, 'laedt');
    u.abbrechen();
    const z = await laeuft;
    assert.strictEqual(z.stand, 'verfuegbar');
    assert.strictEqual(z.grund, null);
    assert.deepStrictEqual(fs.readdirSync(ordner), []);
});

test('vorhandene Dateien werden nicht ueberschrieben', async (t) => {
    const { u, ordner } = await umgebung(t);
    fs.writeFileSync(path.join(ordner, NAME), 'alt');
    await u.pruefen();
    const z = await u.laden();
    assert.strictEqual(path.basename(z.pfad), 'LZ.Media.Station.Manager-3.3.0-arm64-2.dmg');
    assert.strictEqual(fs.readFileSync(path.join(ordner, NAME), 'utf8'), 'alt');
});

test('Geschützter Manager erkennt keine öffentlichen Release-Dateien und kontaktiert GitHub nicht', async () => {
    const u = U.erzeuge({aktuell:'3.3.0',rechner:MAC,ordner:'/tmp/never',hole:()=>{throw new Error('darf nicht aufgerufen werden');},geschuetzt:true});
    const z=await u.pruefen(); assert.strictEqual(z.stand,'fehler'); assert.strictEqual(z.seite,null); assert.match(z.grund,/Geschützter Update-Kanal/);
    assert.strictEqual((await u.laden()).datei,null); assert.strictEqual(await u.freigeben(),null);
});
