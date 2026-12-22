/* Englisches Woerterbuch der Update-Karte. */
(window.LZ_I18N_EN_EXTRA = window.LZ_I18N_EN_EXTRA || []).push(/*JSON*/{
 "texte": {
  "Installierte Version:": "Installed version:",
  "Update": "Update",
  "Änderungen": "Changes",
  "Installieren": "Install",
  "Auf Updates prüfen": "Check for updates",
  "Release-Seite öffnen": "Open release page",
  "Suche nach Updates …": "Looking for updates …",
  "Die Station antwortet nicht": "The station does not answer",
  "Antwort nicht lesbar": "answer not readable",
  "Keine Verbindung zu GitHub. Die Station läuft normal weiter.": "No connection to GitHub. The station keeps running normally.",
  "Deine Lizenz deckt diese Version nicht ab. Die installierte Version bleibt voll nutzbar.": "Your licence does not cover this version. The installed version stays fully usable.",
  "Diesen Befehl auf dem Pi ausführen, danach die Station neu starten. Einstellungen und Medien bleiben erhalten.": "Run this command on the Pi, then restart the station. Settings and media are kept."
 },
 "muster": [
  [
   "^Version (\\S+) ist aktuell\\.$",
   "Version {1} is up to date."
  ],
  [
   "^Version (\\S+) vom (\\S+) ist verfügbar, installiert ist (\\S+)\\.$",
   "Version {1} of {2} is available, {3} is installed."
  ],
  [
   "^Version (\\S+) ist verfügbar, installiert ist (\\S+)\\.$",
   "Version {1} is available, {2} is installed."
  ],
  [
   "^Die Prüfung ist fehlgeschlagen: (.+)$",
   "The check failed: {1}"
  ]
 ],
 "html": {}
}/*JSON*/);
