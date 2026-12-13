/* Solvis system schema card (paper and ink style). */

const STATUS_HP = {
  0: "Aus", 1: "Bereit", 2: "Warmwasser", 3: "Heizen", 4: "Kühlen", 5: "Nachlauf",
  6: "Abtauen", 7: "Frostschutz", 8: "Sperrzeit", 9: "Störung", 10: "Hand aus",
  11: "Hand an", 12: "Vorwärmen",
};

const C = {
  paper: "var(--solvis-paper, #F2EEE6)",
  paper2: "var(--solvis-paper-2, #E8E2D5)",
  card: "var(--solvis-card, #FBF9F4)",
  ink: "var(--solvis-ink, #111111)",
  ink2: "var(--solvis-ink-2, #3B3934)",
  mute: "var(--solvis-mute, #7A756B)",
  line: "var(--solvis-line, #D6CFC0)",
  pipe: "var(--solvis-pipe, #BDB4A2)",
  hot: "var(--solvis-hot, #C0392B)",
  cold: "var(--solvis-cold, #4F7396)",
  warn: "var(--solvis-warn, #C77D0A)",
  ok: "var(--solvis-ok, #3F7D4E)",
};

const fmt = (v, d = 1) =>
  v === null || v === undefined || Number.isNaN(v)
    ? "–"
    : Number(v).toLocaleString("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d });

const FLOW_MS = 1800;
const phase = (ms) => `-${Date.now() % ms}ms`;

class SolvisSchemaCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    this._sig = "";
  }

  getCardSize() {
    return 8;
  }

  static getStubConfig() {
    return {};
  }

  set hass(hass) {
    this._hass = hass;
    const map = this._collect();
    const sig = JSON.stringify(
      Object.entries(map).map(([k, id]) => [k, hass.states[id]?.state, hass.states[id]?.attributes?.today])
    );
    if (sig === this._sig) return;
    this._sig = sig;
    this._map = map;
    this._render();
  }

  _collect() {
    const map = {};
    const hass = this._hass;
    const device = this._config.device_id;
    for (const [id, st] of Object.entries(hass.states)) {
      const key = st.attributes?.solvis_key;
      if (!key) continue;
      const reg = hass.entities?.[id];
      if (reg && reg.platform && reg.platform !== "solvis") continue;
      if (device && reg && reg.device_id !== device) continue;
      map[key] = id;
    }
    return map;
  }

  _st(key) {
    const id = this._map?.[key];
    return id ? this._hass.states[id] : undefined;
  }

  _num(key) {
    const st = this._st(key);
    if (!st) return null;
    const v = parseFloat(st.state);
    if (Number.isNaN(v)) return null;
    // The card shows power in kW; users may display a power sensor in W.
    return st.attributes?.unit_of_measurement === "W" ? v / 1000 : v;
  }

  _today(key) {
    const v = this._st(key)?.attributes?.today;
    return v === null || v === undefined ? null : Number(v);
  }

  _has(key) {
    return this._st(key) !== undefined;
  }

  _tempColor(v) {
    if (v === null) return C.line;
    if (v >= 38) return C.hot;
    if (v <= 22) return C.cold;
    return C.mute;
  }

  _pump(x, y, on, key) {
    const stroke = on ? C.ink2 : C.pipe;
    return `<g class="hit" data-key="${key}">
      <circle cx="${x}" cy="${y}" r="9" fill="${C.card}" stroke="${stroke}" stroke-width="1.4"/>
      <path d="M${x - 5} ${y + 4} L${x} ${y - 6} L${x + 5} ${y + 4} Z" fill="${on ? C.ink2 : "none"}" stroke="${stroke}" stroke-width="1.2" stroke-linejoin="round"/>
    </g>`;
  }

  _dot(x, y, key, labelX, labelY, anchor = "start") {
    const v = this._num(key);
    if (v === null && !this._has(key)) return "";
    return `<g class="hit" data-key="${key}">
      <circle cx="${x}" cy="${y}" r="4.5" fill="${this._tempColor(v)}" stroke="${C.card}" stroke-width="1.5"/>
      <text x="${labelX}" y="${labelY}" text-anchor="${anchor}" class="val">${fmt(v)}°</text>
    </g>`;
  }

  _pipe(d, active, hot, dashed = false) {
    const color = active ? (hot ? C.hot : C.cold) : C.pipe;
    const base = `<path d="${d}" fill="none" stroke="${color}" stroke-width="${active ? 2.8 : 1.6}" stroke-linecap="round" stroke-linejoin="round"${dashed ? ' stroke-dasharray="4 4"' : ""}/>`;
    if (!active || dashed) return base;
    // Small beads travel along the pipe in flow direction. The negative delay
    // keeps the phase continuous when the card re-renders.
    const flow = `<path d="${d}" class="flow" fill="none" stroke="${C.card}" stroke-opacity="0.9" stroke-width="1.6" stroke-linecap="round" stroke-dasharray="3 11" style="animation-delay:${phase(FLOW_MS)}"/>`;
    return base + flow;
  }

  _render() {
    const n = (k) => this._num(k);
    const hpPower = n("hpPower");
    const hpElec = n("hpElectricalInputPower");
    const hz = n("compressorSpeed");
    const hpRunning = (hpPower !== null && hpPower > 0) || (hz !== null && hz > 0);
    // One turn per 3 s at low speed, faster as the compressor speeds up.
    const fanMs = Math.round(Math.min(3000, Math.max(900, 90000 / Math.max(hz ?? 30, 1))));
    const statusCode = n("statusHp");
    const rawStatus = statusCode !== null ? STATUS_HP[statusCode] ?? `Status ${statusCode}` : null;
    const loadPumpOn = (this._num("loadPumpHeatPump") ?? 0) > 0;
    const compressorOn = (this._num("compressorSpeed") ?? 0) > 0;
    const special = ["Abtauen", "Warmwasser", "Störung", "Frostschutz", "Kühlen"];
    const status = rawStatus && special.includes(rawStatus)
      ? rawStatus
      : compressorOn ? (loadPumpOn ? "Heizt" : "Läuft") : rawStatus;
    const loadPump = (n("loadPumpHeatPump") ?? 0) > 0;
    const hcPump = (n("pumpHc1") ?? 0) > 0;
    const dhwFlow = n("volumeFlowHotWater") ?? 0;
    const dhwPump = (n("pumpHotWater") ?? 0) > 0 || dhwFlow > 0;
    const circPump = (n("pumpCirculation") ?? 0) > 0;
    const heater = (n("heatingElementStage") ?? 0) > 0;
    const reheating = this._st("reheating_active")?.state === "on";
    const pv2 = n("pv2HeatPower");
    const pv2On = pv2 !== null && pv2 > 0;
    const cop = hpPower && hpElec ? hpPower / hpElec : null;
    const heaterToday = this._today("sum_heatEnergyElectricalHeatingElement");
    const elecToday = this._today("sum_electricalEnergyHeatPump");
    const heatToday = this._today("sum_heatEnergyHeatPump");
    const copToday = heatToday && elecToday ? heatToday / elecToday : null;
    const dhwSet = n("set_dhwSetValue");
    const hcMode = this._st("set_hc1Mode")?.state;
    const reqHc1 = n("requirementHc1");
    const outdoor = n("outdoorTemp");
    const lastData = this._st("last_data")?.state;

    let statusDot = C.mute;
    if (status === "Störung") statusDot = "var(--solvis-error, #C0392B)";
    else if (status === "Abtauen") statusDot = C.warn;
    else if (hpRunning) statusDot = C.ok;

    const svg = `
<svg viewBox="0 0 640 340" role="img" aria-label="Anlagenschema">
  <!-- heating circuit -->
  ${this._pipe("M270 110 H150 V75 H112", hcPump, true)}
  ${this._pipe("M112 92 H130 V130 H270", hcPump, false)}
  <g class="hit" data-key="pumpHc1">
    <rect x="40" y="52" width="72" height="48" rx="6" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.4"/>
    <path d="M54 58 V94 M66 58 V94 M78 58 V94 M90 58 V94 M102 58 V94" stroke="${C.line}" stroke-width="1.4"/>
  </g>
  ${this._pump(212, 110, hcPump, "pumpHc1")}
  ${this._dot(150, 92, "hcFlow1", 160, 96)}
  <text x="40" y="38" class="head">HEIZKREIS</text>
  <text x="40" y="124" class="sub">${hcMode ?? ""}${reqHc1 !== null ? ` · Soll ${fmt(reqHc1, 0)}°` : ""}</text>

  <!-- heat pump -->
  ${this._pipe("M150 236 H270", hpRunning && loadPump, true)}
  ${this._pipe("M270 274 H150", hpRunning && loadPump, false)}
  <g class="hit" data-key="hpPower">
    <rect x="40" y="218" width="110" height="74" rx="10" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.4"/>
    <circle cx="112" cy="255" r="24" fill="none" stroke="${hpRunning ? C.ink2 : C.line}" stroke-width="1.4"/>
    <g${hpRunning ? ` class="spin" style="animation-duration:${fanMs}ms;animation-delay:${phase(fanMs)}"` : ""}>
      <path d="M112 255 L112 236 M112 255 L128 265 M112 255 L96 265" stroke="${hpRunning ? C.ink2 : C.line}" stroke-width="1.4" stroke-linecap="round"/>
    </g>
    <rect x="52" y="230" width="26" height="14" rx="3" fill="none" stroke="${C.line}" stroke-width="1.2"/>
  </g>
  ${this._pump(212, 274, hpRunning && loadPump, "loadPumpHeatPump")}
  ${this._dot(182, 236, "flowTempHS", 182, 226, "middle")}
  ${this._dot(182, 274, "returnTempHS", 182, 292, "middle")}
  <text x="40" y="206" class="head">WÄRMEPUMPE</text>
  <text x="40" y="312" class="sub">${hpRunning ? `${fmt(hpPower)} kW Wärme · ${fmt(hz, 0)} Hz` : status ?? ""}</text>

  <!-- storage tank -->
  <g class="hit" data-key="storageTankTop">
    <rect x="270" y="36" width="100" height="256" rx="16" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.6"/>
    <rect x="306" y="50" width="28" height="12" rx="3" fill="none" stroke="${C.line}" stroke-width="1.2"/>
  </g>
  ${this._dot(286, 84, "storageTankTop", 298, 88)}
  ${this._dot(286, 140, "heatBufferTop", 298, 144)}
  ${this._dot(286, 200, "storageTankReference", 298, 204)}
  ${this._dot(286, 258, "heatBufferBottom", 298, 262)}
  ${heater ? `<g class="hit" data-key="heatingElementStage">
    <rect x="255" y="302" width="130" height="22" rx="11" fill="${C.warn}"/>
    <text x="320" y="317" text-anchor="middle" class="chip" fill="${C.card}">Heizpatrone läuft</text>
  </g>` : ""}

  <!-- domestic hot water station -->
  ${this._pipe("M370 96 H420", dhwPump, true)}
  ${this._pipe("M420 164 H400 V250 H370", dhwPump, false)}
  ${this._pump(400, 212, dhwPump, "pumpHotWater")}
  <g class="hit" data-key="volumeFlowHotWater">
    <rect x="420" y="86" width="18" height="88" rx="3" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.4"/>
    <path d="M420 104 L438 116 L420 128 L438 140 L420 152" fill="none" stroke="${C.line}" stroke-width="1.2"/>
  </g>
  ${this._pipe("M438 96 H556 V78", dhwFlow > 0, true)}
  ${this._pipe("M610 164 H438", dhwFlow > 0, false)}
  ${this._pipe("M556 104 V130 H438", circPump, true, true)}
  <g class="hit" data-key="hotWater">
    <path d="M550 78 H582 V90 M556 78 V70 H566" fill="none" stroke="${C.ink2}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  ${this._has("pumpCirculation") ? this._pump(470, 130, circPump, "pumpCirculation") : ""}
  ${this._dot(480, 96, "hotWater", 480, 86, "middle")}
  ${this._dot(590, 164, "coldWater", 590, 182, "middle")}
  ${this._has("circulation") ? `<g class="hit" data-key="circulation"><text x="514" y="150" class="val" text-anchor="middle">${fmt(n("circulation"))}°</text><text x="514" y="122" class="sub" text-anchor="middle">Zirkulation</text></g>` : ""}
  <text x="456" y="56" class="head">WARMWASSER</text>
  ${reheating ? `<g class="hit" data-key="reheating_active">
    <rect x="452" y="218" width="120" height="22" rx="11" fill="${C.warn}"/>
    <text x="512" y="233" text-anchor="middle" class="chip" fill="${C.card}">Nachheizung läuft</text>
  </g>` : ""}
  <text x="456" y="206" class="sub">${dhwSet !== null ? `Soll ${fmt(dhwSet, 0)}°` : ""}${dhwFlow > 0 ? ` · ${fmt(dhwFlow)} l/min` : ""}</text>

  <!-- PV2Heat -->
  ${this._has("pv2HeatPower") ? `
    ${this._pipe("M470 280 H370", pv2On, true)}
    <g class="hit" data-key="pv2HeatPower">
      <rect x="470" y="264" width="80" height="32" rx="8" fill="${C.card}" stroke="${pv2On ? C.ink2 : C.line}" stroke-width="1.4"/>
      <text x="510" y="284" text-anchor="middle" class="chip" fill="${C.ink2}">PV2Heat ${pv2On ? `${fmt(pv2, 0)} W` : ""}</text>
    </g>` : ""}
</svg>`;

    const kpi = (label, value, unit, key, note = "") => `
      <div class="kpi hit" data-key="${key}"><div class="lbl">${label}</div>
      <div class="num">${value}<span>${unit}</span></div>${note ? `<div class="note">${note}</div>` : ""}</div>`;

    this.innerHTML = `
<ha-card>
<style>
  .solvis { background: ${C.card}; border-radius: 16px; padding: 18px 18px 14px; color: ${C.ink};
    font-family: var(--solvis-font, "Archivo", var(--primary-font-family, sans-serif)); }
  .solvis .top { display: flex; align-items: center; gap: 10px; margin-bottom: 4px; }
  .solvis .title { font-family: "Instrument Serif", Georgia, serif; font-size: 30px; line-height: 1; flex: 1; }
  .solvis .status { display: inline-flex; align-items: center; gap: 6px; background: ${C.paper};
    border-radius: 999px; padding: 4px 10px; font-size: 12px; font-weight: 700; color: ${C.ink2}; }
  .solvis .status i { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  .solvis .meta { font-size: 12px; color: ${C.mute}; }
  .solvis svg { width: 100%; height: auto; display: block; margin: 6px 0 4px; }
  .solvis svg text { font-family: inherit; }
  .solvis .head { font-size: 11px; font-weight: 700; letter-spacing: 1.2px; fill: ${C.ink2}; }
  .solvis .sub { font-size: 12px; fill: ${C.mute}; }
  .solvis .val { font-size: 13px; font-weight: 700; fill: ${C.ink}; font-variant-numeric: tabular-nums; }
  .solvis .chip { font-size: 11px; font-weight: 700; }
  .solvis .hit { cursor: pointer; }
  .solvis .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
  .solvis .kpi { background: ${C.paper}; border-radius: 14px; padding: 10px 12px; }
  .solvis .lbl { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 11px; font-weight: 700; letter-spacing: 1px; color: ${C.ink2}; text-transform: uppercase; }
  .solvis .num { font-size: 28px; font-weight: 800; font-stretch: 62%; font-variant-numeric: tabular-nums; line-height: 1.1; }
  .solvis .note { font-size: 12px; color: ${C.mute}; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .solvis .num span { font-size: 12px; font-weight: 500; color: ${C.mute}; margin-left: 3px; font-stretch: 100%; }
  .solvis .flow { animation: solvis-flow ${FLOW_MS}ms linear infinite; }
  .solvis .spin { transform-box: view-box; transform-origin: 112px 255px; animation: solvis-spin 2000ms linear infinite; }
  @keyframes solvis-flow { to { stroke-dashoffset: -14; } }
  @keyframes solvis-spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .solvis .flow { display: none; } .solvis .spin { animation: none; } }
  @media (max-width: 520px) { .solvis .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
<div class="solvis">
  <div class="top">
    <div class="title">${this._config.title ?? "Heizung"}</div>
    ${status ? `<span class="status hit" data-key="statusHp"><i style="background:${statusDot}"></i>${status}</span>` : ""}
    ${outdoor !== null ? `<span class="meta hit" data-key="outdoorTemp">Außen ${fmt(outdoor)}°</span>` : ""}
  </div>
  ${svg}
  <div class="kpis">
    ${kpi("Heizleistung", fmt(hpPower), "kW", "hpPower", hpRunning && hpElec ? `aus ${fmt(hpElec)} kW Strom` : "")}
    ${kpi("COP", hpRunning ? fmt(cop) : "–", copToday ? `heute ${fmt(copToday)}` : "", "hpElectricalInputPower")}
    ${kpi("Strom", fmt(elecToday), "kWh heute", "sum_electricalEnergyHeatPump")}
    ${kpi("Heizpatrone", fmt(heaterToday), "kWh heute", "sum_heatEnergyElectricalHeatingElement")}
  </div>
</div>
</ha-card>`;

    this.querySelectorAll(".hit").forEach((el) => {
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const entityId = this._map?.[el.dataset.key];
        if (!entityId) return;
        this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
      });
    });
  }
}

if (!customElements.get("solvis-schema-card")) {
  customElements.define("solvis-schema-card", SolvisSchemaCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "solvis-schema-card",
    name: "Solvis Anlagenschema",
    description: "Live-Schema der Solvis-Anlage mit Speicher, Heizkreis, Wärmepumpe und Warmwasser.",
  });
}
