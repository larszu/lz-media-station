// Update-Dialog. Laeuft nach app.js (el, tr, lies, merke). Zeigt den Zustand
// aus update.js des Hauptprozesses und bietet immer nur den naechsten Schritt
// an: pruefen, dann laden, dann installieren.
(function () {
    'use strict';
    const AUTO = 'lz-manager-update-auto';
    let stand = { stand: 'unbekannt' };
    let nachher = null;   // Text, nachdem der Installer geoeffnet wurde

    const mb = (b) => Math.round((b || 0) / 1e6);
    const knopf = (text, tun) => ({ text, tun });

    function ansicht(z) {
        const d = z.datei;
        switch (z.stand) {
        case 'aktuell': return { text: `Version ${z.aktuell} ist aktuell.`, los: knopf('Erneut prüfen', pruefen) };
        case 'offline': return { text: 'Keine Verbindung zu GitHub. Die App läuft ohne Update normal weiter.', los: knopf('Erneut prüfen', pruefen) };
        case 'fehler': return { text: `Die Prüfung ist fehlgeschlagen: ${z.grund}`, los: knopf('Erneut prüfen', pruefen), seite: !!z.seite };
        case 'verfuegbar': return {
            text: z.datum ? `Version ${z.version} vom ${z.datum} ist verfügbar, installiert ist ${z.aktuell}.`
                          : `Version ${z.version} ist verfügbar, installiert ist ${z.aktuell}.`,
            hinweis: z.grund ? `Das Laden ist fehlgeschlagen: ${z.grund}` : z.hinweis,
            neues: z.aenderungen, los: d && knopf(`Herunterladen (${mb(d.groesse)} MB)`, laden), seite: true };
        case 'laedt': return {
            text: `Lade Version ${z.version}: ${mb(z.geladen)} von ${mb(d.groesse)} MB`,
            balken: 100 * (z.geladen || 0) / d.groesse, los: knopf('Abbrechen', () => window.station.updateAbbrechen()) };
        case 'geladen': return nachher ? { ...nachher, hinweis: z.grund || nachher.hinweis } : {
            text: `Version ${z.version} ist geladen und geprüft.`,
            hinweis: z.grund ? z.grund : d.art === 'setup' ? 'Der Station Manager beendet sich, danach läuft das Installationsprogramm.'
                : d.art === 'dmg' ? 'Es öffnet sich ein Fenster, aus dem du die App in den Ordner „Programme“ ziehst.'
                : 'Die neue Datei liegt im Ordner „Downloads“. Beende die App und starte künftig die neue Datei.',
            los: knopf(d.art === 'datei' ? 'Datei anzeigen' : 'Installieren', installieren) };
        default: return { text: 'Suche nach Updates …' };
        }
    }

    function zeige() {
        const a = ansicht(stand);
        el('update-text').textContent = tr(a.text);
        el('update-hinweis').textContent = a.hinweis ? tr(a.hinweis) : '';
        el('update-neues').hidden = !a.neues;
        el('update-aenderungen').textContent = a.neues || '';
        el('update-balken').hidden = a.balken === undefined;
        el('update-balken').value = a.balken || 0;
        el('update-los').hidden = !a.los;
        if (a.los) { el('update-los').textContent = tr(a.los.text); el('update-los').onclick = a.los.tun; }
        el('update-seite').hidden = !a.seite;
        const neu = ['verfuegbar', 'laedt', 'geladen'].includes(stand.stand);
        el('btn-update').hidden = !neu;
        el('update-oeffnen').textContent = tr(neu ? 'Update ansehen' : 'Auf Updates prüfen');
    }

    async function pruefen() { stand = { ...stand, stand: 'unbekannt' }; zeige(); stand = await window.station.updatePruefen(); zeige(); }
    async function laden() { nachher = null; stand = await window.station.updateLaden(); zeige(); }
    async function installieren() {
        const r = await window.station.updateInstallieren();
        stand = await window.station.updateStand();
        if (r.ok && r.art === 'dmg') {
            nachher = { text: 'Beende die App und ziehe die neue Fassung in den Ordner „Programme“. Stationen, PINs und Gruppen bleiben erhalten.',
                        los: knopf('App beenden', () => window.station.beenden()) };
        } else if (!r.ok && r.fehler) {
            nachher = { text: `Das Paket ließ sich nicht öffnen: ${r.fehler}`, los: knopf('Erneut versuchen', () => { nachher = null; installieren(); }), seite: true };
        }
        zeige();
    }

    async function oeffne() {
        el('update-dialog').classList.remove('hidden');
        el('update-zu').focus();
        if (['unbekannt', 'aktuell', 'offline', 'fehler'].includes(stand.stand)) await pruefen(); else zeige();
    }
    const schliesse = () => el('update-dialog').classList.add('hidden');

    el('btn-update').onclick = oeffne;
    el('update-oeffnen').onclick = oeffne;
    el('update-zu').onclick = schliesse;
    el('update-dialog').addEventListener('keydown', (e) => { if (e.key === 'Escape') schliesse(); });
    el('update-seite').onclick = () => window.station.updateSeite();
    el('update-auto').checked = lies(AUTO, 'an') !== 'aus';
    el('update-auto').onchange = () => merke(AUTO, el('update-auto').checked ? 'an' : 'aus');
    window.station.onUpdate((z) => { stand = z; zeige(); });

    // Beim Start nur nachsehen, nie laden. Klappt es nicht, bleibt es still.
    window.station.updateStand().then((z) => {
        stand = z;
        if (z.installiert && el('update-auto').checked) setTimeout(() => window.station.updatePruefen(), 3000);
    });
})();
