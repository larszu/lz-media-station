/* Lizenz-Karte und Pro-Etiketten (Free/Pro, lizenz.py).
   Vorlage: templates/admin/zusatz/95-lizenz.html

   Die Etiketten sind leise: „Pro" an der Ueberschrift der Karten, deren
   Funktion zu Pro gehoert — mit Schloss und „In Pro" nur, wenn die Station
   sie gerade wirklich sperrt (Lizenzpflicht an, keine Lizenz). Versteckt wird
   nichts, und es gibt keine Kaufdialoge. */
(function () {
    'use strict';

    // Ueberschrift -> Funktion (Kennung aus lz-lizenz/katalog/produkte.json).
    // Wo eine Karte Free und Pro mischt, traegt nur die Zwischenueberschrift
    // des Pro-Teils das Etikett.
    var KARTEN = {
        '#card-displays h2': 'bildschirme-unbegrenzt',
        '#card-layouts h2': 'layouts',
        '#card-programm h2': 'wochenprogramm',
        '#card-ausloeser h2': 'ausloeser',
        '#card-multicast h2': 'iptv',
        '#card-zeitsteuerung h2': 'zeitplan',
        '#card-cast h3': 'chromecast',
        '#card-monitor h3:nth-of-type(3)': 'proof-of-play'
    };

    var SCHLOSS = '<svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true" style="vertical-align:-1px">' +
        '<path fill="currentColor" d="M12 2a5 5 0 0 0-5 5v3H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8a2 2 0 0 0-2-2h-1V7a5 5 0 0 0-5-5zm-3 8V7a3 3 0 0 1 6 0v3H9z"/></svg>';

    function sprache() { return (document.documentElement.lang || 'de').slice(0, 2); }

    function feedback(text, cls) {
        var f = el('lizenz-feedback');
        f.textContent = text;
        f.className = 'feedback' + (cls ? ' ' + cls : '');
    }

    function etiketten(z) {
        Object.keys(KARTEN).forEach(function (wahl) {
            var h2 = document.querySelector(wahl);
            if (!h2) return;
            var f = KARTEN[wahl];
            var marke = h2.querySelector('.pro-marke');
            if (!marke) {
                marke = document.createElement('span');
                marke.className = 'badge pro-marke';
                marke.style.marginLeft = '8px';
                h2.appendChild(marke);
            }
            var gesperrt = z.gesperrt.indexOf(f) >= 0;
            var weiter = z.bestand_weiter.indexOf(f) >= 0;
            marke.innerHTML = gesperrt && !weiter ? SCHLOSS + ' <span>In Pro</span>' : '<span>Pro</span>';
            marke.title = gesperrt
                ? (weiter ? tr('Vorhandenes läuft weiter; Neues anlegen braucht Pro.') : tr('In Pro'))
                : tr('Gehört zu Pro');
        });
    }

    function zeige(z) {
        el('lizenz-edition').textContent = z.edition === 'pro' ? 'Pro' : 'Free';
        var meldung = sprache() === 'en' ? z.meldung_en : z.meldung;
        el('lizenz-meldung').textContent = meldung || (z.edition === 'pro' ? '' : tr('Keine Lizenz eingespielt.'));
        el('lizenz-frei').hidden = !!z.lizenzpflicht;
        el('lizenz-entfernen').hidden = z.grund === 'keine';
        el('lizenz-kaufen').href = z.kaufen;
        var b = el('lizenz-bestand');
        if (z.bestand_weiter.length) {
            b.hidden = false;
            b.textContent = tr('Diese Station nutzt Pro-Funktionen aus der Zeit, in der sie frei waren:') + ' ' +
                z.bestand_weiter.map(function (f) { return tr(z.namen[f] || f); }).join(', ') + '. ' +
                tr('Sie laufen weiter und bleiben bearbeitbar; Neues anlegen braucht Pro.');
        } else {
            b.hidden = true;
        }
        etiketten(z);
    }

    async function lade() {
        try {
            var r = await fetch('/api/lizenz');
            if (r.ok) zeige(await r.json());
        } catch (e) { /* still */ }
    }

    window.lizenzEinspielen = async function () {
        var eingabe = el('lizenz-datei');
        if (!eingabe.files || !eingabe.files[0]) { feedback('✗ ' + tr('Erst eine Lizenzdatei wählen'), 'error'); return; }
        var form = new FormData();
        form.append('datei', eingabe.files[0]);
        try {
            var r = await fetch('/api/lizenz', { method: 'POST', body: form });
            var d = await r.json();
            var text = sprache() === 'en' ? (d.meldung_en || d.error) : (d.meldung || d.error);
            feedback((d.ok ? '✓ ' : '✗ ') + tr(text || 'Fehler'), d.ok ? 'success' : 'error');
            if (d.lizenz) zeige(d.lizenz);
            eingabe.value = '';
        } catch (e) {
            feedback('✗ ' + tr('Fehler'), 'error');
        }
    };

    window.lizenzEntfernen = async function () {
        if (!confirm(tr('Lizenz entfernen? Die Station läuft dann als Free; Vorhandenes läuft weiter.'))) return;
        var r = await fetch('/api/lizenz', { method: 'DELETE' });
        var d = await r.json();
        feedback(r.ok ? '✓ ' + tr('Lizenz entfernt') : '✗ ' + tr(d.error || 'Fehler'), r.ok ? 'success' : 'error');
        if (d.lizenz) zeige(d.lizenz);
    };

    document.addEventListener('DOMContentLoaded', function () {
        if (el('card-lizenz')) lade();
    });
})();
