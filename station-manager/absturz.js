// Was der Manager zeigt, wenn der Renderer des Hauptfensters wegbricht
// (`render-process-gone`: Absturz, Speichermangel, vom System beendet).
// Ohne Behandlung bleibt das Fenster leer in der Markenfarbe stehen, und
// niemand sieht, dass die Alarme nicht mehr ankommen. Die Entscheidung steht
// hier als reine Funktion, damit `node --test` sie ohne Electron prueft.
'use strict';

const TEXTE = {
    de: {
        titel: 'LZ Media Station Manager',
        text: 'Das Fenster ist abgestürzt. Die Stationen laufen davon unberührt weiter.',
        grund: 'Ursache',
        neu: 'Neu laden',
        beenden: 'Beenden',
    },
    en: {
        titel: 'LZ Media Station Manager',
        text: 'The window has crashed. The stations keep running unaffected.',
        grund: 'Cause',
        neu: 'Reload',
        beenden: 'Quit',
    },
};

function sprache(locale) {
    return String(locale || '').toLowerCase().startsWith('de') ? 'de' : 'en';
}

// Optionen fuer dialog.showMessageBox, oder null, wenn nichts zu melden ist
// (`clean-exit`: der Renderer wurde regulaer beendet, etwa beim Schliessen).
function meldung(details, locale) {
    if (!details || details.reason === 'clean-exit') return null;
    const t = TEXTE[sprache(locale)];
    return {
        type: 'error',
        title: t.titel,
        message: t.text,
        detail: `${t.grund}: ${details.reason} (exit code ${details.exitCode})`,
        buttons: [t.neu, t.beenden],
        defaultId: 0,
        cancelId: 1,
        noLink: true,
    };
}

module.exports = { meldung, sprache };
