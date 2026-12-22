/* LED-Wand: welcher Ausschnitt der Ausgabe landet auf der Wand? (#53)

   Ein LED-Prozessor bekommt ein volles Videobild (z. B. 1920x1080) und
   schneidet daraus das Fenster, das die Wand zeigt. Zeigt die Region des
   Layouts genau dieses Fenster, wird nichts skaliert: ein Bildpunkt der
   Station ist ein Bildpunkt der Wand. Hier wird nur gerechnet; die Zahlen
   traegt man im Prozessor selbst ein. */
(function (wurzel) {
    'use strict';

    /** Fenster in Pixeln und Prozent, `skala` = Wandpixel je Bildpixel.
        null, wenn eine Angabe keine positive ganze Zahl ist. */
    function fenster(wandB, wandH, ausB, ausH, lage) {
        if (![wandB, wandH, ausB, ausH].every(function (n) { return Number.isInteger(n) && n > 0; })) return null;
        // Passt die Wand nicht ins Bild, wird das groesste Fenster im selben
        // Seitenverhaeltnis genommen; hochrechnen muss dann der Prozessor.
        var skala = Math.max(1, wandB / ausB, wandH / ausH);
        var b = Math.min(ausB, Math.round(wandB / skala)), h = Math.min(ausH, Math.round(wandH / skala));
        var mitte = lage === 'mitte';
        var x = mitte ? Math.floor((ausB - b) / 2) : 0, y = mitte ? Math.floor((ausH - h) / 2) : 0;
        return { x: x, y: y, b: b, h: h, skala: skala,
                 prozent: { x: 100 * x / ausB, y: 100 * y / ausH, w: 100 * b / ausB, h: 100 * h / ausH } };
    }

    if (typeof module !== 'undefined' && module.exports) { module.exports = { fenster: fenster }; return; }
    wurzel.LZ_LED = { fenster: fenster };
    if (!el('led-wand')) return;

    function rechne() {
        var aus = el('led-ausgabe').value.split('x').map(Number);
        var f = fenster(Number(el('led-b').value), Number(el('led-h').value), aus[0], aus[1], el('led-lage').value);
        el('led-uebernehmen').disabled = !f;
        el('led-ergebnis').textContent = f
            ? tr('Im LED-Prozessor: X ' + f.x + ', Y ' + f.y + ', Breite ' + f.b + ', Höhe ' + f.h) : '';
        el('led-skala').hidden = !f || f.skala === 1;
        return f;
    }
    ['led-b', 'led-h', 'led-ausgabe', 'led-lage'].forEach(function (id) { el(id).addEventListener('input', rechne); });
    el('led-uebernehmen').onclick = function () {
        var f = rechne();
        if (f) LZ_EDITOR.geoGenau(f.prozent);
    };
    rechne();
})(typeof window === 'undefined' ? this : window);
