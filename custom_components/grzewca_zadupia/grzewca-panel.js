class GrzewcaPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  set hass(hass) {
    this._hass = hass;
    // Aktualizacja przy zmianie stanu HA
    this.render();
  }

  connectedCallback() {
    // Wywoływane automatycznie gdy przeglądarka wstawia element do strony
    this.render();
  }

  render() {
    if (!this.shadowRoot) return;
    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          height: 100%;
          min-height: 100vh;
          background-color: var(--primary-background-color, #fafafa);
          color: var(--primary-text-color, #212121);
          padding: 24px;
          box-sizing: border-box;
          font-family: Roboto, sans-serif;
        }
        .card {
          background-color: var(--card-background-color, #ffffff);
          border-radius: 12px;
          padding: 24px;
          box-shadow: var(--ha-card-box-shadow, 0 2px 5px rgba(0,0,0,0.1));
          max-width: 600px;
        }
        h1 {
          color: var(--primary-color, #03a9f4);
          margin-top: 0;
        }
      </style>
      <div class="card">
        <h1>🔥 Grzewca Zadupia</h1>
        <p>Siemanko! Dedykowany panel sterowania działa poprawnie! 🚀</p>
      </div>
    `;
  }
}

customElements.define("grzewca-panel", GrzewcaPanel);