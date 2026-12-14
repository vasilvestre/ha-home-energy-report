const REPORT_URL = "/home_energy_report/report";
const SIGN_TTL = 86400;

class HomeEnergyReport extends HTMLElement {
  connectedCallback() {
    this._ensureFrame();
    this._load();
  }

  set hass(hass) {
    this._hass = hass;
    this._load();
  }

  get hass() {
    return this._hass;
  }

  _ensureFrame() {
    if (this._frame) {
      return;
    }
    this._frame = document.createElement("iframe");
    this._frame.style.cssText =
      "border:0;display:block;width:100%;height:100vh;height:100dvh;";
    this._frame.title = "Home energy report";
    this.appendChild(this._frame);
  }

  async _load() {
    if (!this._hass || this._loading || this._frame?.getAttribute("src")) {
      return;
    }
    this._loading = true;
    this._ensureFrame();
    try {
      const { path } = await this._hass.callWS({
        type: "auth/sign_path",
        path: REPORT_URL,
        expires: SIGN_TTL,
      });
      this._frame.src = path;
    } catch (err) {
      console.error("home-energy-report: cannot sign report URL", err);
    } finally {
      this._loading = false;
    }
  }
}

if (!customElements.get("home-energy-report")) {
  customElements.define("home-energy-report", HomeEnergyReport);
}
