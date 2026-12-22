/* Chromecast-Diagnose (#53): der Knopf neben der Suche.

   Laeuft nach app.js, nutzt dessen `el()`, `esc()`, `gewaehlteDatei()`,
   `castMeldung()` und `castModelle`. Die Pruefungen und ihre Texte kommen von
   /api/cast/diagnose (cast_diagnose.py). */
document.addEventListener('DOMContentLoaded', function () {
    'use strict';
    var knopf = el('btn-cast-diagnose');
    if (!knopf) return;
    knopf.addEventListener('click', async function () {
        var ip = el('cast-ip').value.trim(), liste = el('cast-diagnose');
        if (!ip) { castMeldung('Keine Chromecast-IP — suchen oder eintragen.', true); return; }
        var datei = gewaehlteDatei() || {};
        liste.innerHTML = '';
        knopf.disabled = true;
        castMeldung('Prüfe den Chromecast …');
        try {
            var r = await fetch('/api/cast/diagnose', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ ip: ip, datei: datei.name, media_type: datei.media_type, modell: castModelle[ip] })
            });
            var d = await r.json();
            castMeldung(r.ok ? '' : d.error, !r.ok);
            liste.innerHTML = (d.schritte || []).map(function (s) {
                return '<div class="health-befund ' + s.stufe + '">' + esc(s.text) + '</div>';
            }).join('');
        } catch (e) {
            castMeldung('Station nicht erreichbar', true);
        }
        knopf.disabled = false;
    });
});
