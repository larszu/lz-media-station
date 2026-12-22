'use strict';
// Rechnet die Verwaltung der Station, getestet wird hier, weil dies der eine
// Ort fuer `node --test` im Repo ist.
const test = require('node:test');
const assert = require('node:assert');
const { fenster } = require('../../static/module/led-wand.js');

const kurz = (f) => [f.x, f.y, f.b, f.h];

test('Wand im Bild: ein Bildpunkt ist ein Wandpunkt', () => {
    const f = fenster(768, 384, 1920, 1080, 'mitte');
    assert.deepStrictEqual(kurz(f), [576, 348, 768, 384]);
    assert.strictEqual(f.skala, 1);
    assert.deepStrictEqual(f.prozent, { x: 30, y: 100 * 348 / 1080, w: 40, h: 100 * 384 / 1080 });
    assert.deepStrictEqual(kurz(fenster(768, 384, 1920, 1080, 'ecke')), [0, 0, 768, 384]);
});

test('ungerader Rest: ganze Pixel, nie ueber den Rand', () => {
    const f = fenster(125, 1079, 1920, 1080, 'mitte');
    assert.deepStrictEqual(kurz(f), [897, 0, 125, 1079]);
    assert.ok(f.prozent.x + f.prozent.w <= 100 && f.prozent.y + f.prozent.h <= 100);
});

test('Wand groesser als das Bild: Seitenverhaeltnis bleibt, Skala wird genannt', () => {
    const f = fenster(3840, 1080, 1920, 1080, 'mitte');
    assert.deepStrictEqual(kurz(f), [0, 270, 1920, 540]);
    assert.strictEqual(f.skala, 2);
});

test('Unsinn ergibt nichts', () => {
    for (const x of [[0, 10], [-1, 10], [1.5, 10], [NaN, 10]]) assert.strictEqual(fenster(x[0], x[1], 1920, 1080, 'mitte'), null);
});
