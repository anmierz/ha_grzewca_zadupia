class GrzewcaAdminPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = undefined;
    this._panel = undefined;
    this._data = null;
    this._error = null;
    this._busy = false;
    this._wsTimer = null;
    this._clockTimer = null;
    this._ready = false;
  }

  set hass(value) {
    const first = !this._hass && value;
    this._hass = value;
    if (first && this._ready) {
      this._fetchData();
    }
  }

  get hass() {
    return this._hass;
  }

  set panel(value) {
    this._panel = value;
  }

  get panel() {
    return this._panel;
  }

  set narrow(value) {
    this._narrow = value;
  }

  connectedCallback() {
    this._renderShell();
    this._fetchData();
    this._wsTimer = setInterval(() => this._fetchData(true), 5000);
    this._clockTimer = setInterval(() => this._updateCountdown(), 1000);
  }

  disconnectedCallback() {
    if (this._wsTimer) {
      clearInterval(this._wsTimer);
      this._wsTimer = null;
    }
    if (this._clockTimer) {
      clearInterval(this._clockTimer);
      this._clockTimer = null;
    }
  }

  _esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  _fmtC(value) {
    return typeof value === "number" && Number.isFinite(value)
      ? `${value.toFixed(1)} °C`
      : "brak danych";
  }

  _fmtTs(tsSec) {
    if (!tsSec) return "—";
    return new Date(tsSec * 1000).toLocaleString("pl-PL");
  }

  _badge(text, kind = "neutral") {
    return `<span class="badge badge-${kind}">${this._esc(text)}</span>`;
  }

  async _fetchData(silent = false) {
    if (!this._hass?.connection || this._busy) {
      return;
    }
    if (!silent) {
      this._busy = true;
      this._updateStatusLine();
    }
    try {
      this._data = await this._hass.connection.sendMessagePromise({
        type: "grzewca_zadupia/admin_info",
      });
      this._error = null;
      this._renderContent();
    } catch (err) {
      this._error = err?.message || String(err);
      this._updateStatusLine();
    } finally {
      this._busy = false;
      this._updateStatusLine();
    }
  }

  async _changeMode(option) {
    const selectId = this._data?.encje?.tryb_select;
    if (!this._hass || !selectId || this._busy) {
      return;
    }
    this._busy = true;
    this._updateStatusLine();
    try {
      await this._hass.callService("select", "select_option", {
        entity_id: selectId,
        option,
      });
      await new Promise((r) => setTimeout(r, 350));
      this._error = null;
      await this._fetchData(true);
    } catch (err) {
      this._error = `Błąd zmiany trybu: ${err?.message || err}`;
      this._updateStatusLine();
    } finally {
      this._busy = false;
      this._updateStatusLine();
    }
  }

  _updateStatusLine() {
    if (!this._ready) return;
    const el = this.shadowRoot.getElementById("status-line");
    if (!el) return;
    if (this._error) {
      el.innerHTML = `<span class="err">Błąd odczytu danych: ${this._esc(this._error)}</span>`;
    } else if (this._busy) {
      el.textContent = "Odświeżanie...";
    } else if (this._data) {
      el.textContent = `Ostatni odczyt: ${new Date(
        this._data.serwer.czas_odczytu
      ).toLocaleTimeString("pl-PL")} (auto co 5 s)`;
    } else {
      el.textContent = "Łączenie z Grzewcą...";
    }
  }

  _updateCountdown() {
    if (!this._ready || !this.shadowRoot) return;
    const el = this.shadowRoot.getElementById("countdown");
    if (!el) return;
    const ts = this._data?.tryb?.czas_do_automatu_ts;
    if (!ts) {
      el.textContent = "tryb bezterminowy";
      return;
    }
    const diff = ts - Math.floor(Date.now() / 1000);
    if (diff <= 0) {
      el.textContent = "powrót do Automatu w toku...";
      return;
    }
    const h = Math.floor(diff / 3600);
    const m = Math.floor((diff % 3600) / 60);
    const s = diff % 60;
    el.textContent = `pozostało ${String(h).padStart(2, "0")}:${String(m).padStart(
      2,
      "0"
    )}:${String(s).padStart(2, "0")} (do ${this._fmtTs(ts)})`;
  }

  _renderShell() {
    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          padding: 24px;
          box-sizing: border-box;
          color: var(--primary-text-color, #212121);
          font-family: Roboto, "Segoe UI", sans-serif;
          background: var(--primary-background-color, #f6f7f9);
          min-height: 100vh;
        }
        .wrap {
          max-width: 1150px;
          margin: 0 auto;
        }
        .topbar {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          margin-bottom: 16px;
        }
        .title-group {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 10px;
        }
        h1 {
          margin: 0;
          font-size: 26px;
          font-weight: 500;
        }
        .pills {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
        }
        button.action {
          background: var(--primary-color, #03a9f4);
          color: var(--text-primary-color, #ffffff);
          border: 0;
          padding: 9px 16px;
          border-radius: 8px;
          font-size: 14px;
          font-weight: 500;
          cursor: pointer;
        }
        button.action:hover {
          filter: brightness(1.08);
        }
        button.mode-btn {
          background: var(--secondary-background-color, #eef0f3);
          color: var(--primary-text-color, #212121);
          border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.12));
          padding: 9px 14px;
          border-radius: 8px;
          font-size: 14px;
          cursor: pointer;
          font-weight: 500;
        }
        button.mode-btn.active {
          background: var(--primary-color, #03a9f4);
          color: var(--text-primary-color, #ffffff);
          border-color: var(--primary-color, #03a9f4);
        }
        button:disabled {
          opacity: 0.6;
          cursor: wait;
        }
        #status-line {
          font-size: 13px;
          color: var(--secondary-text-color, #727272);
          margin-bottom: 16px;
          min-height: 18px;
        }
        .err {
          color: var(--error-color, #db4437);
        }
        .grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
          gap: 16px;
          margin-bottom: 16px;
        }
        .card {
          background: var(--card-background-color, #ffffff);
          border-radius: 12px;
          padding: 20px;
          border: 1px solid var(--divider-color, rgba(0, 0, 0, 0.08));
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
        }
        .card h2 {
          margin: 0 0 14px;
          font-size: 17px;
          font-weight: 500;
          color: var(--primary-text-color, #212121);
        }
        .kv {
          display: grid;
          grid-template-columns: minmax(120px, auto) 1fr;
          gap: 6px 14px;
          font-size: 14px;
          align-items: baseline;
        }
        .kv .k {
          color: var(--secondary-text-color, #727272);
        }
        .kv .v {
          word-break: break-word;
          font-weight: 500;
        }
        .modes {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          margin-top: 14px;
        }
        .badge {
          display: inline-block;
          padding: 3px 10px;
          border-radius: 999px;
          font-size: 12px;
          font-weight: 600;
        }
        .badge-ok {
          background: rgba(76, 175, 80, 0.16);
          color: #2e7d32;
        }
        .badge-warn {
          background: rgba(255, 152, 0, 0.2);
          color: #e65100;
        }
        .badge-off {
          background: rgba(117, 117, 117, 0.16);
          color: var(--secondary-text-color, #616161);
        }
        .badge-fire {
          background: rgba(244, 67, 54, 0.16);
          color: #c62828;
        }
        .badge-info {
          background: rgba(3, 169, 244, 0.15);
          color: #0277bd;
        }
        table {
          width: 100%;
          border-collapse: collapse;
          font-size: 14px;
        }
        th, td {
          text-align: left;
          padding: 10px 8px;
          border-bottom: 1px solid var(--divider-color, rgba(0, 0, 0, 0.08));
          vertical-align: top;
        }
        th {
          font-size: 12px;
          text-transform: uppercase;
          letter-spacing: 0.03em;
          color: var(--secondary-text-color, #727272);
        }
        .small {
          font-size: 12px;
          color: var(--secondary-text-color, #727272);
        }
        details {
          margin-bottom: 16px;
        }
        summary {
          cursor: pointer;
          font-weight: 500;
          font-size: 15px;
        }
        pre {
          background: var(--secondary-background-color, #f5f5f5);
          padding: 14px;
          border-radius: 8px;
          overflow-x: auto;
          font-size: 12px;
          margin-bottom: 0;
        }
        .note {
          font-size: 12px;
          color: var(--secondary-text-color, #727272);
          margin-top: 10px;
        }
      </style>
      <div class="wrap">
        <div class="topbar">
          <div class="title-group">
            <button class="mode-btn" id="menu-btn" title="Menu">&#9776;</button>
            <h1>Grzewca Zadupia — Admin</h1>
            <div class="pills" id="version-pills"></div>
          </div>
          <button class="action" id="refresh-btn">Odśwież teraz</button>
        </div>
        <div id="status-line">Łączenie z Grzewcą...</div>
        <div id="content"></div>
      </div>
    `;

    this.shadowRoot.getElementById("menu-btn").addEventListener("click", () => {
      this.dispatchEvent(
        new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })
      );
    });
    this.shadowRoot
      .getElementById("refresh-btn")
      .addEventListener("click", () => this._fetchData(false));

    this._ready = true;
  }

  _renderContent() {
    if (!this._ready || !this._data) return;
    const d = this._data;
    const w = d.wersja;
    const k = d.konfiguracja;
    const p = d.piec;
    const t = d.tryb;

    const versionText = w.tag
      ? `tag ${w.tag}`
      : w.version
      ? `commit ${w.version}`
      : "brak wersji";

    this.shadowRoot.getElementById("version-pills").innerHTML = [
      this._badge(versionText, "info"),
      w.branch ? this._badge(`gałąź: ${w.branch}`, "neutral") : "",
      w.dirty ? this._badge("dirty", "warn") : "",
    ].join("");

    const modeButtons = t.opcje
      .map(
        (opt) =>
          `<button class="mode-btn ${
            opt === t.obecny ? "active" : ""
          }" data-mode="${this._esc(opt)}" ${this._busy ? "disabled" : ""}>${this._esc(
            opt
          )}</button>`
      )
      .join("");

    const piecStateBadge = p.stan_ha === "on"
      ? this._badge("ON — grzanie", "fire")
      : p.stan_ha === "off"
      ? this._badge("OFF — piec zgaszony", "off")
      : this._badge(String(p.stan_ha ?? "nieznany"), "warn");

    const blokadaBadge = p.blokada_czasowa
      ? this._badge("BLOKADA czasowa aktywna", "warn")
      : this._badge("brak blokady", "ok");

    const docelowyBadge = p.docelowy_stan
      ? this._badge("żądanie grzania (True)", "fire")
      : this._badge("brak żądania (False)", "off");

    const strefyRows = d.strefy
      .map((s) => {
        const grzanie = s.grzeje
          ? this._badge("Grzeje", "fire")
          : this._badge("Czeka", "off");
        const inne = Object.entries(s.nastawy)
          .filter(([klucz]) => klucz !== "norm")
          .map(([klucz, wart]) => `${klucz}=${wart}°C`)
          .join(", ");
        return `<tr>
          <td><strong>${this._esc(s.nazwa)}</strong><div class="small">poziom: ${this._esc(
          s.poziom
        )}</div></td>
          <td><span class="small">${this._esc(s.czujnik_temp)}</span></td>
          <td>${this._esc(this._fmtC(s.temp_aktualna))}</td>
          <td>${this._esc(s.nastawa_norm)} °C</td>
          <td><span class="small">ON ≤ ${this._esc(
            s.prog_on
          )} °C<br/>OFF ≥ ${this._esc(s.prog_off)} °C</span></td>
          <td>${grzanie}</td>
          <td><span class="small">${this._esc(inne || "—")}</span></td>
        </tr>`;
      })
      .join("");

    this.shadowRoot.getElementById("content").innerHTML = `
      <div class="grid">
        <div class="card">
          <h2>Tryb pracy ogrzewania</h2>
          <div class="kv">
            <span class="k">Aktualny tryb</span>
            <span class="v">${this._badge(t.obecny, t.obecny === "Automat" ? "info" : t.obecny === "Lato" ? "off" : "warn")}</span>
            <span class="k">Czas do Automatu</span>
            <span class="v" id="countdown">—</span>
            <span class="k">Encja trybu</span>
            <span class="v">${this._esc(d.encje.tryb_select || "—")}</span>
          </div>
          <div class="modes">${modeButtons}</div>
        </div>

        <div class="card">
          <h2>Piec i zabezpieczenia czasowe</h2>
          <div class="kv">
            <span class="k">Przełącznik pieca</span>
            <span class="v">${this._esc(p.entity_id)}<br/>${piecStateBadge}</span>
            <span class="k">Żądanie managera</span>
            <span class="v">${docelowyBadge}</span>
            <span class="k">Blokada min. czasu</span>
            <span class="v">${blokadaBadge}</span>
            <span class="k">Min. praca / postój</span>
            <span class="v">${this._esc(p.min_czas_dzialania)} s / ${this._esc(p.min_czas_postoju)} s</span>
          </div>
        </div>

        <div class="card">
          <h2>Parametry globalne (z configu)</h2>
          <div class="kv">
            <span class="k">Histereza (±)</span>
            <span class="v">${this._esc(k.histereza)} °C</span>
            <span class="k">Czas trybu pracy</span>
            <span class="v">${this._esc(
              k.czas_trybu_pracy_sek !== null
                ? `${Math.round(k.czas_trybu_pracy_sek / 60)} min (${k.czas_trybu_pracy_sek} s)`
                : "—"
            )}</span>
            <span class="k">Źródło czasu</span>
            <span class="v">${this._esc(JSON.stringify(k.czas_trybu_pracy_raw))}</span>
            <span class="k">Liczba stref</span>
            <span class="v">${this._esc(d.strefy.length)}</span>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <h2>Strefy grzewcze — stan na żywo z GrzewcaManager</h2>
        <div style="overflow-x:auto;">
          <table>
            <thead>
              <tr>
                <th>Strefa</th>
                <th>Czujnik</th>
                <th>Temp. aktualna</th>
                <th>Nastawa norm</th>
                <th>Progi histerezy</th>
                <th>Zapotrzebowanie</th>
                <th>Pozostałe nastawy (z configu)</th>
              </tr>
            </thead>
            <tbody>${strefyRows}</tbody>
          </table>
        </div>
        <div class="note">W kodzie Grzewcy algorytm histerezy używa na razie wyłącznie klucza <code>norm</code> (komentarz <code># TODO: na razie bierzemy norm</code>), pozostałe nastawy (<code>low</code>, <code>high</code>...) są tylko walidowane i zapisywane w obiektach stref. Przy niedostępnym czujniku strefa utrzymuje poprzedni stan zapotrzebowania.</div>
      </div>

      <details class="card">
        <summary>Dane odczytane z konfiguracji YAML (surowy podgląd)</summary>
        <pre>${this._esc(JSON.stringify(k, null, 2))}</pre>
      </details>

      <details class="card" open>
        <summary>Wersja integracji i „pierdoły” diagnostyczne</summary>
        <div class="kv" style="margin-top:12px;">
          <span class="k">Wersja wyliczona</span>
          <span class="v">${this._esc(w.version)} ${this._esc(
      w.tag ? "(tag na HEAD)" : "(krótki hash commita — brak taga na HEAD)"
    )}</span>
          <span class="k">Tag dokładny</span>
          <span class="v">${this._esc(w.tag || "brak")}</span>
          <span class="k">git describe</span>
          <span class="v">${this._esc(w.describe || "—")}</span>
          <span class="k">Gałąź git</span>
          <span class="v">${this._esc(w.branch || "—")}</span>
          <span class="k">Commit (krótki / pełny)</span>
          <span class="v">${this._esc(w.hash || "—")} / ${this._esc(
      w.full_hash || "—"
    )}</span>
          <span class="k">Drzewo robocze</span>
          <span class="v">${this._esc(
            w.dirty === null ? "nieznane" : w.dirty ? "brudne (niezapisane zmiany)" : "czyste"
          )}</span>
          <span class="k">Czas builda / deployu</span>
          <span class="v">${this._esc(w.build_time || "—")}</span>
          <span class="k">Wersja manifest.json</span>
          <span class="v">${this._esc(w.manifest_version)}</span>
          <span class="k">Home Assistant</span>
          <span class="v">${this._esc(d.serwer.ha_version || "—")} (${
      this._esc(d.serwer.location_name) || "Home"
    })</span>
          <span class="k">Czujnik czasu (sensor)</span>
          <span class="v">${this._esc(d.encje.czas_sensor || "—")}</span>
        </div>
      </details>
    `;

    this.shadowRoot.querySelectorAll("button[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._changeMode(btn.getAttribute("data-mode"));
      });
    });

    this._updateCountdown();
    this._updateStatusLine();
  }
}

customElements.define("grzewca-admin-panel", GrzewcaAdminPanel);
