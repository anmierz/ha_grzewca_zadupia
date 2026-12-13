class GrzewcaPanel extends HTMLElement {
  set hass(hass) {
    if (!this.content) {
      this.innerHTML = `
        <div style="padding: 24px; font-family: sans-serif;">
          <h1>🔥 Grzewca Zadupia - Panel Sterowania</h1>
          <p>Siemanko! To jest panel "Hello World" działający wprost z integracji.</p>
        </div>
      `;
      this.content = true;
    }
  }
}
customElements.define("grzewca-panel", GrzewcaPanel);

