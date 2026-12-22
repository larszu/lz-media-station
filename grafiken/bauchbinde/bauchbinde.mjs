// Vorlage für eine OGraf-Grafik (https://ograf.ebu.io): eine Klasse mit sechs
// Methoden als Vorgabe-Export. Größen in vmin: die Fläche ist die Region.
// Keine Dateien aus dem Netz laden und kein localStorage benutzen — die
// Grafik läuft in einem abgeschotteten Rahmen, auch ohne Internet.
export default class Bauchbinde extends HTMLElement {
    async load({ data }) {
        const wurzel = this.attachShadow({ mode: 'open' });
        wurzel.innerHTML = `<style>
            .bb { position: absolute; left: 5vmin; bottom: 8vmin; max-width: 80vw; padding: 2.4vmin 4vmin;
                  background: #132040; color: #F6F5F0; border-radius: 1.6vmin;
                  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
                  opacity: 0; transform: translateY(4vmin); transition: opacity .4s ease-out, transform .4s ease-out; }
            .bb.an { opacity: 1; transform: none; }
            .bb.sofort { transition: none; }
            .name { font-size: 6vmin; font-weight: 700; line-height: 1.15; }
            .funktion { font-size: 3.4vmin; opacity: .8; }
        </style><div class="bb"><div class="name"></div><div class="funktion"></div></div>`;
        this.kasten = wurzel.querySelector('.bb');
        this.daten = {};
        await this.updateAction({ data });
        return { statusCode: 200 };
    }
    async updateAction({ data }) {
        Object.assign(this.daten, data);
        for (const feld of ['name', 'funktion']) this.kasten.querySelector('.' + feld).textContent = this.daten[feld] ?? '';
        return { statusCode: 200 };
    }
    async playAction({ goto, delta = 1, skipAnimation } = {}) {
        // Ein Schritt: 0 zeigt, alles dahinter blendet aus.
        const ziel = goto ?? (this.schritt ?? -1) + delta;
        this.schritt = ziel >= 1 ? undefined : 0;
        this.zeige(this.schritt === 0, skipAnimation);
        return { statusCode: 200, currentStep: this.schritt };
    }
    async stopAction({ skipAnimation } = {}) {
        this.schritt = undefined;
        this.zeige(false, skipAnimation);
        return { statusCode: 200 };
    }
    async customAction() {
        return { statusCode: 400, statusMessage: 'Keine eigenen Aktionen' };
    }
    async dispose() {
        this.shadowRoot.innerHTML = '';
        return { statusCode: 200 };
    }
    zeige(an, sofort) {
        this.kasten.classList.toggle('sofort', !!sofort);
        void this.kasten.offsetWidth;       // Ausgangsstellung zeichnen, sonst entfällt die Bewegung
        this.kasten.classList.toggle('an', an);
    }
}
