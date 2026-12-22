/* Timer bedienen (#54): die Karte unter „Abspielen“.

   Laeuft nach app.js (`el()`, `esc()`, `tr()`) und widgets.js, dessen
   Rechnung (`LZ_WIDGETS.timer`) hier mitbenutzt wird: Karte und Schirm
   zeigen dieselbe Zahl. */
document.addEventListener('DOMContentLoaded', function () {
    'use strict';
    var liste = el('timer-liste'), staende = {}, reihen = '', befehle = 0;
    if (!liste) return;

    function merke(s) { staende[s.id] = { stand: s, wann: performance.now() }; }

    function baue(ids) {
        reihen = ids.join();
        el('card-timer').hidden = !ids.length;
        liste.innerHTML = ids.map(function (id) {
            return '<div class="timer-zeile" data-timer="' + id + '">' +
                '<span class="name">' + id + '</span><span class="zeit"></span>' +
                '<button type="button" class="btn btn-small" data-tue="umschalten"></button>' +
                '<button type="button" class="btn btn-small btn-secondary" data-tue="reset">Zurücksetzen</button>' +
                '<button type="button" class="btn btn-small btn-secondary" data-tue="plus" data-sekunden="-60" aria-label="Eine Minute weniger">−1 min</button>' +
                '<button type="button" class="btn btn-small btn-secondary" data-tue="plus" data-sekunden="60" aria-label="Eine Minute mehr">+1 min</button>' +
                '<input type="number" class="input" min="0" max="5999" step="0.5" aria-label="Dauer in Minuten" placeholder="Minuten">' +
                '<button type="button" class="btn btn-small btn-secondary" data-tue="stellen">Stellen</button></div>';
        }).join('');
    }

    function zeige() {
        if (!window.LZ_WIDGETS) return;       // widgets.js laedt noch
        liste.querySelectorAll('[data-timer]').forEach(function (z) {
            var s = staende[z.dataset.timer];
            if (!s) return;
            var j = LZ_WIDGETS.timer.jetzt(s.stand, (performance.now() - s.wann) / 1000);
            var zeit = z.querySelector('.zeit'), knopf = z.querySelector('[data-tue=umschalten]');
            zeit.textContent = LZ_WIDGETS.timer.text(j.wert);
            zeit.classList.toggle('steht', !s.stand.laeuft);
            zeit.classList.toggle('ende', j.abgelaufen);
            var wort = s.stand.laeuft ? 'Anhalten' : 'Starten';
            if (knopf.dataset.wort !== wort) { knopf.dataset.wort = wort; knopf.textContent = wort; }
        });
    }

    async function hole() {
        var vorher = befehle;
        try {
            var d = await (await fetch('/api/timer')).json();
            if (vorher !== befehle) return;
            d.timer.forEach(merke);
            var ids = d.timer.map(function (t) { return t.id; });
            if (ids.join() !== reihen) baue(ids);
            zeige();
        } catch (e) { /* die Uhr laeuft mit dem letzten Stand weiter */ }
    }

    function melde(text) {
        var fb = el('timer-feedback');
        fb.textContent = text;
        fb.className = 'feedback' + (text ? ' error' : '');
    }

    liste.addEventListener('click', async function (e) {
        var knopf = e.target.closest('[data-tue]');
        if (!knopf) return;
        var zeile = knopf.closest('[data-timer]'), body = {};
        if (knopf.dataset.sekunden) body.sekunden = Number(knopf.dataset.sekunden);
        if (knopf.dataset.tue === 'stellen') {
            // 0 Minuten ist die Stoppuhr: sie zaehlt hoch.
            var min = zeile.querySelector('input').value;
            if (min === '') { melde('Dauer in Minuten eingeben, 0 für eine Stoppuhr.'); return; }
            body = Number(min) > 0 ? { dauer_s: Math.round(min * 60) } : { richtung: 'hoch' };
        }
        befehle++;
        try {
            var r = await fetch('/api/timer/' + zeile.dataset.timer + '/' + knopf.dataset.tue, {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
            });
            var d = await r.json();
            befehle++;                        // Abfragen von unterwegs sind veraltet
            melde(r.ok ? '' : d.error);
            if (r.ok) { merke(d); zeige(); }
        } catch (err) { melde('Station nicht erreichbar'); }
    });

    hole();
    setInterval(function () { if (!document.hidden) hole(); }, 3000);
    setInterval(zeige, 200);
    document.addEventListener('lz-config', hole);      // ein Layout bekam einen Timer
});
