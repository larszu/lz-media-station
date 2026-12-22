'use strict';
// Der Waechter der Anzeige (static/display.js) meldet nur, was wirklich fehlt.
// display.js laeuft nur im Browser; hier werden seine beiden Funktionen
// herausgeschnitten und mit nachgestellten Regionen ausgefuehrt.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const quelle = fs.readFileSync(path.join(__dirname, '../../static/display.js'), 'utf8');
const schneide = (name) => {
    const m = new RegExp(`\\n    function ${name}\\([\\s\\S]*?\\n    }\\n`).exec(quelle);
    assert.ok(m, `function ${name} fehlt`);
    return m[0];
};
const MELDUNG = /konnte nicht geladen werden/;

// Was meldet der Waechter 60 s nach dem letzten Laden?
function meldung(regionReihe, ton = { datei: null, paused: true }) {
    return new Function('regionReihe', 'currentAudioFile', 'audioEl', `
        let text = null, leerSeit = null, lastPlayableAt = Date.now() - 60000;
        const letzterKontakt = Date.now(), currentHash = 'x', expectedPlayable = true;
        const zeigeDezent = (t) => { text = t; };
        const touchPlayable = () => { lastPlayableAt = Date.now(); };
        ${schneide('waechter')} ${schneide('spielt')}
        waechter(); return text;`)(regionReihe, ton.datei, ton);
}
const stumm = { src: '', paused: true };

test('laufender Inhalt ist kein Fehler, egal wie lange er schon laeuft', () => {
    assert.strictEqual(meldung([{ typ: 'medien', aktiv: {}, audio: stumm }]), '');
    assert.strictEqual(meldung([{ typ: 'widget', widget: {} }]), '');
    assert.strictEqual(meldung([{ typ: 'medien', aktiv: null, audio: { src: 't.mp3', paused: false } }]), '');
    assert.strictEqual(meldung([], { datei: 't.mp3', paused: false }), '');
});

test('was nicht spielt, wird gemeldet', () => {
    assert.match(meldung([{ typ: 'medien', aktiv: null, audio: stumm }]), MELDUNG);
    assert.match(meldung([{ typ: 'medien', aktiv: {}, gescheitert: true, audio: stumm }]), MELDUNG);
    assert.match(meldung([{ typ: 'widget', widget: null }]), MELDUNG);
    assert.match(meldung([], { datei: 't.mp3', paused: false, error: {} }), MELDUNG);
});
