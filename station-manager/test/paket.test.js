// Was main.js laedt, muss auch im Installer liegen: eine vergessene Datei
// faellt im Entwicklungsstart nicht auf, die gepackte App startet gar nicht.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const wurzel = path.join(__dirname, '..');
const paket = require('../package.json');

test('jedes eigene Modul von main.js steht in build.files', () => {
    const offen = ['main.js', 'preload.js'];
    const gesehen = new Set();
    while (offen.length) {
        const datei = offen.pop();
        if (gesehen.has(datei)) continue;
        gesehen.add(datei);
        assert.ok(paket.build.files.includes(datei), `${datei} fehlt in build.files`);
        const text = fs.readFileSync(path.join(wurzel, datei), 'utf8');
        for (const m of text.matchAll(/require\('\.\/([^']+)'\)/g)) {
            offen.push(m[1].endsWith('.js') ? m[1] : `${m[1]}.js`);
        }
    }
    assert.ok(gesehen.size > 3);
});
