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

test('Geschützter Manager: keine Zahlung aus alten, unvollständigen oder ausgeschalteten Stationen ableiten', () => {
    const mk = (l) => ({lizenz:{verkaufsbuild:true,lizenzpflicht:true,edition:'free',updates_bis:null,gesperrt:['gruppen','verwaltung'],bestand:{},...l}});
    for (const s of [alt, pro, mk({lizenzpflicht:false}), mk({verkaufsbuild:false}), mk({gesperrt:null}), mk({bestand:null})]) {
        assert.strictEqual(verwaltungGesperrt(s,true,'2027-01-01'),true);
        assert.strictEqual(gruppenErlaubt(s,{}, {gruppe:'Neu'},true,'2027-01-01'),false);
        assert.strictEqual(gruppenErlaubt(s,{gruppe:'Alt'}, {gruppe:''},true,'2027-01-01'),true);
    }
    assert.strictEqual(verwaltungGesperrt(mk({bestand:{verwaltung:1}}),true,'2027-01-01'),false);
    assert.strictEqual(verwaltungGesperrt(mk({edition:'pro',gesperrt:[],updates_bis:'2027-01-01'}),true,'2027-01-01'),false);
    assert.strictEqual(gruppenErlaubt(mk({edition:'pro',gesperrt:[],updates_bis:'2027-01-01'}),{}, {gruppe:'Neu'},true,'2027-01-01'),true);
    assert.strictEqual(verwaltungGesperrt(mk({edition:'pro',gesperrt:[],updates_bis:'2026-12-31'}),true,'2027-01-01'),true);
    assert.strictEqual(gruppenErlaubt(mk({edition:'pro',gesperrt:[],updates_bis:'2026-12-31'}),{}, {gruppe:'Neu'},true,'2027-01-01'),false);
    const {istLesen}=require('../lizenz');
    assert.ok(istLesen('GET','config')); assert.ok(istLesen('POST','lizenz')); assert.ok(istLesen('POST','anzeige/screenshot/anfordern'));
    assert.ok(!istLesen('POST','lizenz/../config')); assert.ok(!istLesen('POST','config'));
});
