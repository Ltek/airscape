// Airscape (Ltek): the admin page (sidebar → Airscape, or Settings → Devices & services → Airscape (Ltek) →
// Configure). Overview with live controls, and every setting on its own tab. Plain JS, no build step; it draws its
// own searchable pickers so it doesn't depend on Home Assistant's internal elements. Same look as Easy Alerts & Popups.

const DOMAIN = "airscape";
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const KEEP_CODE = "__keep__";

const LABEL = {
  rules: { average: "Average", highest: "Highest", lowest: "Lowest", median: "Median", first: "First available" },
  presets: { low: "Low speed", medium: "Medium speed", high: "High speed", constant: "Constant speed" },
  manual_start: { constant: "Set the run mode to Constant", multi: "Set the run mode to Multi Speed", no_fan: "Set the run mode to No Fan", nothing: "Nothing" },
  open_when: { always: "Always", after_sunset: "Only after sunset", never: "Never" },
  close_when: { always: "Close them", ask: "Ask first", never: "Leave them" },
  wake_when: { time: "A time", dawn: "Dawn", sunrise: "Sunrise" },
  notify_modes: { off: "Off", once: "Once", repeat: "Repeat" },
  season_actions: { remind: "Remind me", auto: "Switch on its own", none: "Nothing" },
  months: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  repeat_stop: { default: "Default", max: "After a number of times", ack: "Until acknowledged" },
  action_how: { yaml: "Write actions", script: "Run a script", automation: "Run an automation" },
  disarm_methods: { none: "Nothing", house_modes: "House Modes", alarm_panel: "Alarm panel", script: "A script" },
  alarm_states: { disarmed: "Disarmed", armed_home: "Armed home", armed_away: "Armed away", armed_night: "Armed night", armed_vacation: "Armed vacation", armed_custom_bypass: "Armed custom bypass" },
  events: { hibernate_on: "Hibernate turned on", hibernate_off: "Woke up from hibernate", fan_offline: "Fan offline", fan_online: "Fan back online", run_mode_on: "Run mode turned on", run_mode_off: "Run mode turned off", fan_started: "Fan started", fan_stopped: "Fan stopped (after the delay)", safety_stop: "Window or temperature stop", cooling_available: "Cooling available", start_blocked: "Start refused" },
  alerts: { safety: "Window stop", too_warm: "Temperature stop (too warm)", blocked: "Start refused", cooling: "Cooling available", bypass: "Bypass: run-mode switches", bypass_fan: "Bypass: run-mode-or-fan switches", fan_started: "Fan started", fan_stopped: "Fan stopped", run_mode_on: "Run mode turned on", run_mode_off: "Run mode turned off", offline: "Fan offline", hibernate_stop: "Fan started while hibernating", season: "Season start and end", season_hint: "Weather hint", idle_hint: "Not used for a while" },
};
const TABS = [["overview", "Overview"], ["runmode", "Run Mode"], ["actions", "Actions"], ["season", "Seasons"],
  ["notifications", "Notifications"], ["settings", "Settings"]];
// Links to the tabs of earlier builds
const OLD_TABS = { programs: "runmode", temperatures: "runmode", safety: "actions", shades: "actions", alarm: "actions", starting: "actions", stopping: "actions" };

/** A settings row, as Home Assistant's own pages: the title and a description on the left, the control beside them. */
const SROW = (title, desc, ctl, err = "", wide = false) => `<div class="srow ${wide ? "wide" : ""}"><div class="sinfo"><div class="stitle">${title}</div>${desc ? `<div class="sdesc">${desc}</div>` : ""}${err ? `<div class="errtxt">${esc(err)}</div>` : ""}</div><div class="sctl">${ctl}</div></div>`;
const SWITCH = (attrs, on, label) => `<label class="tgl" title="${esc(label)}"><input type="checkbox" ${attrs} ${on ? "checked" : ""} aria-label="${esc(label)}"><span></span></label>`;
const get = (obj, path) => path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), obj);
function setPath(obj, path, value) {
  const keys = path.split(".");
  let o = obj;
  for (let i = 0; i < keys.length - 1; i++) {
    const k = keys[i];
    if (o[k] == null || typeof o[k] !== "object") o[k] = /^\d+$/.test(keys[i + 1]) ? [] : {};
    else o[k] = Array.isArray(o[k]) ? [...o[k]] : { ...o[k] };
    o = o[k];
  }
  o[keys[keys.length - 1]] = value;
}
const clone = (v) => JSON.parse(JSON.stringify(v ?? null));
const ago = (iso) => {
  if (!iso) return "";
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return new Date(iso).toLocaleString();
};

class AirscapePanel extends HTMLElement {
  constructor() {
    super();
    this._tab = "overview";
    this._state = null;
    this._draft = null;       // the settings being edited (a copy of state.options)
    this._errors = {};
    this._open = null;        // the open picker
    this._q = {};             // picker search text
    this._msg = null;
    this._entryId = null;
  }

  set hass(h) {
    const first = !this._hass;
    this._hass = h;
    try { this.style.colorScheme = h?.themes?.darkMode === false ? "light" : h?.themes?.darkMode ? "dark" : ""; } catch (_) {}
    if (first) this._init();
  }
  get hass() { return this._hass; }
  set narrow(v) { this._narrow = v; if (this._root) this._render(); }
  set panel(_) {}

