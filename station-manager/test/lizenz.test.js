// node --test station-manager/test/
// WARUM: Gruppen sind Pro. Vorhandene Ordnung darf nie verloren gehen oder
// gesperrt werden; nur NEU vergeben braucht Pro — und eine Station ohne
// Lizenzangabe (vor 3.2) sperrt nichts.
'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { gesperrt, verwaltungGesperrt, gruppenErlaubt, edition } = require('../lizenz.js');

const free = { lizenz: { edition: 'free', gesperrt: ['gruppen', 'verwaltung'], bestand: {} } };
const pro = { lizenz: { edition: 'pro', gesperrt: [], bestand: {} } };
const alt = {};

test('alte Station und Pro sperren nichts', () => {
    for (const s of [alt, pro]) {
        assert.strictEqual(gesperrt(s, 'gruppen'), false);
        assert.strictEqual(gruppenErlaubt(s, {}, { gruppe: 'Foyer' }), true);
        assert.strictEqual(verwaltungGesperrt(s), false);
    }
    assert.strictEqual(edition(alt), null);
    assert.strictEqual(edition(pro), 'Pro');
});

test('Free: neue Gruppe und neuer Tag sind gesperrt', () => {
    assert.strictEqual(gruppenErlaubt(free, {}, { gruppe: 'Foyer' }), false);
    assert.strictEqual(gruppenErlaubt(free, { tags: ['a'] }, { tagDazu: 'b' }), false);
});

test('Free: Vorhandenes aendern und entfernen geht', () => {
    assert.strictEqual(gruppenErlaubt(free, { gruppe: 'Foyer' }, { gruppe: 'Eingang' }), true);
    assert.strictEqual(gruppenErlaubt(free, { gruppe: 'Foyer' }, { gruppe: '' }), true);
    assert.strictEqual(gruppenErlaubt(free, { tags: ['a'] }, { tagWeg: 'a' }), true);
    assert.strictEqual(gruppenErlaubt(free, { tags: ['a'] }, { tagDazu: 'a' }), true);
});

test('Verwaltung: Bestand haelt die Station verwaltbar', () => {
    assert.strictEqual(verwaltungGesperrt(free), true);
    const bestand = { lizenz: { ...free.lizenz, bestand: { verwaltung: 1 } } };
    assert.strictEqual(verwaltungGesperrt(bestand), false);
});
