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

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

const FLOW_MS = 1800;
const phase = (ms) => `-${Date.now() % ms}ms`;

class SolvisSchemaCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    this._sig = "";
    this._pick = this._load();
  }

  // Choices made on the card itself, kept per browser.
  _storeKey() {
    return `solvis-schema-card:${this._config.title ?? ""}`;
  }

  _load() {
    try {
      return JSON.parse(localStorage.getItem(this._storeKey())) || {};
    } catch (e) {
      return {};
    }
  }

  _choose(field, value) {
    this._pick = { ...this._pick, [field]: value };
    try {
      localStorage.setItem(this._storeKey(), JSON.stringify(this._pick));
    } catch (e) {
      /* storage unavailable: keep the choice until reload */
    }
    this._sig = "";
    this.hass = this._hass;
  }

  _devices() {
    const found = new Map();
    for (const [id, st] of Object.entries(this._hass.states)) {
      const reg = this._hass.entities?.[id];
      if (!st.attributes?.solvis_key || !reg?.device_id || reg.platform !== "solvis") continue;
      const dev = this._hass.devices?.[reg.device_id];
      found.set(reg.device_id, dev?.name_by_user || dev?.name || reg.device_id);
    }
    return [...found].map(([id, name]) => ({ id, name }));
  }

  getCardSize() {
    return 8;
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    const pick = (options) => ({ select: { mode: "dropdown", options } });
    const auto = { value: "auto", label: "Automatisch erkennen" };
    const labels = {
      title: "Titel",
      device_id: "Anlage",
      heat_source: "Wärmeerzeuger",
      solar: "Solar",
      heating_circuits: "Heizkreise",
    };
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "device_id", selector: { device: { integration: "solvis" } } },
        { name: "heat_source", selector: pick([auto,
          { value: "heat_pump", label: "Wärmepumpe" },
          { value: "burner", label: "Brenner (Gas/Öl)" },
          { value: "hybrid", label: "Wärmepumpe + Brenner" }]) },
        { name: "solar", selector: pick([auto, { value: "yes", label: "Ja" }, { value: "no", label: "Nein" }]) },
        { name: "heating_circuits", selector: pick([auto, { value: "1", label: "1" }, { value: "2", label: "2" }, { value: "3", label: "3" }]) },
      ],
      computeLabel: (field) => labels[field.name],
    };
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
    const devices = this._devices();
    const wanted = this._pick?.device_id || this._config.device_id;
    const device = devices.some((d) => d.id === wanted) ? wanted : devices[0]?.id;
    this._deviceList = devices;
    this._device = device;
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
    const outdoor = n("outdoorTemp");
    const lastData = this._st("last_data")?.state;

    let statusDot = C.mute;
    if (status === "Störung") statusDot = "var(--solvis-error, #C0392B)";
    else if (status === "Abtauen") statusDot = C.warn;
    else if (hpRunning) statusDot = C.ok;

    // Which parts the system has, read from the values it reports.
    const pos = (k) => (n(k) ?? 0) > 0;
    const cfg = this._config;
    const source = this._pick?.heat_source || cfg.heat_source || "auto";
    const hasHp = source === "auto"
      ? hpRunning || pos("sum_heatEnergyHeatPump") || pos("sum_electricalEnergyHeatPump")
      : source !== "burner";
    const burnerPower = n("burnerPower");
    const burnerOn = pos("burnerPower") || pos("boiler");
    const hasBurner = source === "auto"
      ? burnerOn || pos("sum_heatEnergyGasBurner") || pos("sum_heatEnergyOilBurner") || pos("sum_runningTimeBurnerStage1")
      : source !== "heat_pump";
    const solarOn = pos("pumpSolar1");
    const hasSolar = (cfg.solar ?? "auto") === "auto"
      ? n("solarFlow") !== null || pos("sum_heatEnergySolar")
      : cfg.solar === "yes";
    const hcCount = Number(cfg.heating_circuits) || 0;
    const hcs = [1, 2, 3].filter((i) => (hcCount ? i <= hcCount : i === 1 || n(`hcFlow${i}`) !== null || pos(`rs${i}`) || pos(`pumpHc${i}`)));

    const parts = [];
    let y = 38;
    for (const i of hcs) {
      const on = pos(`pumpHc${i}`);
      const mode = this._st(`set_hc${i}Mode`)?.state;
      const req = n(`requirementHc${i}`);
      const room = n(`rs${i}`);
      parts.push(`
  ${this._pipe(`M270 ${y + 72} H150 V${y + 37} H112`, on, true)}
  ${this._pipe(`M112 ${y + 54} H130 V${y + 92} H270`, on, false)}
  <g class="hit" data-key="pumpHc${i}">
    <rect x="40" y="${y + 14}" width="72" height="48" rx="6" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.4"/>
    <path d="M54 ${y + 20} V${y + 56} M66 ${y + 20} V${y + 56} M78 ${y + 20} V${y + 56} M90 ${y + 20} V${y + 56} M102 ${y + 20} V${y + 56}" stroke="${C.line}" stroke-width="1.4"/>
  </g>
  ${this._pump(212, y + 72, on, `pumpHc${i}`)}
  ${this._dot(150, y + 54, `hcFlow${i}`, 160, y + 58)}
  <text x="40" y="${y}" class="head">HEIZKREIS${hcs.length > 1 ? ` ${i}` : ""}</text>
  <text x="40" y="${y + 110}" class="sub">${mode ?? ""}${req !== null ? ` · Soll ${fmt(req, 0)}°` : ""}${room ? ` · Raum ${fmt(room)}°` : ""}</text>`);
      y += 132;
    }
    if (hasHp) {
      const hpOn = hpRunning && loadPump;
      parts.push(`
  ${this._pipe(`M150 ${y + 30} H270`, hpOn, true)}
  ${this._pipe(`M270 ${y + 68} H150`, hpOn, false)}
  <g class="hit" data-key="hpPower">
    <rect x="40" y="${y + 12}" width="110" height="74" rx="10" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.4"/>
    <circle cx="112" cy="${y + 49}" r="24" fill="none" stroke="${hpRunning ? C.ink2 : C.line}" stroke-width="1.4"/>
    <g${hpRunning ? ` class="spin" style="transform-origin:112px ${y + 49}px;animation-duration:${fanMs}ms;animation-delay:${phase(fanMs)}"` : ""}>
      <path d="M112 ${y + 49} L112 ${y + 30} M112 ${y + 49} L128 ${y + 59} M112 ${y + 49} L96 ${y + 59}" stroke="${hpRunning ? C.ink2 : C.line}" stroke-width="1.4" stroke-linecap="round"/>
    </g>
    <rect x="52" y="${y + 24}" width="26" height="14" rx="3" fill="none" stroke="${C.line}" stroke-width="1.2"/>
  </g>
  ${this._pump(212, y + 68, hpOn, "loadPumpHeatPump")}
  ${this._dot(182, y + 30, "flowTempHS", 182, y + 20, "middle")}
  ${this._dot(182, y + 68, "returnTempHS", 182, y + 86, "middle")}
  <text x="40" y="${y}" class="head">WÄRMEPUMPE</text>
  <text x="40" y="${y + 106}" class="sub">${hpRunning ? `${fmt(hpPower)} kW Wärme · ${fmt(hz, 0)} Hz` : status ?? ""}</text>`);
      y += 126;
    }
    if (hasBurner) {
      const fc = burnerOn ? C.hot : C.line;
      parts.push(`
  ${this._pipe(`M150 ${y + 30} H270`, burnerOn, true)}
  ${this._pipe(`M270 ${y + 58} H150`, burnerOn, false)}
  <g class="hit" data-key="burnerPower">
    <rect x="40" y="${y + 12}" width="110" height="62" rx="10" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.4"/>
    <path d="M95 ${y + 64} C82 ${y + 64} 78 ${y + 52} 84 ${y + 42} C86 ${y + 48} 90 ${y + 49} 91 ${y + 46} C89 ${y + 38} 94 ${y + 29} 100 ${y + 24} C100 ${y + 34} 112 ${y + 40} 110 ${y + 52} C109 ${y + 60} 103 ${y + 64} 95 ${y + 64} Z" fill="${burnerOn ? C.hot : "none"}" fill-opacity="${burnerOn ? 0.85 : 0}" stroke="${fc}" stroke-width="1.4" stroke-linejoin="round"/>
  </g>
  <text x="40" y="${y}" class="head">BRENNER</text>
  <text x="40" y="${y + 92}" class="sub">${burnerOn ? (burnerPower ? `${fmt(burnerPower)} kW` : "an") : "aus"}</text>`);
      y += 112;
    }
    if (hasSolar) {
      parts.push(`
  ${this._pipe(`M150 ${y + 30} H230 V${y + 46} H270`, solarOn, true)}
  ${this._pipe(`M270 ${y + 62} H150`, solarOn, false)}
  <g class="hit" data-key="solarFlow">
    <path d="M52 ${y + 70} L70 ${y + 14} H150 L132 ${y + 70} Z" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M61 ${y + 42} H141 M90 ${y + 14} L72 ${y + 70} M110 ${y + 14} L92 ${y + 70} M130 ${y + 14} L112 ${y + 70}" stroke="${C.line}" stroke-width="1.2"/>
  </g>
  ${this._pump(212, y + 62, solarOn, "pumpSolar1")}
  ${this._dot(182, y + 30, "solarFlow", 182, y + 20, "middle")}
  <text x="40" y="${y}" class="head">SOLAR</text>
  <text x="40" y="${y + 88}" class="sub">${solarOn ? "Pumpe läuft" : ""}</text>`);
      y += 108;
    }

    const pill = hasHp ? status : burnerOn ? "Heizt" : null;
    if (!hasHp && burnerOn) statusDot = C.ok;
    const tankBottom = Math.max(292, y - 26);
    const th = tankBottom - 36;
    const at = (f) => Math.round(36 + th * f);
    const height = tankBottom + 44;

    const svg = `
<svg viewBox="0 0 640 ${height}" role="img" aria-label="Anlagenschema">
  ${parts.join("")}

  <!-- storage tank -->
  <g class="hit" data-key="storageTankTop">
    <rect x="270" y="36" width="100" height="${th}" rx="16" fill="${C.card}" stroke="${C.ink2}" stroke-width="1.6"/>
    <rect x="306" y="50" width="28" height="12" rx="3" fill="none" stroke="${C.line}" stroke-width="1.2"/>
  </g>
  ${this._dot(286, at(0.19), "storageTankTop", 298, at(0.19) + 4)}
  ${this._dot(286, at(0.41), "heatBufferTop", 298, at(0.41) + 4)}
  ${this._dot(286, at(0.64), "heatBufferBottom", 298, at(0.64) + 4)}
  ${this._dot(286, at(0.87), "storageTankReference", 298, at(0.87) + 4)}
  ${heater ? `<g class="hit" data-key="heatingElementStage">
    <rect x="255" y="${tankBottom + 10}" width="130" height="22" rx="11" fill="${C.warn}"/>
    <text x="320" y="${tankBottom + 25}" text-anchor="middle" class="chip" fill="${C.card}">Heizpatrone läuft</text>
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
  ${pos("pv2HeatPower") || pos("sum_heatEnergyPv2heat") || pos("sum_runningTimePv2heat") ? `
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
  .solvis .top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; margin-bottom: 4px; }
  .solvis .title { font-family: "Instrument Serif", Georgia, serif; font-size: 30px; line-height: 1; flex: 1; }
  .solvis .status { display: inline-flex; align-items: center; gap: 6px; background: ${C.paper};
    border-radius: 999px; padding: 4px 10px; font-size: 12px; font-weight: 700; color: ${C.ink2}; }
  .solvis .status i { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  .solvis .meta { font-size: 12px; color: ${C.mute}; }
  .solvis .pick { font: inherit; font-size: 12px; font-weight: 700; color: ${C.ink2}; background: ${C.paper};
    border: none; border-radius: 999px; padding: 4px 8px; cursor: pointer; max-width: 160px; }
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
  .solvis .spin { transform-box: view-box; animation: solvis-spin 2000ms linear infinite; }
  @keyframes solvis-flow { to { stroke-dashoffset: -14; } }
  @keyframes solvis-spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .solvis .flow { display: none; } .solvis .spin { animation: none; } }
  @media (max-width: 520px) { .solvis .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
<div class="solvis">
  <div class="top">
    <div class="title">${this._config.title ?? "Heizung"}</div>
    ${this._deviceList.length > 1 ? `<select class="pick" data-field="device_id" aria-label="Anlage">
      ${this._deviceList.map((d) => `<option value="${d.id}"${d.id === this._device ? " selected" : ""}>${esc(d.name)}</option>`).join("")}
    </select>` : ""}
    <select class="pick" data-field="heat_source" aria-label="Ansicht">
      ${[["auto", "Automatisch"], ["heat_pump", "Wärmepumpe"], ["burner", "Brenner"], ["hybrid", "WP + Brenner"]]
        .map(([v, l]) => `<option value="${v}"${v === source ? " selected" : ""}>${l}</option>`).join("")}
    </select>
    ${pill ? `<span class="status hit" data-key="${hasHp ? "statusHp" : "burnerPower"}"><i style="background:${statusDot}"></i>${pill}</span>` : ""}
    ${outdoor !== null ? `<span class="meta hit" data-key="outdoorTemp">Außen ${fmt(outdoor)}°</span>` : ""}
  </div>
  ${svg}
  <div class="kpis">
    ${[
      hasHp && kpi("Heizleistung", fmt(hpPower), "kW", "hpPower", hpRunning && hpElec ? `aus ${fmt(hpElec)} kW Strom` : ""),
      hasHp && kpi("COP", hpRunning ? fmt(cop) : "–", copToday ? `heute ${fmt(copToday)}` : "", "hpElectricalInputPower"),
      hasHp && kpi("Strom", fmt(elecToday), "kWh heute", "sum_electricalEnergyHeatPump"),
      hasBurner && kpi("Brenner", fmt(burnerOn ? burnerPower ?? 0 : 0), "kW", "burnerPower"),
      hasBurner && kpi("Brenner-Wärme", fmt(this._today("sum_heatEnergyGasBurner") ?? this._today("sum_heatEnergyOilBurner")), "kWh heute", "sum_heatEnergyGasBurner"),
      hasSolar && kpi("Solar", fmt(this._today("sum_heatEnergySolar")), "kWh heute", "sum_heatEnergySolar"),
      this._has("sum_heatEnergyElectricalHeatingElement") && kpi("Heizpatrone", fmt(heaterToday), "kWh heute", "sum_heatEnergyElectricalHeatingElement"),
    ].filter(Boolean).slice(0, 4).join("")}
  </div>
</div>
</ha-card>`;

    this.querySelectorAll("select.pick").forEach((el) => {
      el.addEventListener("click", (ev) => ev.stopPropagation());
      el.addEventListener("change", () => this._choose(el.dataset.field, el.value));
    });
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
