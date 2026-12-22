/* Videos fuer den Pi umwandeln (templates/admin/_medien.html, umwandlung.py).
   Fortschritt kommt als `lz-umwandlung` ueber die eine SSE-Verbindung aus app.js. */
(function () {
    'use strict';
    if (!el('umwandlung')) return;
    var gesehen = '';

    function feedback(text) {
        el('umwandlung-feedback').textContent = text ? '✗ ' + tr(text) : '';
        el('umwandlung-feedback').className = 'feedback' + (text ? ' error' : '');
    }

    function knopf(tun, name, text) {
        return '<button class="zone-btn" data-tun="' + tun + '" data-name="' + esc(name) + '">' + text + '</button>';
    }

    function zeile(a) {
        var info = '', knoepfe = '', balken = '';
        if (a.stand === 'wartet') { info = '<span class="media-size">Wartet</span>'; knoepfe = knopf('weg', a.name, 'Abbrechen'); }
        if (a.stand === 'laeuft') {
            info = '<span class="media-size">' + a.prozent + ' %</span>';
            balken = '<div class="progress-bar" style="flex:1 0 100%; margin:0"><div class="progress-fill" style="width:' + a.prozent + '%"></div></div>';
            knoepfe = knopf('weg', a.name, 'Abbrechen');
        }
        if (a.stand === 'fertig') {
            info = '<span class="media-size">' + a.mb_alt + ' MB → ' + a.mb_neu + ' MB</span>';
            knoepfe = '<a class="zone-btn" style="text-decoration:none" target="_blank" rel="noopener" href="/media/videos/' + encodeURIComponent(a.neu) + '">Ansehen</a>' +
                knopf('uebernehmen', a.name, 'Original ersetzen') + knopf('weg', a.name, 'Verwerfen');
        }
        if (a.stand === 'fehler') {
            info = '<span class="media-size">Fehlgeschlagen:</span> <span class="media-size">' + esc(a.fehler || '?') + '</span>';
            knoepfe = knopf('weg', a.name, 'Ausblenden');
        }
        return '<div class="media-item" style="flex-wrap:wrap"><div class="media-info" style="flex:1; min-width:160px"><span class="media-name">' + esc(a.name) + '</span>' + info + '</div>' +
            '<div class="media-actions" style="flex-wrap:wrap; flex-shrink:1">' + knoepfe + '</div>' + balken + '</div>';
    }

    function zeige(d) {
        el('umwandlung').hidden = !d.verfuegbar;
        el('umwandlung-auto').checked = d.automatisch;
        el('umwandlung-liste').innerHTML = d.auftraege.map(zeile).join('');
        // Ist etwas fertig oder weg, hat sich der Ordner geaendert.
        var jetzt = d.auftraege.map(function (a) { return a.name + a.stand; }).join('|');
        if (jetzt !== gesehen) { gesehen = jetzt; loadAllMedia(); }
    }

    async function ruf(methode, pfad, daten) {
        try {
            var r = await fetch('/api/umwandlung' + pfad, daten
                ? { method: methode, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(daten) }
                : { method: methode });
            var d = await r.json();
            feedback(r.ok ? '' : d.error || 'Fehler');
            if (r.ok) zeige(d);
        } catch (e) { feedback('Fehler'); }
    }

    function fuelle() {
        var wahl = el('umwandlung-video'), vorher = wahl.value;
        wahl.innerHTML = allMedia.videos.map(function (f) { return '<option>' + esc(f.name) + '</option>'; }).join('');
        if (vorher) wahl.value = vorher;
    }

    el('umwandlung-liste').addEventListener('click', function (e) {
        var b = e.target.closest('button[data-tun]');
        if (!b) return;
        var pfad = '/' + encodeURIComponent(b.dataset.name);
        if (b.dataset.tun === 'weg') return ruf('DELETE', pfad);
        if (confirm(tr('Original löschen und überall durch das umgewandelte Video ersetzen?'))) ruf('POST', pfad + '/uebernehmen');
    });
    el('umwandlung-start').onclick = function () {
        if (el('umwandlung-video').value) ruf('POST', '/' + encodeURIComponent(el('umwandlung-video').value));
    };
    el('umwandlung-auto').onchange = function () { ruf('PUT', '', { automatisch: this.checked }); };
    new MutationObserver(fuelle).observe(el('list-videos'), { childList: true });
    document.addEventListener('lz-umwandlung', function (e) { zeige(e.detail); });
    ruf('GET', '');
})();
