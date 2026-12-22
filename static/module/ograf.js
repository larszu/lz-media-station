/* OGraf-Grafiken bedienen (#54): die Karte unter „Abspielen“.

   Laeuft nach app.js (`el()`). Je Grafik die einfachen Felder aus ihrem
   JSON-Schema und die Knoepfe. Listen und Unterobjekte lassen sich nur ueber
   HTTP setzen — dafuer braeuchte es einen eigenen Editor je Grafik.

   Namen und Feldtitel kommen aus fremden Dateien: hier wird das DOM gebaut,
   nie HTML zusammengesetzt. */
document.addEventListener('DOMContentLoaded', function () {
    'use strict';
    var liste = el('ograf-liste'), gebaut = '';
    if (!liste) return;
    var EINFACH = { string: 'text', number: 'number', integer: 'number', boolean: 'checkbox' };

    function neu(tag, klasse, text) {
        var e = document.createElement(tag);
        if (klasse) e.className = klasse;
        if (text !== undefined) e.textContent = text;
        return e;
    }

    function feld(g, key, schema) {
        var art = EINFACH[schema.type], g_ = neu('div', 'form-group'), label = neu('label', '', schema.title || schema.label || key);
        var i = neu('input');
        i.type = art;
        i.id = 'ograf-' + g.id + '-' + key;
        i.dataset.feld = key;
        i.dataset.art = schema.type;
        if (art === 'number') i.step = schema.type === 'integer' ? 1 : 'any';
        if (art === 'checkbox') i.checked = !!g.daten[key]; else i.value = g.daten[key] === undefined ? '' : g.daten[key];
        label.htmlFor = i.id;
        g_.append(label, i);
        return g_;
    }

    function knopf(text, haupt, tue) {
        var k = neu('button', 'btn btn-small' + (haupt ? '' : ' btn-secondary'), text);
        k.type = 'button';
        k.addEventListener('click', tue);
        return k;
    }

    function werte(zeile) {
        var daten = {};
        zeile.querySelectorAll('[data-feld]').forEach(function (i) {
            var art = i.dataset.art;
            if (art === 'boolean') daten[i.dataset.feld] = i.checked;
            else if (art === 'string') daten[i.dataset.feld] = i.value;
            else if (i.value !== '') daten[i.dataset.feld] = Number(i.value);
        });
        return daten;
    }

    function grafik(g) {
        var z = neu('div', 'ograf-grafik'), felder = neu('div', 'ograf-felder'), k = neu('div', 'ograf-knoepfe');
        z.dataset.grafik = g.id;
        var titel = neu('h3');
        titel.append(neu('span', '', g.name), neu('span', 'health-punkt ok', 'Auf dem Schirm'));
        z.append(titel, felder, k);
        var alle = g.schema.properties || {};
        Object.keys(alle).forEach(function (key) { if (EINFACH[alle[key].type]) felder.append(feld(g, key, alle[key])); });
        function tue(aktion, body) { return function () { sende(g.id, aktion, body ? body() : {}); }; }
        // Mit Schritt 0, damit ein zweiter Druck nicht ausblendet.
        k.append(knopf('Einblenden', true, tue('play', function () { return { schritt: 0, daten: werte(z) }; })));
        if (g.schritte > 1 || g.schritte === -1) k.append(knopf('Nächster Schritt', false, tue('play')));
        k.append(knopf('Ausblenden', false, tue('stop')));
        if (felder.childElementCount) k.append(knopf('Texte übernehmen', false, tue('update', function () { return { daten: werte(z) }; })));
        // Aktionen mit eigenen Angaben (schema) gehen nur ueber HTTP.
        g.aktionen.forEach(function (a) { if (!a.schema) k.append(knopf(a.name, false, tue('aktion', function () { return { id: a.id }; }))); });
        return z;
    }

    async function sende(id, aktion, body) {
        var fb = el('ograf-feedback'), fehler = '';
        try {
            var r = await fetch('/api/ograf/' + encodeURIComponent(id) + '/' + aktion, {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
            });
            var d = await r.json();
            if (r.ok) zeige(d); else fehler = d.error;
        } catch (e) { fehler = 'Station nicht erreichbar'; }
        fb.textContent = fehler;
        fb.className = 'feedback' + (fehler ? ' error' : '');
    }

    function zeige(g) {
        liste.querySelectorAll('[data-grafik]').forEach(function (z) {
            if (z.dataset.grafik === g.id) z.querySelector('.health-punkt').hidden = !g.an;
        });
    }

    async function hole() {
        try {
            var alle = (await (await fetch('/api/ograf')).json()).grafiken.filter(function (g) { return g.im_layout; });
            // Nur bei anderer Auswahl neu bauen: sonst waere weg, was gerade getippt wird.
            var ids = JSON.stringify(alle.map(function (g) { return g.id; }));
            if (ids !== gebaut) {
                gebaut = ids;
                el('card-ograf').hidden = !alle.length;
                liste.replaceChildren.apply(liste, alle.map(grafik));
            }
            alle.forEach(zeige);
        } catch (e) { /* der letzte Stand bleibt stehen */ }
    }

    hole();
    setInterval(function () { if (!document.hidden) hole(); }, 5000);
    document.addEventListener('lz-config', hole);
});