  connectedCallback() {
    // A property set before this element was defined sits on the instance: move it to the setter.
    for (const prop of ["hass", "narrow", "panel"]) {
      if (Object.prototype.hasOwnProperty.call(this, prop)) { const v = this[prop]; delete this[prop]; this[prop] = v; }
    }
    if (this._root) { this._startPoll(); return; }
    this._root = this.attachShadow({ mode: "open" });
    this._root.innerHTML = `<style>${STYLE}</style><div id="main"></div>`;
    this._main = this._root.getElementById("main");
    this._root.addEventListener("click", (e) => this._onClick(e));
    this._root.addEventListener("mousedown", (e) => { if (e.target.closest("[data-pick]")) e.preventDefault(); });
    this._root.addEventListener("input", (e) => this._onInput(e));
    this._root.addEventListener("change", (e) => this._onChange(e));
    this._root.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || !e.target.classList?.contains("combo-in")) return;
      const o = this._root.querySelector(`[data-list="${CSS.escape(e.target.dataset.q)}"] .opt[data-pick]`);
      if (o) { e.preventDefault(); o.click(); }
    });
    this._root.addEventListener("focusin", (e) => {
      const c = e.target.closest(".combo");
      if (c) { this._open = c.dataset.combo; this._renderCombo(c.dataset.combo); }
    });
    this._root.addEventListener("focusout", (e) => {
      const c = e.target.closest(".combo");
      if (c) setTimeout(() => {
        if (!this._root.activeElement?.closest?.(`.combo[data-combo="${CSS.escape(c.dataset.combo)}"]`)) {
          if (this._open === c.dataset.combo) this._open = null;
          this._renderCombo(c.dataset.combo);
        }
      }, 150);
    });
    this._render();
    if (this._hass) this._init();
    this._startPoll();
  }

  disconnectedCallback() { clearInterval(this._poll); this._poll = null; }

  _startPoll() {
    clearInterval(this._poll);
    this._poll = setInterval(() => { if (this._tab === "overview" && !document.hidden) this._reload(true); }, 3000);
  }

  async _ws(msg) { return this._hass.callWS(msg); }

  async _init() {
    if (this._inited || !this._root || !this._hass) return;
    this._inited = true;
    try {
      const q = new URLSearchParams(location.search);
      const tab = OLD_TABS[q.get("tab")] || q.get("tab");
      if (tab && TABS.some(([k]) => k === tab)) this._tab = tab;
      if (q.get("entry")) this._entryId = q.get("entry");
    } catch (_) {}
    await this._reload();
  }

  async _reload(quiet = false) {
    try {
      const st = await this._ws({ type: `${DOMAIN}/admin/state`, ...(this._entryId ? { entry_id: this._entryId } : {}) });
      this._state = st;
      if (!st.error) {
        this._entryId = st.entry_id;
        if (!this._draft) this._draft = clone(st.options);
      }
    } catch (err) {
      if (!quiet) this._state = { error: err?.message || String(err) };
    }
    if (quiet && this._tab !== "overview") return;
    if (quiet && this._root.activeElement && this._root.activeElement.closest?.(".body")) { this._renderOverviewLive(); return; }
    this._render();
  }

  // ------------------------------------------------------------------ draft
  _val(path) { return get(this._draft, path); }
  _set(path, value, redraw = false) {
    setPath(this._draft, path, value);
    const top = path.split(".")[0];
    delete this._errors[top];
    if (redraw) this._render(); else this._renderSaveBar();
  }
  _changes() {
    const out = {};
    const saved = this._state?.options || {};
    for (const k of Object.keys(this._draft || {})) {
      if (JSON.stringify(this._draft[k]) !== JSON.stringify(saved[k])) out[k] = this._draft[k];
    }
    return out;
  }
  async _save() {
    const changes = this._changes();
    if (!Object.keys(changes).length) return;
    this._saving = true; this._renderSaveBar();
    try {
      const res = await this._ws({ type: `${DOMAIN}/admin/save`, entry_id: this._entryId, options: changes });
      this._saving = false;
      if (!res.saved) {
        this._errors = res.errors || {};
        this._msg = { err: true, text: `Not saved: ${Object.keys(this._errors).length} setting(s) need fixing (shown in red).` };
        this._render();
        return;
      }
      this._errors = {};
      this._draft = null;
      this._msg = { text: "Saved." };
      await this._reload();
    } catch (err) {
      this._saving = false;
      this._msg = { err: true, text: err?.message || String(err) };
      this._render();
    }
  }
  _discard() { this._draft = clone(this._state.options); this._errors = {}; this._render(); }

  async _cmd(command, value, key) {
    try {
      await this._ws({ type: `${DOMAIN}/admin/command`, entry_id: this._entryId, command, ...(value !== undefined ? { value } : {}), ...(key ? { key } : {}) });
      this._msg = null;
    } catch (err) {
      this._msg = { err: true, text: err?.message || String(err) };
    }
    await this._reload();
  }

  // ------------------------------------------------------------------ render
  _render() {
    if (!this._main) return;
    const a = this._root.activeElement;
    const keep = a && (a.dataset?.k || a.dataset?.q) ? { sel: a.dataset.k ? `[data-k="${CSS.escape(a.dataset.k)}"]` : `[data-q="${CSS.escape(a.dataset.q)}"]`, start: a.selectionStart, end: a.selectionEnd } : null;
    this._renderNow();
    if (keep) {
      const b = this._root.querySelector(keep.sel);
      if (b) { b.focus(); try { if (keep.start != null) b.setSelectionRange(keep.start, keep.end); } catch (_) {} }
    }
  }

  _renderNow() {
    const st = this._state;
    const fans = st?.fans || [];
    const foot = `<div class="foot"><a class="star" href="https://github.com/Ltek/airscape" target="_blank" rel="noopener">⭐ Star on GitHub</a>
      <a class="issue" href="https://github.com/Ltek/airscape/issues" target="_blank" rel="noopener">🐛 Report an issue</a>
      ${st?.version ? `<span class="ver">v${esc(st.version)}</span>` : ""}</div>`;
    let body;
    if (!st) body = `<div class="muted pad">Loading…</div>`;
    else if (st.error) body = `<div class="hc"><div class="pad">${esc(st.error)}<div class="muted">Add the fan under Settings → Devices & services → Add integration → Airscape (Ltek).</div></div></div>`;
    else body = this._foldBar() + ({ overview: () => this._renderOverview(), runmode: () => this._renderRunMode(),
      actions: () => this._renderActions(), season: () => this._renderSeason(),
      notifications: () => this._renderNotify(), settings: () => this._renderSettings() })[this._tab]();
    this._main.innerHTML = `
      <div class="top">
        <div class="lead">${this._narrow ? `<button class="icon menu" data-act="menu" title="Menu"><svg viewBox="0 0 24 24" width="24" height="24"><path fill="currentColor" d="M3 6h18v2H3zm0 5h18v2H3zm0 5h18v2H3z"/></svg></button>` : ""}
          <div class="title">Airscape</div>
          ${fans.length > 1 ? `<select class="fanpick" data-act-change="fan">${fans.map((f) => `<option value="${esc(f.entry_id)}" ${f.entry_id === this._entryId ? "selected" : ""}>${esc(f.title)}</option>`).join("")}</select>` : ""}</div>
        <div class="tabs">${TABS.map(([k, l]) => `<button class="tab ${this._tab === k ? "on" : ""}" data-act="tab" data-v="${k}">${l}</button>`).join("")}</div>
        <div></div>
      </div>
      ${this._msg ? `<div class="msg ${this._msg.err ? "err" : ""}">${esc(this._msg.text)}<button class="icon" data-act="msg-x">✕</button></div>` : ""}
      <div class="body v2">${body}<div id="savebar"></div>${foot}</div>`;
    this._renderSaveBar();
  }

  _renderSaveBar() {
    const bar = this._root?.getElementById("savebar");
    if (!bar) return;
    const n = this._state && !this._state.error && this._draft ? Object.keys(this._changes()).length : 0;
    bar.className = n ? "savebar on" : "savebar";
    bar.innerHTML = n ? `<span>${n} unsaved change${n > 1 ? "s" : ""}</span><div class="grow"></div>
      <button class="btn" data-act="discard">Discard</button>
      <button class="btn accent" data-act="save" ${this._saving ? "disabled" : ""}>${this._saving ? "Saving…" : "Save"}</button>` : "";
  }

  // ------------------------------------------------------------------ controls
  _err(path) { return this._errors[path.split(".")[0]] || ""; }
  _num(path, { min, max, step = 1, unit = "", placeholder = "" } = {}) {
    const v = this._val(path);
    return `<span class="numwrap"><input type="number" data-k="${path}" data-type="num" ${min != null ? `min="${min}"` : ""} ${max != null ? `max="${max}"` : ""} step="${step}" value="${esc(v ?? "")}" placeholder="${esc(placeholder)}">${unit ? `<span class="unit">${esc(unit)}</span>` : ""}</span>`;
  }
  _bool(path, label) { return SWITCH(`data-k="${path}" data-type="bool"`, !!this._val(path), label); }
  _text(path, placeholder = "") { return `<input data-k="${path}" data-type="text" value="${esc(this._val(path) ?? "")}" placeholder="${esc(placeholder)}">`; }
  _select(path, choices, labels, redraw = false) {
    const v = this._val(path);
    return `<select data-k="${path}" data-type="select" ${redraw ? 'data-redraw="1"' : ""}>${choices.map((c) => `<option value="${esc(c)}" ${c === v ? "selected" : ""}>${esc(labels?.[c] ?? c)}</option>`).join("")}</select>`;
  }
  _seg(path, choices, labels) {
    const v = this._val(path);
    return `<div class="seg">${choices.map((c) => `<button class="${c === v ? "on" : ""}" data-act="seg" data-k="${path}" data-v="${esc(c)}">${esc(labels?.[c] ?? c)}</button>`).join("")}</div>`;
  }

  /** A searchable picker. kind: "entity" (domains), "notify", "label". multi: a list of chips. */
  _combo(path, { kind = "entity", domains = [], multi = false, filter = null, placeholder = "Search…" } = {}) {
    const v = this._val(path);
    const vals = multi ? (v || []) : (v ? [v] : []);
    const chips = vals.map((x) => `<span class="chip" title="${esc(x)}">${esc(this._name(kind, x))}<button data-act="chip-x" data-k="${path}" data-v="${esc(x)}" title="Remove">✕</button></span>`).join("");
    const showInput = multi || !vals.length;
    this._comboDefs ||= {};
    this._comboDefs[path] = { kind, domains, multi, filter };
    return `<div class="combo" data-combo="${path}">${chips ? `<div class="chips">${chips}</div>` : ""}
      ${showInput ? `<input class="combo-in" data-q="${path}" value="${esc(this._q[path] || "")}" placeholder="${esc(placeholder)}" autocomplete="off">` : ""}
      <div class="combo-list" data-list="${path}"></div></div>`;
  }
  _name(kind, id) {
    if (kind === "label") return this._state?.labels?.find((l) => l.id === id)?.name || id;
    if (kind === "notify") return id;
    const s = this._hass?.states?.[id];
    return s?.attributes?.friendly_name ? `${s.attributes.friendly_name}` : id;
  }
  _options(path) {
    const d = this._comboDefs?.[path] || {};
    if (d.kind === "label") return (this._state?.labels || []).map((l) => ({ value: l.id, label: l.name, hint: l.id }));
    if (d.kind === "notify") {
      const svc = Object.keys(this._hass?.services?.notify || {}).sort();
      return svc.map((s) => ({ value: `notify.${s}`, label: `notify.${s}` }));
    }
    const states = Object.values(this._hass?.states || {});
    return states
      .filter((s) => !d.domains?.length || d.domains.includes(s.entity_id.split(".")[0]))
      .filter((s) => !d.filter || d.filter(s))
      .map((s) => ({ value: s.entity_id, label: s.attributes?.friendly_name || s.entity_id, hint: `${s.entity_id} · ${s.state}${s.attributes?.unit_of_measurement ? ` ${s.attributes.unit_of_measurement}` : ""}` }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }
  _renderCombo(path) {
    const list = this._root.querySelector(`[data-list="${CSS.escape(path)}"]`);
    if (!list) return;
    if (this._open !== path) { list.innerHTML = ""; list.classList.remove("open"); return; }
    const d = this._comboDefs?.[path] || {};
    const have = new Set(d.multi ? (this._val(path) || []) : []);
    const q = (this._q[path] || "").trim().toLowerCase();
    let opts = this._options(path).filter((o) => !have.has(o.value));
    if (q) opts = opts.filter((o) => `${o.label} ${o.hint || ""} ${o.value}`.toLowerCase().includes(q));
    const custom = q && d.kind === "notify" && !opts.some((o) => o.value.toLowerCase() === q);
    list.innerHTML = opts.slice(0, 60).map((o) => `<div class="opt" data-pick="${esc(o.value)}" data-k="${path}"><b>${esc(o.label)}</b>${o.hint ? `<small>${esc(o.hint)}</small>` : ""}</div>`).join("")
      + (custom ? `<div class="opt" data-pick="${esc(this._q[path].trim())}" data-k="${path}"><b>Use “${esc(this._q[path].trim())}”</b><small>not in the list</small></div>` : "")
      + (!opts.length && !custom ? `<div class="opt none">${q ? "Nothing matches" : "Nothing to choose"}</div>` : "");
    list.classList.add("open");
  }
  _isTemp(s) {
    const u = s.attributes?.unit_of_measurement;
    return s.attributes?.device_class === "temperature" || u === "°F" || u === "°C";
  }

  /** Speed steps: a preset and minutes after the step before. */
  _steps(path) {
    const steps = this._val(path) || [];
    const presets = this._state.choices.presets;
    return `<div class="rows">${steps.map((s, i) => `<div class="lrow">
        <span class="n">${i + 1}</span>
        ${this._select(`${path}.${i}.speed`, presets, LABEL.presets)}
        <span class="unit">${i === 0 ? "when it starts, after" : "then after"}</span>
        ${this._num(`${path}.${i}.after`, { min: 0, max: 600, unit: "min" })}
        <div class="grow"></div>
        <button class="ibtn" data-act="row-up" data-k="${path}" data-v="${i}" title="Move up" ${i === 0 ? "disabled" : ""}><ha-icon icon="mdi:arrow-up"></ha-icon></button>
        <button class="ibtn del" data-act="row-del" data-k="${path}" data-v="${i}" title="Remove"><ha-icon icon="mdi:delete-outline"></ha-icon></button>
      </div>`).join("") || `<div class="muted">No steps.</div>`}
      <button class="btn small" data-act="row-add" data-k="${path}" data-v='{"speed":"low","after":15}'>+ Add a step</button></div>`;
  }

  /** Shades: a cover and the position to move it to. */
  _shadeRows(path, def) {
    const rows = this._val(path) || [];
    return `<div class="rows">${rows.map((r, i) => `<div class="lrow">
        <div class="grow">${this._combo(`${path}.${i}.entity`, { domains: ["cover"], placeholder: "Pick a shade…" })}</div>
        <input type="range" min="0" max="100" step="1" data-k="${path}.${i}.position" data-type="num" value="${esc(r.position ?? def)}" class="rng">
        <span class="pos">${esc(r.position ?? def)} %</span>
        <button class="ibtn del" data-act="row-del" data-k="${path}" data-v="${i}" title="Remove"><ha-icon icon="mdi:delete-outline"></ha-icon></button>
      </div>`).join("") || `<div class="muted">No shades.</div>`}
      <button class="btn small" data-act="row-add" data-k="${path}" data-v='{"entity":"","position":${def}}'>+ Add a shade</button></div>`;
  }

  /** A section that folds. All start closed; what's opened stays open on redraws; one with an error opens itself. */
  _fold(title, inner, summary = "", fixed = this._tab === "overview") {
    // The Overview tab is a status page: its sections are always open (except the History Log, passed fixed=false).
    if (fixed) return `<div class="hc fold"><h2 class="fold-title"><span class="ft">${title}</span>${summary ? `<span class="fsum">${summary}</span>` : ""}</h2>${inner}</div>`;
    const key = `${this._tab}:${title.replace(/<[^>]*>/g, "")}`;
    (this._foldKeys ||= []).push(key);
    const open = this._openCards?.has(key) || inner.includes('class="errtxt');
    return `<div class="hc fold cfold ${open ? "" : "shut"}"><h2 class="fold-title" data-act="fold" data-v="${esc(key)}">
      <span class="ft">${title}</span>${summary ? `<span class="fsum">${summary}</span>` : ""}<span class="chev"></span></h2>
      <div class="fbody">${inner}</div></div>`;
  }
  _card(title, intro, rows, summary = "") {
    if (this._flat) return this._sub(title, intro, rows, summary);
    return this._fold(title, `${intro ? `<div class="fold-intro">${intro}</div>` : ""}<div class="rowsbox">${rows}</div>`, summary);
  }
  _foldBar() {
    this._foldKeys = [];
    if (this._tab === "overview") return "";
    return `<div class="foldbar"><button class="linkbtn" data-act="fold-all" data-v="1">Expand all</button> · <button class="linkbtn" data-act="fold-all" data-v="0">Collapse all</button></div>`;
  }

  // ------------------------------------------------------------------ tabs
  _renderOverview() {
    const st = this._state, f = st.fan, e = st.engine || {}, ch = st.choices;
    const maxs = f.max_speed || 10;
    const fanState = !f.online ? `<span class="badge off">offline</span>` : f.speed ? `<span class="badge on">speed ${f.speed}</span>` : `<span class="badge">off</span>`;
    const tile = (icon, label, value) => `<div class="tile"><ha-icon icon="${icon}"></ha-icon><div><div class="tl">${label}</div><div class="tv">${value}</div></div></div>`;
    const temp = (v) => (v == null ? "—" : `${v}°`);
    const log = (e.log || []).slice(0, 12);
    const when = (iso) => (iso ? new Date(iso.length === 10 ? `${iso}T12:00:00` : iso).toLocaleDateString([], { month: "short", day: "numeric" }) : "");
    const nc = e.next_change;
    const banners = (e.hibernating ? `<div class="banner sleep"><ha-icon icon="mdi:sleep"></ha-icon><div class="grow"><b>Hibernating</b>${e.hibernate_since ? ` since ${esc(when(e.hibernate_since))}` : ""}${nc?.kind === "start" ? ` · the season starts ${esc(when(nc.date))}` : ""}. The run mode is Off${this._val("hibernate_stop_fan") !== false ? " and the fan is kept off" : ""}.</div><button class="btn accent" data-act="hibernate" data-v="0">Wake up</button></div>` : "")
      + (e.offline_since ? `<div class="banner off"><ha-icon icon="mdi:lan-disconnect"></ha-icon><div class="grow"><b>The fan isn't answering</b> since ${esc(new Date(e.offline_since).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }))}.${e.watchdog_on ? "" : " The watchdog is off while hibernating."}</div></div>` : "");
    return banners + this._fold(`${esc(st.title)}`, `
        <div class="tiles" id="live-tiles">${this._tilesHtml()}</div>
        ${SROW("Run mode", "What the fan is set up to do. Off: nothing runs on its own.",
          `<div class="seg">${ch.run_modes.map((m) => `<button class="${m === e.run_mode ? "on" : ""}" data-act="run-mode" data-v="${esc(m)}" ${e.hibernating && m !== "Off" ? 'disabled title="Hibernating: wake up first"' : ""}>${esc(m)}</button>`).join("")}</div>`)}
        ${SROW("Fan speed", `0 is off, ${maxs} is the highest. Starting is refused when the start checks say no.`,
          `<div class="speed"><button class="btn" data-act="speed" data-v="${Math.max(0, f.speed - 1)}" ${f.speed ? "" : "disabled"}>−</button>
           ${Array.from({ length: maxs + 1 }, (_, i) => `<button class="sp ${i === f.speed ? "on" : ""}" data-act="speed" data-v="${i}" ${e.hibernating && this._val("hibernate_stop_fan") !== false && i > 0 ? "disabled" : ""}>${i === 0 ? "Off" : i}</button>`).join("")}
           <button class="btn" data-act="speed" data-v="${Math.min(maxs, f.speed + 1)}">+</button></div>`)}
        ${SROW("Quick actions", "", `<div class="row-btns"><button class="btn" data-act="cmd" data-v="open_shades"><ha-icon icon="mdi:roller-shade"></ha-icon> Open shades</button>
          <button class="btn" data-act="cmd" data-v="close_shades"><ha-icon icon="mdi:roller-shade-closed"></ha-icon> Close shades</button>
          <button class="btn" data-act="cmd" data-v="add_time" ${f.speed ? "" : "disabled"}><ha-icon icon="mdi:timer-plus-outline"></ha-icon> Add an hour</button>
          ${e.hibernating ? `<button class="btn" data-act="hibernate" data-v="0"><ha-icon icon="mdi:fan-clock"></ha-icon> Wake up</button>` : `<button class="btn" data-act="hibernate" data-v="1"><ha-icon icon="mdi:sleep"></ha-icon> Hibernate</button>`}</div>`)}`,
        `${fanState} <span class="badge">${esc(e.hibernating ? "Hibernating" : e.run_mode || "")}</span>`)
      + this._fold("House", `
        <div class="tiles">
          ${tile("mdi:home-thermometer-outline", "Indoor", temp(e.indoor))}
          ${tile("mdi:thermometer", "Outdoor", temp(e.outdoor))}
          ${tile("mdi:snowflake-thermometer", "Cooling available", e.cooling_available == null ? "—" : e.cooling_available ? "Yes" : "No")}
          ${tile("mdi:window-open-variant", "Windows open", e.windows_open == null ? "unknown" : e.windows_open ? "Yes" : "All closed")}
        </div>
        ${!(e.windows || []).length ? `<div class="fold-intro muted">No window sensors chosen yet: the window stop and start check are off. Set them on the <a href="#" data-act="tab" data-v="actions">Actions</a> tab.</div>` : ""}`,
        "")
      + this._fold("History Log", `
        <div class="fold-intro">Running: <b>${esc(e.program || "Idle")}</b>${e.last_stop ? ` · Last stop: <b>${esc(e.last_stop.reason)}</b> (${esc(ago(e.last_stop.time))})` : ""}${e.blocked_reason ? ` · <span class="warntxt">Sleep and Wake held: ${esc(e.blocked_reason)}</span>` : ""}</div>
        ${log.length ? `<div class="list">${log.map((l) => `<div class="item"><span class="kind">${esc(l.kind)}</span><div class="grow">${esc(l.text)}</div><span class="muted nowrap">${esc(ago(l.time))}</span></div>`).join("")}</div>` : `<div class="empty">Nothing yet.</div>`}`,
        `${esc(e.program || "Idle")}${e.last_stop ? ` · last stop: ${esc(e.last_stop.reason)}` : ""}`, false);
  }
  _tilesHtml() {
    const f = this._state.fan;
    const tile = (icon, label, value) => `<div class="tile"><ha-icon icon="${icon}"></ha-icon><div><div class="tl">${label}</div><div class="tv">${value}</div></div></div>`;
    return `${tile("mdi:home-roof", "Attic", f.attic == null ? "—" : `${f.attic}°`)}
      ${tile("mdi:timer-outline", "Timer", f.timer ? `${f.timer} min` : "—")}
      ${tile("mdi:weather-windy", "Airflow", f.cfm != null ? `${f.cfm} CFM` : "—")}
      ${tile("mdi:flash", "Power", f.power != null ? `${f.power} W` : "—")}`;
  }
  _renderOverviewLive() {
    const t = this._root.getElementById("live-tiles");
    if (t) t.innerHTML = this._tilesHtml();
  }

  /** A heading inside a section. */
  _subh(text) { return `<div class="subh">${text}</div>`; }

  /** An event's own actions: written here, a script, or an automation, with the event's values as variables. */
  _yourActions(t) {
    const how = this._val(`actions_${t}_how`) || "yaml";
    const v = String(this._val(`actions_${t}`) || "");
    let ctl;
    if (how === "script") ctl = SROW("Script", "It gets the event's values as variables.", this._combo(`actions_${t}_script`, { domains: ["script"], placeholder: "Pick a script…" }), this._err(`actions_${t}_script`));
    else if (how === "automation") ctl = SROW("Automation", "Run as if triggered, with the event's values as variables.", this._combo(`actions_${t}_automation`, { domains: ["automation"], placeholder: "Pick an automation…" }), this._err(`actions_${t}_automation`))
      + SROW("Skip its conditions", "", this._bool(`actions_${t}_skip_conditions`, "Skip conditions"));
    else ctl = SROW("Actions", "YAML, as in a script (in the script editor: the three-dot menu → Edit in YAML, then copy it here).",
      `<textarea rows="${Math.min(16, Math.max(4, v.split("\n").length + 1))}" data-k="actions_${t}" data-type="text" spellcheck="false" placeholder="- action: notify.parent_phones&#10;  data:&#10;    message: &quot;{{ reason }}&quot;">${esc(v)}</textarea>`, this._err(`actions_${t}`), true);
    return this._subh("Your actions")
      + `<div class="fold-intro muted">Run after Airscape's own steps. Values: <code>type</code>, <code>run_mode</code>, <code>previous</code>, <code>reason</code>, <code>speed</code>, <code>indoor</code>, <code>outdoor</code>. Also fired as <code>airscape_event</code> (type <code>${esc(t)}</code>).</div>`
      + SROW("How", "", this._seg(`actions_${t}_how`, this._state.choices.action_how, LABEL.action_how)) + ctl;
  }
  _actionsSummary(t) {
    const how = this._val(`actions_${t}_how`) || "yaml";
    if (how === "yaml") return String(this._val(`actions_${t}`) || "").trim() ? `<span class="badge on">your actions</span>` : "";
    const target = this._val(`actions_${t}_${how}`);
    return target ? `<span class="badge on">${esc(this._name("entity", target))}</span>` : "";
  }
  /** A section for an event: optional settings rows, then Your actions. */
  _event(t, intro = "", rows = "", summary = "") {
    return this._card(LABEL.events[t] || t, intro, rows + this._yourActions(t), [summary, this._actionsSummary(t)].filter(Boolean).join(" "));
  }

  /** A part inside a panel that folds: a flat row with its title and a summary; folded to begin with. */
  _sub(title, intro, rows, summary = "") {
    const key = `${this._tab}:sub:${this._scope ? `${this._scope}:` : ""}${title.replace(/<[^>]*>/g, "")}`;
    (this._foldKeys ||= []).push(key);
    const body = (intro ? `<div class="fold-intro muted">${intro}</div>` : "") + rows;
    const open = this._openCards?.has(key) || body.includes('class="errtxt');
    return `<div class="sfold ${open ? "" : "shut"}"><div class="sfold-h" data-act="fold" data-v="${esc(key)}">
      <span class="sft">${title}</span>${summary ? `<span class="fsum">${summary}</span>` : ""}<span class="chev"></span></div>
      <div class="sfold-b">${body}</div></div>`;
  }

  // ---- Run Mode: two panels, Modes and Temperatures, set once and rarely changed
  _renderRunMode() {
    const ch = this._state.choices, e = this._state.engine || {};
    const maxs = this._state.fan.max_speed || 10;
    const ww = this._val("wake_when") || "time";
    const nextWake = e.next_wake ? new Date(e.next_wake).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" }) : "";
    const steps = (path) => (this._val(path) || []).map((x) => LABEL.presets[x.speed]?.replace(" speed", "")).join(" → ");
    const wakeAt = ww === "time" ? (this._val("wake_time") || "").slice(0, 5) || "off"
      : `${LABEL.wake_when[ww]}${Number(this._val("wake_offset")) ? ` ${Number(this._val("wake_offset")) > 0 ? "+" : ""}${this._val("wake_offset")} min` : ""}`;
    const temp = (s) => this._isTemp(s);
    const presets = ch.speed_presets.map((k) => `${LABEL.presets[k.replace("_speed", "")].replace(" speed", "")} ${e.presets?.[k] ?? "?"}`).join(" · ");
    const modes =
      this._sub("Speed presets", "The speeds Sleep and Wake use. A change applies at once.",
        SROW("Presets", "", `<div class="presets">${ch.speed_presets.map((k) => `<label>${esc(LABEL.presets[k.replace("_speed", "")])}<input type="number" min="1" max="${maxs}" data-preset="${k}" value="${esc(e.presets?.[k] ?? "")}"></label>`).join("")}</div>`),
        esc(presets))
      + this._sub("Sleep (Multi Speed and Constant)", "Runs when the run mode is <b>Multi Speed</b> or <b>Constant</b> and the entity below has the state for the delay. Any run-mode change, stop or fan stop cancels it, and it never restarts the fan after a window or temperature stop.",
        SROW("Start when this entity…", "E.g. your house mode.", this._combo("program_entity", { placeholder: "Pick an entity…" }), this._err("program_entity"))
        + SROW("…has this state", this._val("program_entity") ? `Now: <b>${esc(this._hass?.states?.[this._val("program_entity")]?.state ?? "?")}</b>` : "", this._text("program_state", "Sleep"), this._err("program_state"))
        + SROW("…for", "", this._num("program_delay", { min: 0, max: 240, unit: "min" }), this._err("program_delay"))
        + SROW("Also start when turned on late", "When the run mode is turned on while that state already holds (e.g. after going to bed).", this._bool("program_if_already", "Also start when turned on late"))
        + SROW("Multi Speed steps", "Each step's minutes count from the step before.", this._steps("multi_steps"), this._err("multi_steps"), true)
        + SROW("Constant: only if the fan is off", "Off: Constant also changes a fan that is already running.", this._bool("constant_only_if_off", "Constant only if off")),
        `${esc(this._val("program_state") || "—")} +${esc(this._val("program_delay") ?? 0)} min · ${esc(steps("multi_steps"))}`)
      + this._sub("Wake", "The wake steps run then, winding the fan down for the morning.",
        SROW("Wake at", "Dawn and sunrise use your Home Assistant location.", this._seg("wake_when", ch.wake_when, LABEL.wake_when))
        + (ww === "time"
          ? SROW("Time", "Empty: no wake steps.", `<input type="time" step="60" data-k="wake_time" data-type="time" value="${esc((this._val("wake_time") || "").slice(0, 5))}">`, this._err("wake_time"))
          : SROW("Minutes before (−) or after (+)", nextWake ? `Next: <b>${esc(nextWake)}</b> (after saving)` : "E.g. −30 for half an hour before.", this._num("wake_offset", { min: -180, max: 180, unit: "min" }), this._err("wake_offset")))
        + SROW("Wake steps (Multi Speed)", "", this._steps("wake_multi_steps"), this._err("wake_multi_steps"), true)
        + SROW("Wake speed (Constant)", "", this._select("wake_constant", ch.presets, LABEL.presets))
        + SROW("Only wind down a running fan", "Off: the wake steps also start a fan that is off (the start checks still apply).", this._bool("wake_only_if_running", "Only a running fan")),
        `${esc(wakeAt)} · ${esc(steps("wake_multi_steps"))}`)
      + this._sub("Manual Start", "",
        SROW("When the fan is started while the run mode is Off", "At the wall control or in Home Assistant.", this._select("manual_start", ch.manual_start, LABEL.manual_start)),
        esc(LABEL.manual_start[this._val("manual_start")] || ""));
    const temps =
      this._sub("Indoor", `Now: <b>${e.indoor ?? "—"}°</b>`,
        SROW("Sensors", "Any number; unavailable ones are skipped.", this._combo("indoor_sensors", { domains: ["sensor"], multi: true, filter: temp }), this._err("indoor_sensors"))
        + SROW("Combine by", "", this._seg("indoor_rule", ch.rules, LABEL.rules)),
        `${e.indoor ?? "—"}° · ${esc(LABEL.rules[this._val("indoor_rule")] || "")} of ${(this._val("indoor_sensors") || []).length}`)
      + this._sub("Outdoor", `Now: <b>${e.outdoor ?? "—"}°</b>`,
        SROW("Sensors", "With two or more, <b>Lowest</b> means one sunny sensor can't stop the fan.", this._combo("outdoor_sensors", { domains: ["sensor"], multi: true, filter: temp }), this._err("outdoor_sensors"))
        + SROW("Combine by", "", this._seg("outdoor_rule", ch.rules, LABEL.rules)),
        `${e.outdoor ?? "—"}° · ${esc(LABEL.rules[this._val("outdoor_rule")] || "")} of ${(this._val("outdoor_sensors") || []).length}`)
      + this._sub("Cooling available", `Says the evening is cool enough to run the fan: a sensor, a notification (Notifications tab) and your actions. Now: <b>${e.cooling_available == null ? "—" : e.cooling_available ? "yes" : "no"}</b>`,
        SROW("Outside cooler than inside by at least", "Ignored with no indoor sensors.", this._num("cooling_margin", { min: 0, max: 30, step: 0.5, unit: "°" }), this._err("cooling_margin"))
        + SROW("And outside at or below", "Optional.", this._num("cooling_max_outdoor", { min: -40, max: 120, step: 0.5, unit: "°", placeholder: "any" }), this._err("cooling_max_outdoor"))
        + this._yourActions("cooling_available"),
        [`now ${e.cooling_available == null ? "—" : e.cooling_available ? "yes" : "no"} · ${esc(this._val("cooling_margin") ?? 0)}° cooler`, this._actionsSummary("cooling_available")].join(" "));
    // The two panels always show; the parts inside them fold.
    return this._fold("Modes", `<div class="parts">${modes}</div>`, "", true)
      + this._fold("Temperatures", `<div class="parts">${temps}</div>`, "", true);
  }

  _renderSeason() {
    const e = this._state.engine || {}, ch = this._state.choices;
    const seasons = this._val("seasons") || [];
    const md = (v) => { const [m, d] = String(v || "").split("-").map(Number); return m ? `${LABEL.months[m - 1]} ${d}` : "?"; };
    const nc = e.next_change;
    const when = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString([], { month: "short", day: "numeric" });
    const dateCtl = (i, which) => {
      const [m, d] = String(seasons[i]?.[which] || "01-01").split("-").map(Number);
      return `<select data-sd="${i}:${which}:m" class="mon">${LABEL.months.map((n, k) => `<option value="${k + 1}" ${k + 1 === m ? "selected" : ""}>${n}</option>`).join("")}</select>
        <input type="number" min="1" max="31" data-sd="${i}:${which}:d" value="${d || 1}" class="day">`;
    };
    const rows = seasons.map((x, i) => `<div class="lrow"><span class="unit">From</span>${dateCtl(i, "start")}<span class="unit">to</span>${dateCtl(i, "end")}
      <div class="grow"></div><button class="ibtn del" data-act="row-del" data-k="seasons" data-v="${i}" title="Remove"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div>`).join("");
    const hib = this._fold("Hibernate", `<div class="fold-intro">The off-season. While hibernating the run mode is Off and locked; Sleep, Wake, Manual Start, disarm, bypass, shades and cooling available stop. The <b>Hibernate</b> switch entity, the Overview and the season dates turn it on and off.</div><div class="rowsbox">`
        + SROW("Hibernating now", "Applies at once.", SWITCH(`data-hib="1"`, !!e.hibernating, "Hibernate"))
        + SROW("Keep the fan off", "When it starts (at the wall or anywhere), turn it off at once, open windows or not. Starts from Home Assistant are refused.", this._bool("hibernate_stop_fan", "Keep the fan off"))
        + SROW("Read the fan every", "While hibernating. A fan started at the wall is seen (and turned off) within this time.", this._num("hibernate_scan_interval", { min: 5, max: 3600, unit: "s" }), this._err("hibernate_scan_interval"))
        + SROW("Watchdog while hibernating", "Off: no offline alert while hibernating (e.g. when you unplug the fan for the winter). The watchdog itself is on the Settings tab.", this._bool("hibernate_watchdog", "Watchdog"))
        + "</div>", e.hibernating ? `<span class="badge on">hibernating</span>` : "awake", true);
    const dates = this._fold("Season dates", `<div class="fold-intro">Repeats every year. The end date is the last day of the season. A season may run over New Year.</div><div class="rowsbox">`
        + SROW("Seasons", "", `<div class="rows">${rows || `<div class="muted">No seasons.</div>`}
          <button class="btn small" data-act="row-add" data-k="seasons" data-v='{"start":"06-01","end":"06-30"}'>+ Add a season</button></div>`, this._err("seasons"), true)
        + SROW("When a season starts", "While hibernating. Remind me: a notification with <b>Wake up</b> and <b>Remind me in a week</b>.", this._seg("season_start_action", ch.season_actions, LABEL.season_actions))
        + SROW("When a season ends", "While awake. Remind me: <b>Hibernate now</b> and <b>Not yet</b> (in a week again).", this._seg("season_end_action", ch.season_actions, LABEL.season_actions))
        + SROW("At", "The time of day for season reminders and hints.", `<input type="time" step="60" data-k="season_time" data-type="time" value="${esc((this._val("season_time") || "").slice(0, 5))}">`, this._err("season_time"))
        + "</div>", seasons.length ? `${seasons.map((x) => `${md(x.start)} – ${md(x.end)}`).join(" · ")}${nc ? ` · next: ${nc.kind === "start" ? "starts" : "ends"} ${when(nc.date)}` : ""}` : "none", true);
    const hints = this._sub("Weather hint", "While hibernating: when the evenings are cool and the house is warm, ask whether to wake up. At most once a week.",
        SROW("On", "", this._bool("hint_enabled", "Weather hint"))
        + (this._val("hint_enabled") ? SROW("On at least", "", `<span class="numwrap">${this._num("hint_days", { min: 1, max: 30 })}<span class="unit">of the last</span>${this._num("hint_of", { min: 1, max: 30, unit: "days" })}</span>`, this._err("hint_days") || this._err("hint_of"))
          + SROW("A warm house", "Indoor at or above this, and cooling available (Temperatures).", this._num("hint_indoor_min", { min: -40, max: 120, step: 0.5, unit: "°" }), this._err("hint_indoor_min"))
          + SROW("In the evening", "", `<span class="numwrap"><input type="time" step="60" data-k="hint_from" data-type="time" value="${esc((this._val("hint_from") || "").slice(0, 5))}"><span class="unit">to</span><input type="time" step="60" data-k="hint_to" data-type="time" value="${esc((this._val("hint_to") || "").slice(0, 5))}"></span>`, this._err("hint_from") || this._err("hint_to")) : ""),
        this._val("hint_enabled") ? `${esc(this._val("hint_days"))} of ${esc(this._val("hint_of"))} days · now ${e.warm_evenings ?? 0}` : "off")
      + this._sub("Not used for a while", "While awake: when the fan hasn't run for a while and the run mode is Off, ask whether to hibernate. At most once a week.",
        SROW("On", "", this._bool("idle_enabled", "Idle suggestion"))
        + (this._val("idle_enabled") ? SROW("After", e.last_run ? `Last ran ${esc(when(e.last_run))}.` : "", this._num("idle_days", { min: 1, max: 365, unit: "days" }), this._err("idle_days")) : ""),
        this._val("idle_enabled") ? `${esc(this._val("idle_days"))} days` : "off");
    return hib + dates + this._fold("Hints", `<div class="parts">${hints}</div>`, "", true)
      + this._panels([
        ["Notifications", () => this._alertCard("season", "At a season's start or end: a reminder with buttons, or the news that it switched on its own (Season dates, above).")
          + this._alertCard("season_hint", "While hibernating: cool evenings and a warm house. Buttons: wake up, remind me in a week.")
          + this._alertCard("idle_hint", "While awake: the fan hasn't run for a while. Buttons: hibernate now, not yet.")
          + this._alertCard("hibernate_stop", "The fan started while hibernating and was turned off.")],
        ["Your actions", () => this._event("hibernate_on", "Hibernate was turned on: by you, the season's end or a notification. The run mode is Off by then.")
          + this._event("hibernate_off", "Woke up from hibernate.")],
      ]);
  }

  /** Panels that always show, with their parts as flat rows that fold. */
  _panels(list) {
    return list.map(([title, render]) => {
      this._flat = true;
      this._scope = title;
      let inner;
      try { inner = render(); } finally { this._flat = false; this._scope = ""; }
      return this._fold(title, `<div class="parts">${inner}</div>`, "", true);
    }).join("");
  }

  _renderActions() {
    return this._panels([["Starting", () => this._renderStarting()], ["Stopping", () => this._renderStopping()],
      ["Watchdog", () => this._event("fan_offline", "The fan hasn't answered for the watchdog's time (Settings tab).")
        + this._event("fan_online", "The fan answers again after being offline.")]]);
  }

  // ---- Starting: what's checked and done when the fan or the run mode starts
  _renderStarting() {
    const ch = this._state.choices, m = this._val("disarm_method");
    const guard = this._val("guard_alarm_entity");
    const stored = this._val("alarm_code") === KEEP_CODE;
    let method = "";
    if (m === "house_modes") method = SROW("House mode to set", "Calls house_modes.set_house_mode.", this._text("disarm_mode", "Disarmed"), this._err("disarm_mode"))
      + SROW("Skip if this entity already has that state", "E.g. your house mode selector.", this._combo("disarm_skip_entity", { placeholder: "Pick an entity…" }), this._err("disarm_skip_entity"));
    if (m === "alarm_panel") method = SROW("Alarm panel", "", this._combo("alarm_panel", { domains: ["alarm_control_panel"], placeholder: "Pick an alarm panel…" }), this._err("alarm_panel"))
      + SROW("Code", stored ? "A code is stored. Type a new one to change it." : "Stored in Home Assistant's config entry; never shown again.",
        `<div class="row-btns"><input type="password" data-k="alarm_code" data-type="code" value="${stored ? "" : esc(this._val("alarm_code") || "")}" placeholder="${stored ? "••••" : ""}" autocomplete="new-password">${stored ? `<button class="btn small" data-act="clear-code">Clear</button>` : ""}</div>`, this._err("alarm_code"));
    if (m === "script") method = SROW("Script", "", this._combo("disarm_script", { domains: ["script"], placeholder: "Pick a script…" }), this._err("disarm_script"));
    const opens = (this._val("open_shades") || []).length;
    return this._card("Start checks", "A start from Home Assistant (the fan, the speed, Sleep and Wake, this page) is refused when these say no. A start at the wall with every window closed is stopped by the window stop.",
      SROW("Refuse when every window is closed", "Windows are set on the Actions tab.", this._bool("guard_windows", "Windows check"))
      + SROW("Refuse unless this alarm panel…", "Optional.", this._combo("guard_alarm_entity", { domains: ["alarm_control_panel"], placeholder: "Pick an alarm panel…" }), this._err("guard_alarm_entity"))
      + (guard ? SROW("…is in one of these states", `Now: <b>${esc(this._hass?.states?.[guard]?.state ?? "?")}</b>`,
        `<div class="checks">${ch.alarm_states.map((s) => `<label class="check"><input type="checkbox" data-multi="guard_alarm_states" value="${s}" ${(this._val("guard_alarm_states") || []).includes(s) ? "checked" : ""}> ${esc(LABEL.alarm_states[s])}</label>`).join("")}</div>`, this._err("guard_alarm_states")) : ""),
      `windows ${this._val("guard_windows") ? "on" : "off"}${guard ? " · alarm" : ""}`)
    + this._card("Open shades", "Opened when the run mode is turned on (from Off). <b>Open shades</b> on the Overview opens them any time.",
      SROW("Shades and positions", "100 % = fully open.", this._shadeRows("open_shades", 100), this._err("open_shades"), true)
      + SROW("Open them when the run mode is turned on", "", this._seg("open_when", ch.open_when, LABEL.open_when)),
      `${opens} shade(s) · ${esc(LABEL.open_when[this._val("open_when")] || "")}`)
    + this._card("Disarm", "When the run mode is turned on. Windows have to open, so the alarm has to allow it. Nothing is done unless you choose a way here.",
      SROW("Disarm with", "", this._select("disarm_method", ch.disarm_methods, LABEL.disarm_methods, true)) + method,
      esc(LABEL.disarm_methods[m] || ""))
    + this._card("Bypass switches", "Turned on, and turned back on (with a notification, Notifications tab) if something turns them off. Airscape never turns them off: your own automations do.",
      SROW("Keep on while the run mode isn't Off", "", this._combo("bypass_run_mode", { domains: ["input_boolean", "switch"], multi: true }), this._err("bypass_run_mode"))
      + SROW("Keep on while the run mode isn't Off or the fan runs", "", this._combo("bypass_fan", { domains: ["input_boolean", "switch"], multi: true }), this._err("bypass_fan")),
      `${(this._val("bypass_run_mode") || []).length + (this._val("bypass_fan") || []).length} switch(es)`)
    + this._event("run_mode_on", "After the shades, disarm and bypass steps above.")
    + this._event("fan_started", "Whoever started it: the wall control, Home Assistant, Sleep or Wake.")
    + this._event("start_blocked", "A start check refused a start.");
  }

  // ---- Stopping: what stops the fan, and what happens after
  _renderStopping() {
    const ch = this._state.choices;
    const closes = (this._val("close_shades") || []).length;
    const wins = (this._val("windows_entities") || []).length + (this._val("windows_label") ? 1 : 0);
    const sw = (k) => this._state.engine?.safety?.[k] !== false;
    const onoff = (k) => (sw(k) ? "" : `<b class="warntxt">off</b> · `);
    return this._card("Window stop", "A whole house fan pulls air in through open windows; with every window shut it can pull air down a chimney or a gas appliance's flue. Unavailable sensors are skipped.",
      SROW("On", "Turn it off only while you need to (e.g. testing). Applies at once.", SWITCH(`data-safety="safety_windows"`, sw("safety_windows"), "Window stop"))
      + SROW("Windows (label)", "Every binary sensor and cover with this label.", this._combo("windows_label", { kind: "label", placeholder: "Pick a label…" }), this._err("windows_label"))
      + SROW("Windows (entities)", "And/or these.", this._combo("windows_entities", { domains: ["binary_sensor", "cover"], multi: true }), this._err("windows_entities"))
      + this._watched()
      + SROW("Stop when every window has been closed for", "", this._num("windows_delay", { min: 0, max: 600, unit: "s" }), this._err("windows_delay"))
      + SROW("Also set the run mode to Off right away", "Otherwise it goes Off after the fan-stop delay below.", this._bool("windows_run_mode_off", "Run mode Off")),
      onoff("safety_windows") + (wins ? `${this._val("windows_label") ? `label ${esc(this._name("label", this._val("windows_label")))}` : ""}${this._val("windows_label") && (this._val("windows_entities") || []).length ? " + " : ""}${(this._val("windows_entities") || []).length ? `${(this._val("windows_entities") || []).length} sensor(s)` : ""} · ${esc(this._val("windows_delay") ?? 0)} s` : `<span class="warntxt">no windows set</span>`))
    + this._card("Temperature stop", `Stops the fan when it's warmer outside than inside, so it doesn't pull warm air in. Uses the indoor and outdoor temperatures (Run Mode tab), and acts when it becomes too warm while the fan runs.`,
      SROW("On", "Turn it off only while you need to. Applies at once.", SWITCH(`data-safety="safety_too_warm"`, sw("safety_too_warm"), "Temperature stop"))
      + SROW("Outside warmer than inside by more than", "0: as soon as outside is warmer.", this._num("too_warm_margin", { min: -10, max: 30, step: 0.5, unit: "°" }), this._err("too_warm_margin"))
      + SROW("For", "How long it must stay too warm. 0: at once (one reading).", this._num("too_warm_delay", { min: 0, max: 120, unit: "min" }), this._err("too_warm_delay"))
      + SROW("Also set the run mode to Off", "", this._bool("too_warm_run_mode_off", "Run mode Off")),
      `${onoff("safety_too_warm")}+${esc(this._val("too_warm_margin") ?? 0)}° for ${esc(this._val("too_warm_delay") ?? 0)} min`)
    + this._card("After the fan stops", "Whatever stopped it: the wall control, the timer, the window or temperature stop.",
      SROW("When the fan has been off for", "", this._num("fan_stop_delay", { min: 0, max: 3600, unit: "s" }), this._err("fan_stop_delay"))
      + SROW("…set the run mode to Off", "The close-shades step below runs then too.", this._bool("fan_stop_run_mode_off", "Run mode Off")),
      `${esc(this._val("fan_stop_delay") ?? 0)} s${this._val("fan_stop_run_mode_off") ? " · run mode Off" : ""}`)
    + this._card("Close shades", "After the fan-stop delay. <b>Close shades</b> on the Overview closes them any time.",
      SROW("Shades and positions", "0 % closes the shade; a higher one moves it there.", this._shadeRows("close_shades", 0), this._err("close_shades"), true)
      + SROW("After the fan stops", "Ask first: a notification with a button, to the targets on the Notifications tab.", this._seg("close_when", ch.close_when, LABEL.close_when))
      + (this._val("close_when") === "ask" ? SROW("Wait for an answer for", "", this._num("ask_timeout", { min: 1, max: 120, unit: "min" }), this._err("ask_timeout")) : ""),
      `${closes} shade(s) · ${esc(LABEL.close_when[this._val("close_when")] || "")}`)
    + this._event("safety_stop", "The window stop or the temperature stop turned the fan off.")
    + this._event("fan_stopped", "After the fan-stop delay, whatever stopped it.")
    + this._event("run_mode_off", "The run mode was set to Off: by you, a stop, or the fan-stop delay.");
  }

  /** The windows the stop watches (the label's and the chosen ones), with their states. */
  _watched() {
    const lw = this._state.choices.label_windows || {};
    const label = this._val("windows_label");
    const ids = [...new Set([...(label ? lw[label] || [] : []), ...(this._val("windows_entities") || [])])];
    if (!ids.length) return SROW("Watching", label ? "That label has no binary sensors or covers." : "", `<span class="warntxt">no windows</span>`);
    const OPEN = ["on", "open", "opening"];
    const chips = ids.map((id) => {
      const st = this._hass?.states?.[id];
      const v = st?.state;
      const cls = !st || v === "unavailable" || v === "unknown" ? "unk" : OPEN.includes(v) ? "open" : "closed";
      const word = cls === "unk" ? (v || "missing") : cls === "open" ? "open" : "closed";
      return `<span class="wchip ${cls}" title="${esc(id)}">${esc(st?.attributes?.friendly_name || id)} <b>${esc(word)}</b></span>`;
    }).join("");
    const open = ids.filter((id) => OPEN.includes(this._hass?.states?.[id]?.state)).length;
    return SROW("Watching", `${ids.length} window(s), ${open} open now. Unavailable ones are skipped.`, `<div class="wchips">${chips}</div>`, "", false);
  }

  // ---- Notifications
  _defaultsText() {
    const t = this._val("notify_targets") || [];
    return t.length ? t.join(", ") : "none";
  }
  _defaultStop() { return this._val("notify_default_stop") || "max"; }

  _alertCard(a, intro, ask = false) {
    const al = this._state.choices.alerts[a] || {};
    const key = al.key;
    const mode = key ? this._modeOf(this._val(key)) : "once";
    const tkey = ask ? "notify_ask_targets" : `notify_${a}_targets`;
    const own = (this._val(tkey) || []).length;
    const targets = SROW("Targets", `Empty: the default targets (${esc(this._defaultsText())}).`,
      this._combo(tkey, { kind: "notify", multi: true, placeholder: "Default targets" }), this._err(tkey));
    let rows = key ? SROW("Send", !al.repeat ? "" : "Repeat: again every few minutes, until it no longer applies, it has been sent the most times, or someone taps <b>Acknowledge</b>.",
      this._seg(key, al.repeat ? this._state.choices.notify_modes : ["off", "once"], LABEL.notify_modes), this._err(key)) : "";
    let repeatSum = "";
    if (mode !== "off") rows += targets;
    if (mode === "repeat") {
      const stop = this._val(`notify_${a}_stop`) || "default";
      const resolved = stop === "default" ? this._defaultStop() : stop;
      const stopLabels = { ...LABEL.repeat_stop, default: `Default (${LABEL.repeat_stop[this._defaultStop()].toLowerCase()})` };
      rows += SROW("Every", `Empty: the default (${esc(this._val("notify_default_every") ?? 10)} min).`, this._num(`notify_${a}_every`, { min: 1, max: 1440, unit: "min", placeholder: String(this._val("notify_default_every") ?? 10) }), this._err(`notify_${a}_every`))
        + SROW("Stop repeating", "", this._seg(`notify_${a}_stop`, ["default", ...this._state.choices.repeat_stop], stopLabels), this._err(`notify_${a}_stop`))
        + (resolved === "max" ? SROW("At most", `Times, the first included. Empty: the default (${esc(this._val("notify_default_max") ?? 6)}).`, this._num(`notify_${a}_max`, { min: 1, max: 100, placeholder: String(this._val("notify_default_max") ?? 6) }), this._err(`notify_${a}_max`)) : "")
        + (al.cleared ? SROW("Send a message when it clears", { offline: "When the fan answers again.", safety: "When the fan runs again.", too_warm: "When the fan runs again.", blocked: "When the fan can start (or starts).", cooling: "When it's no longer cooler outside." }[a] || "", this._bool(`notify_${a}_cleared`, "Cleared message")) : "");
      const every = this._val(`notify_${a}_every`) || this._val("notify_default_every") || 10;
      repeatSum = ` · every ${esc(every)} min · ${resolved === "ack" ? "until acknowledged" : `${esc(this._val(`notify_${a}_max`) || this._val("notify_default_max") || 6)} times`}`;
    }
    if (ask) rows = targets;
    const t = { offline: "offline", hibernate_stop: "hibernate_stop", season_hint: "season_hint", idle_hint: "idle_hint", safety: "safety", too_warm: "too_warm", blocked: "blocked", cooling: "cooling", fan_started: "fan_started", fan_stopped: "fan_stopped", run_mode_on: "run_mode_on", run_mode_off: "run_mode_off" }[a];
    let strings = "";
    if (a === "season") strings = SROW("Start: title", "", this._text("text_season_start_title")) + SROW("Start: message", "", this._text("text_season_start"))
      + SROW("End: title", "", this._text("text_season_end_title")) + SROW("End: message", "", this._text("text_season_end"))
      + SROW("Woke up on its own", "With the start title.", this._text("text_season_auto_wake")) + SROW("Hibernating on its own", "With the end title.", this._text("text_season_auto_hibernate"))
      + SROW("Buttons", "", `<div class="pair4">${["text_btn_wake", "text_btn_later", "text_btn_hibernate", "text_btn_not_yet"].map((k) => this._text(k)).join("")}</div>`);
    else if (ask) strings = SROW("Title", "", this._text("text_ask_title")) + SROW("Message", "", this._text("text_ask")) + SROW("Button", "", this._text("text_ask_button"));
    else if (a === "bypass" || a === "bypass_fan") strings = SROW("Turned on: title", "Shared by both bypass lists.", this._text("text_bypass_on_title")) + SROW("Turned on: message", "", this._text("text_bypass_on"))
      + SROW("Restored: title", "", this._text("text_bypass_restored_title")) + SROW("Restored: message", "", this._text("text_bypass_restored"));
    else if (t) {
      strings = SROW("Title", "", this._text(`text_${t}_title`), this._err(`text_${t}_title`)) + SROW("Message", "", this._text(`text_${t}`), this._err(`text_${t}`));
      if (mode === "repeat" && al.cleared && this._val(`notify_${a}_cleared`)) strings += SROW("Cleared message", "", this._text(`text_${t}_cleared`));
    }
    const off = key && mode === "off";
    const sum = ask ? `${esc(LABEL.close_when[this._val("close_when")] || "")}${own ? ` · ${own} own target(s)` : ""}`
      : `<span class="badge ${mode === "off" ? "" : "on"}">${esc(LABEL.notify_modes[mode])}</span>${repeatSum}${own && mode !== "off" ? ` · ${own} own target(s)` : ""}`;
    return this._card(ask ? "Close shades question" : LABEL.alerts[a], intro,
      rows + (off ? "" : this._subh("Notification Strings") + strings), sum);
  }
  _modeOf(v) { return v === true ? "once" : v === false || v == null || v === "" ? "off" : v; }

  _renderNotify() {
    const n = (this._val("notify_targets") || []).length;
    const stop = this._defaultStop();
    const defaults = this._fold("Global Defaults", `<div class="fold-intro">Used by every notification that doesn't set its own. In the strings, <code>{reason}</code>, <code>{run_mode}</code>, <code>{entity}</code>, <code>{speed}</code>, <code>{indoor}</code> and <code>{outdoor}</code> are filled in; an emptied string goes back to its default.</div><div class="rowsbox">`
      + SROW("Default targets", "Notify actions, e.g. notify.parent_phones.", this._combo("notify_targets", { kind: "notify", multi: true, placeholder: "notify.…" }), this._err("notify_targets"))
      + SROW("Repeat every", "", this._num("notify_default_every", { min: 1, max: 1440, unit: "min" }), this._err("notify_default_every"))
      + SROW("Stop repeating", "Until acknowledged: it keeps coming until someone taps Acknowledge, or it no longer applies.", this._seg("notify_default_stop", this._state.choices.repeat_stop, LABEL.repeat_stop))
      + (stop === "max" ? SROW("At most", "Times, the first included.", this._num("notify_default_max", { min: 1, max: 100 }), this._err("notify_default_max")) : "")
      + SROW("Acknowledge button", "On repeating notifications.", this._text("text_ack_button", "Acknowledge"))
      + `</div><div class="fold-intro muted">For richer alerts (camera snapshots, critical alerts, Android channels), make a Smart Repeating Alerts automation with an event trigger on <code>airscape_event</code> and the <code>type</code> you want.</div>`,
      `${n ? `${n} target(s)` : `<span class="warntxt">no targets</span>`} · every ${esc(this._val("notify_default_every") ?? 10)} min · ${stop === "ack" ? "until acknowledged" : `${esc(this._val("notify_default_max") ?? 6)} times`}`, true);
    return defaults + this._panels([
      ["Fan", () => this._alertCard("offline", "The watchdog: the fan hasn't answered for the time on the Settings tab. Clears when it answers again.")
        + this._alertCard("fan_started", "Clears when the fan stops.")
        + this._alertCard("fan_stopped", "After the fan-stop delay. Clears when the fan starts.")
        + this._alertCard("blocked", "A start check (windows, alarm) refused a start. Clears when a start would be allowed.")],
      ["Run Mode", () => this._alertCard("run_mode_on", "Clears when the run mode is turned off.")
        + this._alertCard("run_mode_off", "Clears when the run mode is turned on.")],
      ["Shades", () => this._alertCard("close", "After the fan stops, when Close shades is set to Ask first (Actions tab). It waits for an answer for the time set there.", true)],
      ["Bypass", () => this._alertCard("bypass", "A bypass switch kept on while the run mode isn't Off was turned on, or turned back on. Clears when the run mode is turned off.")
        + this._alertCard("bypass_fan", "A bypass switch kept on while the run mode isn't Off or the fan runs was turned on, or turned back on. Clears when the run mode is turned off.")],
      ["Temperature", () => this._alertCard("too_warm", "The temperature stop turned the fan off. Clears when the fan runs again.")
        + this._alertCard("cooling", "It became cooler outside than inside (Run Mode tab). Clears when it isn't, or the fan or run mode is turned on.")],
      ["Windows", () => this._alertCard("safety", "The window stop turned the fan off. Clears when the fan runs again.")],
    ]) + `<div class="hc note"><ha-icon icon="mdi:sleep"></ha-icon><div class="grow"><b>Hibernate and season notifications</b> (season start and end, the weather hint, not used for a while, the fan started while hibernating) are on the <a href="#" data-act="tab" data-v="season">Seasons</a> tab, with everything else about hibernating.</div><button class="btn" data-act="tab" data-v="season">Go to Seasons</button></div>`;
  }


  _renderSettings() {
    const st = this._state;
    return this._card("Fan", `${esc(st.title)} at <code>${esc(st.host)}</code>, model ${esc(st.fan.model || "?")}, firmware ${esc(st.fan.softver || "?")}. To change its address: Settings → Devices & services → Airscape (Ltek) → the fan's menu (three dots) → Reconfigure.`,
      SROW("Minimum speed", "Used when the fan is turned on without a speed, and the lowest Slow Down goes.", this._num("minimum_speed", { min: 1, max: 10 }), this._err("minimum_speed"))
      + SROW("Poll interval", "How often the fan is read. Use 30 s or more if your fan is slow to answer.", this._num("scan_interval", { min: 5, max: 3600, unit: "s" }), this._err("scan_interval"))
      + SROW("Highest speed", "0: from the fan's model.", this._num("max_speed", { min: 0, max: 10 }), this._err("max_speed"))
      + SROW("Wait for the doors to open for at most", "Starting from off, the fan reports speed 0 until its doors are open.", this._num("door_timeout", { min: 10, max: 600, unit: "s" }), this._err("door_timeout"))
      + SROW("Unavailable after this many failed polls in a row", "Until then the last state is kept.", this._num("failures_before_unavailable", { min: 1, max: 20 }), this._err("failures_before_unavailable"))
      + SROW("Show in the sidebar", "This page is always under the integration's Configure.", this._bool("sidebar", "Sidebar")))
    + this._card("Watchdog", "Alerts when the fan stops answering (Notifications → Fan → Fan offline). On by default; whether it stays on while hibernating is on the Seasons tab.",
      SROW("On", "", this._bool("watchdog", "Watchdog"))
      + (this._val("watchdog") ? SROW("When the fan hasn't answered for", "A missed poll or two don't count (Unavailable after… above).", this._num("watchdog_delay", { min: 1, max: 1440, unit: "min" }), this._err("watchdog_delay")) : ""),
      this._val("watchdog") ? `${esc(this._val("watchdog_delay") ?? 5)} min` : `<span class="warntxt">off</span>`)
    + this._renderPorting();
  }

  _renderPorting() {
    const p = this._port || {};
    const res = p.result;
    let out = "";
    if (res?.error) out = `<div class="errtxt pad0">${esc(res.error)}</div>`;
    else if (res) {
      const errs = Object.entries(res.errors || {});
      out = `<div class="port">
        ${res.applied ? `<div class="okline">Imported ${res.changes.length} change(s).</div>` : ""}
        ${errs.length ? `<div class="errtxt">Can't import: ${errs.length} setting(s) aren't valid. Nothing was changed.</div>
          <div class="list">${errs.map(([k, m]) => `<div class="item"><code>${esc(k)}</code><div class="grow errtxt">${esc(m)}</div></div>`).join("")}</div>` : ""}
        ${!res.applied && res.changes.length ? `<div class="muted">This file changes ${res.changes.length} setting(s); the others stay as they are:</div>
          <div class="list">${res.changes.map((c) => `<div class="item"><code>${esc(c.key)}</code><div class="grow"><span class="was">${esc(c.before || "—")}</span> → <b>${esc(c.after || "—")}</b></div></div>`).join("")}</div>` : ""}
        ${!res.applied && !res.changes.length && !errs.length ? `<div class="muted">The file matches your settings: nothing to change.</div>` : ""}
        ${res.skipped?.length ? `<div class="muted">Skipped (not settings of this version): ${res.skipped.map((k) => `<code>${esc(k)}</code>`).join(" ")}</div>` : ""}
        ${!res.applied && res.changes.length && !errs.length ? `<div class="row-btns"><button class="btn accent" data-act="port-apply">Import ${res.changes.length} change(s)</button><button class="btn" data-act="port-cancel">Cancel</button></div>` : ""}
      </div>`;
    }
    return this._card("Export and import", "Export saves every setting and the speed presets to a file (the alarm code is left out). Import a file to set them here: you see what it changes before anything is saved, and settings not in the file stay as they are.",
      SROW("Export", "", `<button class="btn" data-act="port-export"><ha-icon icon="mdi:download"></ha-icon> Download settings</button>`)
      + SROW("Import", "A file exported here, or written by hand (YAML or JSON).",
        `<div class="row-btns"><label class="btn"><ha-icon icon="mdi:upload"></ha-icon> Choose a file<input type="file" accept=".yaml,.yml,.json,.txt" data-port-file hidden></label>
          <button class="btn" data-act="port-paste">${p.paste ? "Hide" : "Or paste it"}</button></div>
         ${p.paste ? `<textarea rows="10" data-port-text spellcheck="false" placeholder="airscape_settings: 1&#10;options:&#10;  too_warm_delay: 5">${esc(p.text || "")}</textarea>
           <div class="row-btns"><button class="btn" data-act="port-check" ${p.text ? "" : "disabled"}>Check</button></div>` : ""}
         ${p.name ? `<div class="muted">${esc(p.name)}</div>` : ""}${out}`, "", true));
  }

  async _portCheck(apply = false) {
    const p = this._port || {};
    try {
      const res = await this._ws({ type: `${DOMAIN}/admin/import_settings`, entry_id: this._entryId, text: p.text || "", apply });
      this._port = { ...p, result: res };
      if (res.applied) { this._draft = null; this._msg = { text: `Imported ${res.changes.length} change(s).` }; await this._reload(); return; }
    } catch (err) { this._port = { ...p, result: { error: err?.message || String(err) } }; }
    this._render();
  }

  async _portExport() {
    try {
      const res = await this._ws({ type: `${DOMAIN}/admin/export`, entry_id: this._entryId });
      const url = URL.createObjectURL(new Blob([res.text], { type: "text/yaml" }));
      const a = document.createElement("a");
      a.href = url; a.download = res.filename; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (err) { this._msg = { err: true, text: err?.message || String(err) }; this._render(); }
  }

  // ------------------------------------------------------------------ events
  _onClick(e) {
    const opt = e.target.closest(".opt[data-pick]");
    if (opt) {
      const path = opt.dataset.k, v = opt.dataset.pick;
      const d = this._comboDefs?.[path] || {};
      this._q[path] = "";
      if (d.multi) { this._set(path, [...(this._val(path) || []), v], true); this._open = path; setTimeout(() => this._root.querySelector(`[data-q="${CSS.escape(path)}"]`)?.focus(), 0); }
      else { this._open = null; this._set(path, v, true); }
      return;
    }
    const t = e.target.closest("[data-act]");
    if (!t) return;
    const act = t.dataset.act, v = t.dataset.v, k = t.dataset.k;
    if (act === "menu") { this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })); return; }
    if (act === "tab") { e.preventDefault(); this._tab = v; this._open = null; this._render(); if (v === "overview") this._reload(true); return; }
    if (act === "msg-x") { this._msg = null; this._render(); return; }
    if (act === "save") { this._save(); return; }
    if (act === "discard") { this._discard(); return; }
    if (act === "fold") {
      (this._openCards ||= new Set());
      if (this._openCards.has(v)) this._openCards.delete(v); else this._openCards.add(v);
      t.closest(".sfold, .cfold")?.classList.toggle("shut", !this._openCards.has(v));
      return;
    }
    if (act === "fold-all") {
      (this._openCards ||= new Set());
      for (const k of this._foldKeys || []) { if (v === "1") this._openCards.add(k); else this._openCards.delete(k); }
      this._render();
      return;
    }
    if (act === "seg") { this._set(k, v, true); return; }
    if (act === "chip-x") {
      const d = this._comboDefs?.[k] || {};
      if (d.multi) this._set(k, (this._val(k) || []).filter((x) => x !== v), true);
      else this._set(k, null, true);
      return;
    }
    if (act === "row-add") { this._set(k, [...(this._val(k) || []), JSON.parse(v)], true); return; }
    if (act === "row-del") { const rows = [...(this._val(k) || [])]; rows.splice(Number(v), 1); this._set(k, rows, true); return; }
    if (act === "row-up") { const rows = [...(this._val(k) || [])], i = Number(v); [rows[i - 1], rows[i]] = [rows[i], rows[i - 1]]; this._set(k, rows, true); return; }
    if (act === "clear-code") { this._set("alarm_code", "", true); return; }
    if (act === "run-mode") { this._cmd("run_mode", v); return; }
    if (act === "hibernate") { this._cmd("hibernate", v === "1"); return; }
    if (act === "speed") { this._cmd("speed", Number(v)); return; }
    if (act === "cmd") { this._cmd(v); return; }
    if (act === "port-export") { this._portExport(); return; }
    if (act === "port-paste") { this._port = { ...(this._port || {}), paste: !this._port?.paste }; this._render(); return; }
    if (act === "port-check") { this._portCheck(false); return; }
    if (act === "port-apply") { this._portCheck(true); return; }
    if (act === "port-cancel") { this._port = null; this._render(); return; }
  }

  _read(t) {
    const type = t.dataset.type;
    if (type === "bool") return t.checked;
    if (type === "num") return t.value === "" ? null : Number(t.value);
    if (type === "time") return t.value ? `${t.value}:00`.slice(0, 8) : null;
    return t.value;
  }

  _onInput(e) {
    const t = e.target;
    if (t.hasAttribute?.("data-port-text")) {
      this._port = { ...(this._port || {}), text: t.value, name: "", result: null };
      const b = this._root.querySelector('[data-act="port-check"]'); if (b) b.disabled = !t.value;
      return;
    }
    if (t.dataset.q) { this._q[t.dataset.q] = t.value; this._open = t.dataset.q; this._renderCombo(t.dataset.q); return; }
    if (t.dataset.k && ["text", "num", "code"].includes(t.dataset.type)) {
      this._set(t.dataset.k, this._read(t));
      if (t.type === "range") { const pos = t.parentElement?.querySelector(".pos"); if (pos) pos.textContent = `${t.value} %`; }
    }
  }

  _onChange(e) {
    const t = e.target;
    if (t.hasAttribute?.("data-port-file")) {
      const f = t.files?.[0];
      if (!f) return;
      f.text().then((text) => { this._port = { ...(this._port || {}), text, name: f.name, result: null }; this._portCheck(false); });
      return;
    }
    if (t.dataset.actChange === "fan") { this._entryId = t.value; this._draft = null; this._errors = {}; this._reload(); return; }
    if (t.dataset.preset) { if (t.value !== "") this._cmd("preset", Number(t.value), t.dataset.preset); return; }
    if (t.dataset.safety) { this._cmd("safety", t.checked, t.dataset.safety); return; }
    if (t.dataset.hib) { this._cmd("hibernate", t.checked); return; }
    if (t.dataset.sd) {
      const [i, which, part] = t.dataset.sd.split(":");
      const rows = [...(this._val("seasons") || [])];
      const cur = { ...(rows[i] || {}) };
      let [m, d] = String(cur[which] || "01-01").split("-").map(Number);
      if (part === "m") m = Number(t.value); else d = Math.max(1, Math.min(31, Number(t.value) || 1));
      cur[which] = `${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
      rows[i] = cur;
      this._set("seasons", rows);
      return;
    }
    if (t.dataset.multi) {
      const k = t.dataset.multi, cur = new Set(this._val(k) || []);
      if (t.checked) cur.add(t.value); else cur.delete(t.value);
      this._set(k, [...cur]);
      return;
    }
    if (t.dataset.k && ["bool", "select", "time"].includes(t.dataset.type)) this._set(t.dataset.k, this._read(t), !!t.dataset.redraw);
  }
}

const STYLE = `
  :host {
    /* Ltek design tokens (CARD_DESIGN_SYSTEM.md §1), verbatim */
    --ltek-fs-panel-title: 16px; --ltek-fs-header: 15px; --ltek-fs-group: 14px; --ltek-fs-label: 13px;
    --ltek-fs-body: 12px; --ltek-fs-small: 11px; --ltek-fs-tiny: 10px;
    --ltek-fw-normal: 400; --ltek-fw-medium: 500; --ltek-fw-semibold: 600; --ltek-fw-bold: 700;
    --ltek-c-text: var(--primary-text-color, #e1e1e1); --ltek-c-label: #ccc; --ltek-c-muted: #888;
    --ltek-c-accent: var(--primary-color, #2196F3);
    --ltek-c-accent-fade: rgba(var(--rgb-primary-color,33,150,243),0.12);
    --ltek-c-accent-fade-soft: rgba(var(--rgb-primary-color,33,150,243),0.08);
    --ltek-c-error-fade: rgba(244,67,54,0.15);
    --ltek-c-error: var(--error-color, #f44336); --ltek-c-success: var(--success-color, #4caf50);
    --ltek-c-warning: var(--warning-color, #ffb300); --ltek-c-info: var(--info-color, #2196F3);
    --ltek-c-accent-lib: #7fd18a; --ltek-c-on-accent: #fff;
    --ltek-c-icon: #aaa; --ltek-c-icon-hover: #fff;
    --ltek-c-surface: rgba(255,255,255,0.015); --ltek-c-surface-raised: rgba(255,255,255,0.02);
    --ltek-c-panel-border: #3a3a3a; --ltek-c-border: #444; --ltek-c-border-soft: #333;
    --ltek-r-panel: 12px; --ltek-r-card: 10px; --ltek-r-md: 8px; --ltek-r-ctrl: 6px;
    --ltek-sp-1: 4px; --ltek-sp-2: 6px; --ltek-sp-3: 8px; --ltek-sp-4: 10px; --ltek-sp-5: 12px; --ltek-sp-6: 16px;
    --ltek-ctrl-pad: 6px 10px; --ltek-icon-sm: 16px; --ltek-icon-lg: 20px; --ltek-slider-val-w: 44px;
    /* This page's own: the theme accent (§2 "two accents"); lines follow a light theme too */
    --as-c-theme-accent: var(--accent-color, var(--ltek-c-accent));
    --as-c-line: var(--divider-color, var(--ltek-c-border-soft));
  }
  :host { display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color);
    font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); font-size: 14px; }
  .top { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 16px; padding: 0 16px; min-height: 56px;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff);
    position: sticky; top: 0; z-index: 5; box-sizing: border-box; }
  .lead { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .title { font-size: 20px; white-space: nowrap; }
  .fanpick { width: auto; background: transparent; color: inherit; border-color: currentColor; }
  .fanpick option { color: var(--primary-text-color); background: var(--card-background-color); }
  .tabs { display: flex; gap: 4px; justify-self: center; flex-wrap: wrap; }
  .tab { background: none; border: 0; color: inherit; opacity: .75; padding: 8px 12px; font: inherit; font-size: 14px; cursor: pointer;
    border-bottom: 2px solid transparent; }
  .tab.on { opacity: 1; border-bottom-color: currentColor; }
  @media (max-width: 1000px) { .top { grid-template-columns: 1fr; padding: 8px 16px 0; } .tabs { justify-self: start; overflow-x: auto; flex-wrap: nowrap; max-width: 100%; } }
  .icon { background: none; border: 0; color: inherit; cursor: pointer; padding: 4px 8px; }
  .icon svg { display: block; }
  .body { max-width: 1000px; margin: 0 auto; padding: 16px 16px 90px; }
  .muted { color: var(--secondary-text-color); font-size: 13px; }
  .pad { padding: 16px; }
  a { color: var(--primary-color); }
  code { font-family: var(--code-font-family, monospace); font-size: 12px; background: var(--secondary-background-color); border-radius: 4px; padding: 1px 4px; }
  .msg { display: flex; align-items: center; gap: 10px; background: var(--card-background-color); border: 1px solid var(--divider-color);
    border-left: 4px solid var(--success-color, #4caf50); padding: 10px 12px; margin: 12px auto 0; max-width: 968px; border-radius: 6px; }
  .msg.err { border-left-color: var(--error-color, #f44336); }
  .msg .icon { margin-left: auto; }
  .warntxt { color: var(--warning-color, #ff9800); }
  .errtxt { color: var(--error-color, #f44336) !important; font-size: 13px; margin-top: 2px; }
  .hc { background: var(--ha-card-background, var(--card-background-color)); border-radius: var(--ha-card-border-radius, 12px);
    box-shadow: var(--ha-card-box-shadow, none); border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color));
    margin: 0 0 16px; padding: 8px 0 4px; }
  .fold-title { font-size: var(--ha-card-header-font-size, 24px); font-weight: 400; margin: 12px 16px 8px; display: flex; align-items: center; gap: 10px; }
  .fold-intro { font-size: 14px; line-height: 1.5; margin: 0 16px 12px; }
  .srow { display: grid; grid-template-columns: minmax(200px, 36%) minmax(0, 1fr); gap: 6px 24px; align-items: center;
    padding: 14px 16px; min-height: 44px; border-top: 1px solid var(--divider-color); }
  .rowsbox > .srow:first-child { border-top: 0; }
  .srow.wide { grid-template-columns: 1fr; }
  .stitle { font-size: 14px; }
  .sdesc { font-size: 13px; color: var(--secondary-text-color); margin-top: 2px; line-height: 1.35; }
  .sctl { min-width: 0; }
  @media (max-width: 700px) { .srow { grid-template-columns: 1fr; } }
  input, select, textarea { font: inherit; font-size: 14px; color: var(--primary-text-color); background: var(--card-background-color, #fff);
    border: 1px solid var(--divider-color, #ccc); border-radius: 6px; padding: 8px 10px; box-sizing: border-box; width: 100%; }
  input[type=number] { max-width: 110px; }
  input[type=time] { max-width: 140px; }
  input[type=checkbox] { width: auto; }
  textarea { font-family: var(--code-font-family, monospace); font-size: 13px; resize: vertical; }
  input:focus, select:focus, textarea:focus { outline: none; border-color: var(--primary-color); }
  .numwrap { display: inline-flex; align-items: center; gap: 8px; }
  .unit, .n { color: var(--secondary-text-color); font-size: 13px; white-space: nowrap; }
  .n { width: 18px; text-align: right; }
  .btn { background: none; color: var(--primary-text-color); border: 1px solid var(--divider-color); border-radius: 6px; padding: 6px 12px;
    font: inherit; font-size: 14px; cursor: pointer; white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; }
  .btn:hover { border-color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 8%, transparent); }
  .btn.accent { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .btn.small { padding: 4px 10px; font-size: 13px; }
  .btn[disabled] { opacity: .4; cursor: default; }
  .btn ha-icon { --mdc-icon-size: 18px; }
  .ibtn { background: none; border: 0; padding: 4px; line-height: 0; border-radius: 6px; cursor: pointer; color: var(--secondary-text-color); }
  .ibtn ha-icon { --mdc-icon-size: 22px; }
  .ibtn:hover { color: var(--primary-text-color); background: color-mix(in srgb, var(--primary-color) 12%, transparent); }
  .ibtn.del:hover { color: var(--error-color, #f44336); }
  .ibtn[disabled] { opacity: .3; cursor: default; }
  .row-btns { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .seg { display: inline-flex; flex-wrap: wrap; border: 1px solid var(--divider-color); border-radius: 6px; overflow: hidden; }
  .seg button { background: none; border: 0; padding: 7px 12px; font: inherit; font-size: 14px; color: var(--primary-text-color); cursor: pointer; }
  .seg button + button { border-left: 1px solid var(--divider-color); }
  .seg button[disabled], .sp[disabled] { opacity: .35; cursor: default; }
  .seg button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .speed { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
  .sp { min-width: 34px; padding: 6px 8px; border: 1px solid var(--divider-color); border-radius: 6px; background: none; color: var(--primary-text-color); font: inherit; cursor: pointer; }
  .sp.on { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .presets { display: flex; flex-wrap: wrap; gap: 12px; }
  .presets label { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--secondary-text-color); }
  .presets input { width: 90px; }
  .sw-list { display: flex; flex-direction: column; gap: 10px; }
  .swl { display: flex; align-items: center; gap: 10px; cursor: pointer; }
  .checks { display: flex; flex-wrap: wrap; gap: 6px 16px; }
  .check { display: flex; align-items: center; gap: 6px; cursor: pointer; }
  .pair { display: grid; grid-template-columns: 1fr 2fr; gap: 8px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin: 0 16px 12px; }
  .tile { display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid var(--divider-color); border-radius: 10px; }
  .tile ha-icon { --mdc-icon-size: 26px; color: var(--primary-color); }
  .tl { font-size: 12px; color: var(--secondary-text-color); }
  .tv { font-size: 18px; }
  .badge { font-size: 12px; padding: 2px 10px; border-radius: 10px; background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .badge.on { background: var(--success-color, #4caf50); color: #fff; }
  .badge.off { background: var(--error-color, #f44336); color: #fff; }
  .list { margin: 0 16px 12px; border: 1px solid var(--divider-color); border-radius: 10px; overflow: hidden; }
  .item { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-top: 1px solid var(--divider-color); }
  .item:first-child { border-top: 0; }
  .kind { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--primary-color); width: 70px; flex: none; }
  .grow { flex: 1; min-width: 0; }
  .nowrap { white-space: nowrap; }
  .empty { text-align: center; padding: 24px; color: var(--secondary-text-color); }
  .rows { display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
  .lrow { display: flex; align-items: center; gap: 10px; width: 100%; flex-wrap: wrap; }
  .lrow select { width: auto; min-width: 160px; }
  .rng { width: 160px; padding: 0; accent-color: var(--primary-color); }
  .pos { width: 48px; font-size: 13px; color: var(--secondary-text-color); }
  .tgl { position: relative; display: inline-block; width: 36px; height: 20px; flex: none; cursor: pointer; }
  .tgl input { position: absolute; opacity: 0; width: 100%; height: 100%; margin: 0; cursor: pointer; }
  .tgl span { position: absolute; inset: 3px 0; border-radius: 7px; background: color-mix(in srgb, var(--switch-unchecked-track-color, var(--disabled-color, #9e9e9e)) 50%, transparent); transition: background .15s; }
  .tgl span::after { content: ""; position: absolute; top: -3px; left: 0; width: 20px; height: 20px; border-radius: 50%;
    background: var(--switch-unchecked-button-color, #fafafa); box-shadow: 0 1px 3px rgba(0,0,0,.4); transition: transform .15s, background .15s; }
  .tgl input:checked + span { background: color-mix(in srgb, var(--switch-checked-track-color, var(--primary-color)) 55%, transparent); }
  .tgl input:checked + span::after { transform: translateX(16px); background: var(--switch-checked-button-color, var(--primary-color)); }
  .combo { position: relative; width: 100%; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
  .chip { display: inline-flex; align-items: center; gap: 4px; background: color-mix(in srgb, var(--primary-color) 14%, transparent); border-radius: 14px; padding: 3px 4px 3px 10px; font-size: 13px; }
  .chip button { background: none; border: 0; cursor: pointer; color: var(--secondary-text-color); font-size: 12px; }
  .combo-list { display: none; position: absolute; left: 0; right: 0; top: calc(100% + 2px); z-index: 10; max-height: 280px; overflow: auto;
    background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 6px; box-shadow: 0 4px 12px rgba(0,0,0,.25); }
  .combo-list.open { display: block; }
  .opt { padding: 7px 10px; cursor: pointer; display: flex; flex-direction: column; }
  .opt:hover { background: color-mix(in srgb, var(--primary-color) 10%, transparent); }
  .opt small { color: var(--secondary-text-color); font-size: 12px; }
  .opt.none { color: var(--secondary-text-color); cursor: default; }
  .savebar { display: none; }
  .savebar.on { display: flex; align-items: center; gap: 8px; position: fixed; bottom: 16px; left: 50%; transform: translateX(-50%);
    width: min(940px, calc(100% - 32px)); box-sizing: border-box; padding: 10px 14px; border-radius: 10px; z-index: 6;
    background: var(--card-background-color); border: 1px solid var(--primary-color); box-shadow: 0 6px 20px rgba(0,0,0,.3); }
  .port { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
  .port .list { margin: 0; }
  .port code { flex: none; }
  .was { color: var(--secondary-text-color); text-decoration: line-through; }
  .okline { color: var(--success-color, #4caf50); }
  label.btn input[type=file] { display: none; }
  .cfold > .fold-title { cursor: pointer; user-select: none; margin: 4px 16px; padding: 8px 0; flex-wrap: wrap; }
  .cfold > .fold-title .ft { flex: none; }
  .cfold > .fold-title .fsum { font-size: 13px; color: var(--secondary-text-color); display: inline-flex; gap: 6px; align-items: center; min-width: 0; }
  .cfold > .fold-title .chev { margin-left: auto; width: 10px; height: 10px; flex: none; margin-right: 6px; border-right: 2px solid var(--secondary-text-color);
    border-bottom: 2px solid var(--secondary-text-color); transform: rotate(45deg); transition: transform .2s; }
  .cfold.shut > .fold-title .chev { transform: rotate(-45deg); }
  .cfold.shut > .fbody { display: none; }
  .cfold.shut { padding-bottom: 4px; }
  .hc > .fold-title .fsum { font-size: 13px; color: var(--secondary-text-color); display: inline-flex; gap: 6px; align-items: center; }
  .foldbar { text-align: right; margin: 0 4px 8px; font-size: 13px; color: var(--secondary-text-color); }
  .linkbtn { background: none; border: 0; padding: 0; font: inherit; color: var(--primary-color); cursor: pointer; }
  /* Flat sub-panels (§2): borderless when closed with a thin top divider; open = a 1px theme-accent border
     (--ltek-r-ctrl), no fill, content inset --ltek-sp-4. Their headings: --ltek-c-accent, UPPERCASE, 0.04em. */
  .parts { padding: 0 var(--ltek-sp-4) var(--ltek-sp-4); }
  .sfold { border-top: 1px solid var(--as-c-line); border-radius: 0; }
  .parts > .sfold:first-child { border-top-color: transparent; }
  .sfold:not(.shut) { border: 1px solid var(--as-c-theme-accent); border-radius: var(--ltek-r-ctrl); margin: var(--ltek-sp-2) 0; }
  .sfold:not(.shut) + .sfold { border-top-color: transparent; }
  .sfold-h { display: flex; align-items: center; gap: var(--ltek-sp-3); padding: var(--ltek-sp-5) var(--ltek-sp-2); cursor: pointer;
    user-select: none; flex-wrap: wrap; }
  .sfold:not(.shut) > .sfold-h { padding-left: var(--ltek-sp-4); padding-right: var(--ltek-sp-4); }
  .sft { font-size: var(--ltek-fs-label); font-weight: var(--ltek-fw-semibold); text-transform: uppercase; letter-spacing: .04em;
    color: var(--ltek-c-accent); }
  .sfold-h:hover .sft { color: var(--ltek-c-text); }
  .sfold-h .fsum { font-size: var(--ltek-fs-small); color: var(--secondary-text-color, var(--ltek-c-muted)); text-transform: none;
    letter-spacing: 0; display: inline-flex; gap: var(--ltek-sp-2); align-items: center; min-width: 0; }
  .sfold-h .fsum .badge { font-size: var(--ltek-fs-tiny); }
  .sfold-h .chev { margin-left: auto; width: 8px; height: 8px; flex: none; margin-right: var(--ltek-sp-1);
    border-right: 2px solid var(--ltek-c-accent); border-bottom: 2px solid var(--ltek-c-accent); transform: rotate(45deg); transition: transform .2s; }
  .sfold.shut > .sfold-h .chev { transform: rotate(-45deg); }
  .sfold.shut > .sfold-b { display: none; }
  .sfold-b { padding: 0 var(--ltek-sp-4) var(--ltek-sp-4); }
  .sfold-b > .fold-intro { margin: 0 0 var(--ltek-sp-3); font-size: var(--ltek-fs-label); }
  .sfold-b .srow { padding: var(--ltek-sp-4) 0; border-top-color: var(--as-c-line); }
  .sfold-b > .srow:first-child, .sfold-b > .fold-intro + .srow { border-top: 0; }
  /* Group subtitles inside an open part (§2): theme accent, mixed case, --ltek-fs-group, semibold, thin top divider;
     none on the first one */
  .subh { margin: var(--ltek-sp-5) 16px var(--ltek-sp-1); padding-top: var(--ltek-sp-4); border-top: 1px solid var(--ltek-c-border-soft);
    font-size: var(--ltek-fs-group); font-weight: var(--ltek-fw-semibold); text-transform: none; letter-spacing: 0; color: var(--as-c-theme-accent); }
  .sfold-b > .subh { margin-left: 0; margin-right: 0; }
  .sfold-b > .subh:first-child, .rowsbox > .subh:first-child { border-top: 0; padding-top: 0; margin-top: var(--ltek-sp-1); }
  .subh + .srow, .subh + .fold-intro + .srow { border-top: 0 !important; }
  .hc.note { display: flex; align-items: center; gap: 12px; padding: 12px 16px; }
  .hc.note ha-icon { --mdc-icon-size: 24px; color: var(--as-c-theme-accent); }
  .banner { display: flex; align-items: center; gap: 12px; padding: 12px 16px; margin: 0 0 16px; border-radius: var(--ltek-r-panel);
    border: 1px solid var(--divider-color); background: var(--card-background-color); }
  .banner ha-icon { --mdc-icon-size: 26px; }
  .banner.sleep { border-color: var(--as-c-theme-accent); }
  .banner.sleep ha-icon { color: var(--as-c-theme-accent); }
  .banner.off { border-color: var(--ltek-c-error); }
  .banner.off ha-icon { color: var(--ltek-c-error); }
  select.mon { width: auto; min-width: 74px; }
  input.day { width: 64px; }
  .pair4 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .wchips { display: flex; flex-wrap: wrap; gap: 6px; }
  .wchip { font-size: 13px; padding: 3px 10px; border-radius: 12px; background: var(--secondary-background-color); }
  .wchip b { font-weight: 500; margin-left: 4px; }
  .wchip.open b { color: var(--success-color, #4caf50); }
  .wchip.closed b { color: var(--secondary-text-color); }
  .wchip.unk { opacity: .6; }
  .foot { display: flex; gap: 16px; align-items: center; justify-content: center; margin: 24px 0 8px; font-size: 13px; }
  .foot a { text-decoration: none; }
  .ver { color: var(--secondary-text-color); }
`;

if (!customElements.get("airscape-panel")) customElements.define("airscape-panel", AirscapePanel);
