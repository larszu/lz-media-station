/* PDF und Praesentationen (templates/admin/_medien.html, api_seiten.py):
   hochladen, in Seitenbilder umsetzen, als Playlist in eine Region legen. */
(function () {
    'use strict';
    if (!el('tab-dokumente')) return;
    var dokumente = [], layouts = {}, laeuft = false;

    function feedback(text, fehler) {
        el('dok-feedback').textContent = text ? (fehler ? '✗ ' : '✓ ') + tr(text) : '';
        el('dok-feedback').className = 'feedback' + (text ? (fehler ? ' error' : ' success') : '');
    }

    async function ruf(methode, pfad, daten, form) {
        var o = { method: methode };
        if (form) o.body = form;
        else if (daten) { o.headers = { 'Content-Type': 'application/json' }; o.body = JSON.stringify(daten); }
        var r = await fetch('/api/seiten/dokument' + pfad, o);
        var d = await r.json();
        if (!r.ok) throw new Error(d.error || r.status);
        return d;
    }

    function ziele() {
        return Object.keys(layouts).map(function (lid) {
            return layouts[lid].regionen.filter(function (r) { return r.typ === 'medien'; }).map(function (r) {
                return '<option value="' + esc(lid + '/' + r.id) + '">' + esc(layouts[lid].name + ' – ' + r.name) + '</option>';
            }).join('');
        }).join('');
    }

    function zeichne() {
        el('list-dokumente').innerHTML = dokumente.map(function (d) {
            var n = d.bilder.length || d.seiten || 0;
            return '<div class="media-item" style="flex-wrap:wrap" data-name="' + esc(d.name) + '">' +
                '<div class="media-info"><span class="media-name">' + esc(d.name) + '</span>' +
                '<span class="media-size">' + n + (n === 1 ? ' Seite' : ' Seiten') + '</span></div>' +
                '<div class="media-actions"><button class="del-btn" data-tun="loeschen" title="Löschen" aria-label="Löschen">✕</button></div>' +
                '<div style="flex:1 0 100%; display:flex; gap:8px; flex-wrap:wrap; align-items:center">' +
                (d.bilder.length
                    ? '<select class="dok-ziel" aria-label="Ziel" style="flex:1; min-width:150px">' + ziele() + '</select>' +
                      '<input class="input dok-dauer" type="number" min="1" max="3600" value="' + d.standard_dauer_s + '" aria-label="Sekunden je Seite" title="Sekunden je Seite" style="width:80px"> <span class="media-size">s je Seite</span>' +
                      '<button class="zone-btn" data-tun="einfuegen">Einfügen</button>'
                    : '<button class="zone-btn" data-tun="umsetzen">Seiten erzeugen</button>') +
                '</div></div>';
        }).join('') || '<div class="empty">Keine Dokumente</div>';
    }

    async function lade() {
        try {
            layouts = (await (await fetch('/api/layouts')).json()).layouts;
            dokumente = await ruf('GET', '');
        } catch (e) { /* still, wie loadAllMedia */ }
        zeichne();
    }

    async function tue(text, fn) {
        if (laeuft) return;
        laeuft = true;
        el('dok-text').textContent = tr(text);
        feedback('');
        try { feedback(await fn()); } catch (e) { feedback(e.message, true); }
        laeuft = false;
        el('dok-text').textContent = '📁 ' + tr('PDF oder Präsentation hochladen');
        await lade();
        loadAllMedia();
    }

    async function umsetzen(name) {
        await ruf('POST', '/' + encodeURIComponent(name) + '/bilder');
        return 'Seiten sind in der Bibliothek';
    }

    function hochladen(datei) {
        if (!datei) return;
        tue('Seiten werden erzeugt …', async function () {
            var form = new FormData();
            form.append('file', datei);
            return umsetzen((await ruf('POST', '', null, form)).name);
        });
    }

    el('list-dokumente').addEventListener('click', function (e) {
        var b = e.target.closest('button[data-tun]');
        if (!b) return;
        var kasten = b.closest('[data-name]'), name = kasten.dataset.name, pfad = '/' + encodeURIComponent(name);
        if (b.dataset.tun === 'umsetzen') tue('Seiten werden erzeugt …', function () { return umsetzen(name); });
        if (b.dataset.tun === 'loeschen' && confirm(tr('Dokument und seine Seiten löschen, auch aus allen Layouts?'))) {
            tue('Einen Moment …', async function () { await ruf('DELETE', pfad); return 'Dokument gelöscht'; });
        }
        if (b.dataset.tun === 'einfuegen') {
            var ziel = kasten.querySelector('.dok-ziel').value.split('/');
            tue('Einen Moment …', async function () {
                await ruf('POST', pfad + '/einfuegen', { layout: ziel[0], region: ziel[1], standard_dauer_s: Number(kasten.querySelector('.dok-dauer').value) });
                return 'Seiten eingefügt';
            });
        }
    });
    var feld = el('dok-upload'), datei = el('dok-datei');
    feld.addEventListener('click', function (e) { if (e.target !== datei) datei.click(); });
    feld.addEventListener('dragover', function (e) { e.preventDefault(); feld.classList.add('dragover'); });
    feld.addEventListener('dragleave', function () { feld.classList.remove('dragover'); });
    feld.addEventListener('drop', function (e) { e.preventDefault(); feld.classList.remove('dragover'); hochladen(e.dataTransfer.files[0]); });
    datei.addEventListener('change', function () { hochladen(datei.files[0]); datei.value = ''; });
    document.addEventListener('lz-layouts', lade);
    lade();
})();
