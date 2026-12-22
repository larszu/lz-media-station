/* Update-Karte (templates/admin/zusatz/96-update.html): sieht auf Knopfdruck
   nach einer neueren Fassung. Installiert wird auf dem Pi, nie von hier. */
(function () {
    'use strict';
    if (!el('card-update')) return;

    function text(d) {
        switch (d.stand) {
        case 'aktuell': return 'Version ' + d.aktuell + ' ist aktuell.';
        case 'verfuegbar': return d.datum
            ? 'Version ' + d.version + ' vom ' + d.datum + ' ist verfügbar, installiert ist ' + d.aktuell + '.'
            : 'Version ' + d.version + ' ist verfügbar, installiert ist ' + d.aktuell + '.';
        case 'offline': return 'Keine Verbindung zu GitHub. Die Station läuft normal weiter.';
        default: return 'Die Prüfung ist fehlgeschlagen: ' + (d.grund || d.error || '?');
        }
    }

    el('update-pruefen').onclick = async function () {
        this.disabled = true;
        el('update-stand').textContent = tr('Suche nach Updates …');
        var d;
        try {
            d = await (await fetch('/api/update/pruefen', { method: 'POST' })).json();
        } catch (e) {
            d = { stand: 'fehler', grund: tr('Die Station antwortet nicht') };
        }
        this.disabled = false;
        el('update-stand').textContent = tr(text(d));
        el('update-neu').hidden = d.stand !== 'verfuegbar';
        el('update-lizenz').hidden = d.stand !== 'verfuegbar' || d.lizenz_deckt;
        if (d.stand !== 'verfuegbar') return;
        el('update-aenderungen').textContent = d.aenderungen || '–';
        el('update-befehl').textContent = d.befehl;
        el('update-seite').href = d.seite;
    };
})();
