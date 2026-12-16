// node --test station-manager/test/
// WARUM: Stuerzt der Renderer ab, bleibt ohne Meldung ein leeres Fenster
// stehen, und die Alarme kommen still nicht mehr an.
'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { meldung, sprache } = require('../absturz.js');

test('regulaeres Ende meldet nichts', () => {
    assert.strictEqual(meldung({ reason: 'clean-exit', exitCode: 0 }, 'de'), null);
    assert.strictEqual(meldung(undefined, 'de'), null);
});

test('Absturz bietet Neu laden (Vorgabe) und Beenden', () => {
    const m = meldung({ reason: 'crashed', exitCode: 11 }, 'de-DE');
    assert.deepStrictEqual(m.buttons, ['Neu laden', 'Beenden']);
    assert.strictEqual(m.defaultId, 0);
    assert.strictEqual(m.cancelId, 1);
    assert.match(m.detail, /crashed/);
    assert.match(m.detail, /11/);
});

test('Sprache folgt dem System, Rueckfall Englisch', () => {
    assert.strictEqual(sprache('de-AT'), 'de');
    assert.strictEqual(sprache('fr-FR'), 'en');
    assert.strictEqual(sprache(undefined), 'en');
    assert.deepStrictEqual(meldung({ reason: 'oom', exitCode: 1 }, 'en-US').buttons, ['Reload', 'Quit']);
});
