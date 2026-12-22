'use strict';
// Der Takt der Videowand (static/anzeige/widgets.js, #31), als reine Rechnung.
// Liegt hier, weil dies der eine Ort fuer `node --test` im Repo ist.
const test = require('node:test');
const assert = require('node:assert');
const { wand } = require('../../static/anzeige/widgets.js');

const nah = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} statt ${b}`);

test('Abweichung nimmt den kuerzeren Weg um die Schleife', () => {
    nah(wand.abweichung(5, 4.9, 12), 0.1);
    nah(wand.abweichung(0.05, 11.95, 12), 0.1);
    nah(wand.abweichung(11.95, 0.05, 12), -0.1);
    nah(wand.abweichung(6, 0, 12), 6);
});

test('Regel: springen nur bei grossem Versatz, sonst hoechstens 2 %', () => {
    assert.deepStrictEqual(wand.regel(0.5), { springen: true, rate: 1 });
    assert.deepStrictEqual(wand.regel(-0.31), { springen: true, rate: 1 });
    assert.strictEqual(wand.regel(0.2).rate, 1.02);
    assert.strictEqual(wand.regel(-0.2).rate, 0.98);
    nah(wand.regel(0.01).rate, 1.01);
    assert.strictEqual(wand.regel(0.003).rate, 1);
});

test('die Regel laeuft gegen null, auch bei falsch gehender Uhr', () => {
    let d = 0.29;
    for (let i = 0; i < 240; i++) d -= (wand.regel(d).rate - 1 + 50e-6) * 0.25;   // 50 ppm Gangfehler
    assert.ok(Math.abs(d) < 0.005, `Rest ${d}`);
});

test('Uhr: die schnellste Anfrage zaehlt', () => {
    nah(wand.versatz([{ hin: 0, her: 100, station: 1090 }, { hin: 200, her: 204, station: 1202 }]), 1000);
});

test('Kacheln zaehlen zeilenweise, Unsinn wird begrenzt', () => {
    assert.deepStrictEqual([1, 2, 3, 4].map((n) => wand.kachel(n, 2, 2)),
        [{ spalte: 0, reihe: 0 }, { spalte: 1, reihe: 0 }, { spalte: 0, reihe: 1 }, { spalte: 1, reihe: 1 }]);
    assert.deepStrictEqual(wand.kachel(99, 3, 1), { spalte: 2, reihe: 0 });
    assert.deepStrictEqual(wand.kachel(NaN, 3, 1), { spalte: 0, reihe: 0 });
});
