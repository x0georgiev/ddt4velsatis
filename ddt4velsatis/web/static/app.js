"use strict";

const $ = (id) => document.getElementById(id);
const CHARTS = [
  { key: "boost", target: "boost_target", min: 0.8, max: 2.4 },
  { key: "rail", target: "rail_target", min: 0, max: 1400 },
  { key: "rpm", min: 0, max: 4000 },
  { key: "speed", min: 0, max: 140 },
  { key: "coolant", min: 0, max: 120 },
  { key: "battery", min: 10, max: 16 },
];
const CYLINDERS = ["cyl1", "cyl2", "cyl3", "cyl4"];
const LIVE = {
  monitor: { url: "/api/live", charts: CHARTS, cells: { readings: ["airflow", "injected", "air_temp", "fuel_temp"], cylinders: CYLINDERS } },
  egr: { url: "/api/egr", charts: [
    { key: "egr_position", target: "egr_position_target", min: 0, max: 5 },
    { key: "air_mass", target: "air_mass_target", min: 0, max: 1200 },
    { key: "egr_duty", min: 0, max: 100 },
    { key: "pedal", min: 0, max: 100 },
    { key: "atmospheric", min: 900, max: 1050 },
  ], cells: { "egr-cells": ["pedal_1", "pedal_2", "egr_zero", "egr_circuit"] } },
  wheels: { url: "/api/wheels", charts: [
    ...["wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"].map((key) => ({ key, min: 0, max: 140 })),
    { key: "wheel_spread", min: 0, max: 20 },
  ] },
};
const RESULTS = { ok: "В норма", attention: "За проверка", unknown: "Без оценка" };
const REASONS = { finished: "Завършен", stopped: "Спрян ръчно", interrupted: "Прекъснат", lost: "Прекъсната връзка" };
const STEP = { waiting: "–", running: "Проверява се…", ok: "Готово", failed: "Неуспешно" };
const LIGHTS = { waiting: "", running: "off busy", ok: "on", failed: "off" };
const LIVE_SECONDS = 300, GAP = 3.5;

let info, signals, entered = false, step = 1, page = "", live = {}, generation = 0, faults = null, units = {};
let status = { recording: null, last: null, connection: { state: "none", mode: "car", steps: [] } }, shown = "", logCharts = null;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

function svg(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, body) {
  const options = body === undefined ? {} :
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Програмата не отговаря. Проверете дали още работи.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Заявката е неуспешна");
  return data;
}

function problem(error) {
  for (const id of ["problem", "full-problem"]) {
    $(id).hidden = !error;
    $(id).textContent = error ? error.message : "";
  }
}

const format = (key, value) => typeof value === "string" ? value : Number.isFinite(value) ? value.toFixed(signals[key].digits) : "–";
const signed = (key, value) => (value > 0 ? "+" : "") + format(key, value);
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const when = (iso) => new Date(iso).toLocaleString("bg-BG", { dateStyle: "medium", timeStyle: "short" });
const source = (log) => log.mode === "demo" ? `Демо: ${info.scenarios[log.scenario] || log.scenario}` : "Автомобил";

function table(headings, rows, numeric = []) {
  const cell = (tag, content, i) => {
    const node = content instanceof HTMLTableCellElement ? content : el(tag, {}, content);
    if (numeric.includes(i)) node.classList.add("number");
    return node;
  };
  return el("div", { className: "scroll" }, el("table", {},
    el("thead", {}, el("tr", {}, ...headings.map((h, i) => { const n = cell("th", h, i); n.scope = "col"; return n; }))),
    el("tbody", {}, ...rows.map((r) => el("tr", {}, ...r.map((c, i) => cell("td", c, i)))))));
}

function download(name, rows) {
  const quote = (v) => /[",\n]/.test(v) ? `"${String(v).replaceAll('"', '""')}"` : v;
  const text = "\ufeff" + rows.map((r) => r.map((v) => quote(t(v ?? ""))).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  el("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* Charts: one row per signal, one shared time axis and one shared cursor */

class ChartStack {
  constructor(range, charts) {
    this.range = range; // logs show their range until the pointer picks a moment
    this.data = []; this.flags = {}; this.alerts = {}; this.pointer = null; this.full = null;
    this.rows = charts.map((spec, index) => {
      const { label, unit } = signals[spec.key];
      const value = el("span", {}, "–"), target = el("span", { className: "goal" });
      const badge = el("div", { className: "badge", hidden: true });
      const size = el("button", { className: "size", title: "На цял екран", ariaLabel: `${label} на цял екран` });
      size.append(svg("svg", { viewBox: "0 0 12 12", "aria-hidden": "true" }));
      size.firstChild.append(svg("path", { d: "M7.5 .5h4v4M4.5 11.5h-4v-4M11.5 .5l-4.5 4.5M.5 11.5l4.5-4.5" }));
      size.append(el("span", {}, "Намали"));
      const plot = svg("svg", { role: "img", "aria-label": `${label} във времето` });
      const last = index === charts.length - 1;
      const node = el("div", { className: `row${last ? " last" : ""}${spec.target ? " paired" : ""}` },
        el("div", {}, el("div", { className: "label" }, label),
          el("div", { className: "value" }, value, target, " ", el("small", {}, unit)), badge, size), plot);
      plot.addEventListener("pointermove", (e) => { this.pointer = e.clientX - plot.getBoundingClientRect().left; this.draw(); });
      for (const type of ["pointerleave", "pointercancel"]) plot.addEventListener(type, () => { this.pointer = null; this.draw(); });
      const row = { spec, value, target, badge, plot, node, last };
      size.addEventListener("click", () => this.full ? $("full").close() : this.expand(row));
      plot.addEventListener("click", () => { if (!this.full) this.expand(row); });
      return row;
    });
    this.node = el("div", { className: "stack" }, ...this.rows.map((r) => r.node));
  }

  show(data) { this.data = data; this.draw(); }

  expand(row) {
    const dialog = $("full"), button = row.node.querySelector(".size");
    const place = el("div", { className: row.node.className }); // keeps the page from moving underneath
    place.append(row.plot.cloneNode());
    row.node.replaceWith(place);
    dialog.append(row.node);
    this.full = row; this.pointer = null;
    button.title = ""; button.ariaLabel = null;
    dialog.addEventListener("close", () => {
      place.replaceWith(row.node);
      this.full = null; this.pointer = null;
      button.title = "На цял екран"; button.ariaLabel = `${signals[row.spec.key].label} на цял екран`;
      this.draw();
      button.focus({ preventScroll: true });
    }, { once: true });
    dialog.showModal();
    this.draw();
  }

  draw() {
    for (const row of this.full ? [this.full] : this.rows) this.drawRow(row);
  }

  drawRow({ spec, value, target, badge, plot, last }) {
    const { data, full } = this, width = plot.clientWidth, height = plot.clientHeight;
    if (!width) return;
    last = last || Boolean(full); // a full screen chart has its own time axis
    const left = 48, right = 14, first = data.length ? data[0].t : 0;
    const span = Math.max(60, data.length ? data[data.length - 1].t - first : 0);
    const x = (t) => left + (t - first) / span * (width - left - right);
    let near = null;
    if (this.pointer !== null && data.length) {
      const t = first + (this.pointer - left) / (width - left - right) * span;
      near = data.reduce((a, b) => Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a);
    }
    const top = 14, bottom = height - (last ? 32 : 14);
    const keys = spec.target ? [spec.target, spec.key] : [spec.key];
    let low = spec.min, high = spec.max;
    for (const s of data) for (const k of keys) {
      const v = s.values[k];
      if (Number.isFinite(v)) { low = Math.min(low, v); high = Math.max(high, v); }
    }
    const y = (v) => bottom - (v - low) / (high - low) * (bottom - top);
    const nodes = [];
    for (const [a, b] of this.flags[spec.key] || [])
      nodes.push(svg("rect", { class: "flag", x: x(a) - 2, width: x(b) - x(a) + 4, y: 0, height: last ? bottom + 8 : height }));
    const parts = full ? 4 : 1, digits = high < 10 || (high - low) / parts % 1 ? 1 : 0;
    for (let i = 0; i <= parts; i++) {
      const v = low + (high - low) * i / parts;
      nodes.push(svg("line", { class: "base", x1: left, x2: width - right, y1: y(v), y2: y(v) }));
      nodes.push(svg("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v.toFixed(full ? digits : high < 10 ? 1 : 0)));
    }
    for (const key of keys) {
      let path = "", previous = null;
      for (const s of data) {
        const v = s.values[key];
        if (!Number.isFinite(v)) { previous = null; continue; }
        path += `${previous !== null && s.t - previous <= GAP ? "L" : "M"}${x(s.t).toFixed(1)},${y(v).toFixed(1)}`;
        previous = s.t;
      }
      nodes.push(svg("path", { class: key === spec.key ? "actual" : "target", d: path }));
    }
    const current = near || (this.range ? null : data[data.length - 1]);
    if (near) nodes.push(svg("line", { class: "hair", x1: x(near.t), x2: x(near.t), y1: 0, y2: last ? bottom + 8 : height }));
    if (current && Number.isFinite(current.values[spec.key]))
      nodes.push(svg("circle", { class: "dot", cx: x(current.t), cy: y(current.values[spec.key]), r: 4 }));
    if (last) for (let i = 0; i <= 4; i++) {
      const at = first + span * i / 4;
      if (near && Math.abs(x(at) - x(near.t)) < 44) continue; // room for the time at the cursor
      nodes.push(svg("text", { x: x(at), y: height - 7, "text-anchor": i === 0 ? "start" : i === 4 ? "end" : "middle" }, clock(at)));
    }
    if (last && near) nodes.push(svg("text", { x: Math.min(Math.max(x(near.t), left + 14), width - right - 14), y: height - 7,
      "text-anchor": "middle", class: "now" }, clock(near.t)));
    plot.replaceChildren(...nodes);

    if (current) {
      value.textContent = format(spec.key, current.values[spec.key]);
      target.textContent = spec.target ? `/${format(spec.target, current.values[spec.target])}` : "";
    } else {
      const all = data.map((s) => s.values[spec.key]).filter(Number.isFinite);
      const lowest = all.reduce((a, b) => Math.min(a, b), Infinity), highest = all.reduce((a, b) => Math.max(a, b), -Infinity);
      value.textContent = all.length ? `${format(spec.key, lowest)}–${format(spec.key, highest)}` : "–";
      target.textContent = "";
    }
    const alert = this.alerts[spec.key] || "";
    value.className = alert && !near ? "red" : "";
    badge.textContent = alert;
    badge.hidden = !alert;
  }
}

/* Live pages: each reads the car only while it is open */

class LivePage {
  constructor(name, { url, charts, cells = {} }) {
    this.name = name; this.url = url; this.samples = []; this.reading = false; this.cells = Object.values(cells).flat();
    this.stack = new ChartStack(false, charts);
    $(`${name}-charts`).replaceChildren(this.stack.node);
    for (const [id, keys] of Object.entries(cells))
      $(id).replaceChildren(...keys.map((key) => el("div", {}, el("div", { className: "label" }, signals[key].label),
        el("div", { className: signals[key].unit ? "value" : "value words" }, el("span", { id: `v-${key}` }, "–"), " ", el("small", {}, signals[key].unit)))));
  }

  draw(warnings = []) {
    const { samples, stack } = this;
    stack.alerts = Object.fromEntries(warnings.map((w) => [w.signal, w.text]));
    const start = samples.length ? samples[0].t : 0; // the axis starts at 0:00
    stack.show(samples.map((s) => ({ t: s.t - start, values: s.values })));
    const values = samples.length ? samples[samples.length - 1].values : {};
    for (const key of this.cells) {
      $(`v-${key}`).textContent = CYLINDERS.includes(key) ? signed(key, values[key]) : format(key, values[key]);
      $(`v-${key}`).className = stack.alerts[key] ? "red" : "";
    }
    const text = warnings.map((w) => `${signals[w.signal].label}: ${w.text}`).join(". ");
    if ($("warnings").dataset.text !== text) $("warnings").textContent = $("warnings").dataset.text = text; // read aloud by screen readers, only on changes
  }

  async read() {
    if (page !== this.name || this.reading) return;
    this.reading = true;
    const mine = generation;
    try {
      const live = await api(this.url);
      if (mine !== generation || page !== this.name || !live) return;
      const t = performance.now() / 1000;
      this.samples.push({ t, values: live.values });
      this.samples = this.samples.filter((s) => t - s.t <= LIVE_SECONDS);
      problem(live.errors.length ? new Error(`Част от данните не са прочетени: ${live.errors.join(", ")}`) : null);
      this.draw(live.warnings);
    } catch (error) {
      if (page !== this.name || mine !== generation) return;
      problem(status.connection.state === "lost" ? null : error); // the line at the top already says it
      // Never leave an old value looking as if it were live
      if (this.samples.length && !this.samples[this.samples.length - 1].gap) {
        this.samples.push({ t: performance.now() / 1000, values: {}, gap: true });
        this.draw();
      }
    } finally {
      this.reading = false;
    }
  }
}

/* Connection: until there is a car, or the demo, only the wizard is shown */

const NOTES = {
  "faults-status": "Чете грешките, записани в управляващите блокове. Нищо не се изтрива и не се променя.",
  "units-status": "Пита всеки блок дали отговаря, коя версия е и има ли запаметени грешки. Нищо не се изтрива и не се променя.",
  "history-status": "Чете паметта на блока на двигателя. Нищо не се изтрива и не се променя.",
};

function clearData(note) {
  generation++; faults = null; units = {};
  for (const item of Object.values(live)) { item.samples = []; item.draw(); }
  $("history-result").replaceChildren();
  $("faults-csv").disabled = true;
  for (const [id, text] of Object.entries(NOTES)) $(id).textContent = note || text;
  drawFaults(); drawUnits();
  if (page === "units") route();
}

function enter() {
  entered = true;
  clearData();
  if (location.hash === "#home") route(); else location.hash = "#home";
}

function leave() {
  entered = false; step = 1;
  $("full").close();
  clearData();
  route();
}

function goTo(number) {
  step = number;
  problem(null);
  if (step === 2) readPorts();
  drawSetup();
  $("setup").querySelector("h1").focus();
}

function drawSetup() {
  const { state, error, steps } = status.connection;
  [...$("progress").children].forEach((item, i) => {
    item.className = i + 1 < step || state === "connected" ? "done" : "";
    i + 1 === step ? item.setAttribute("aria-current", "step") : item.removeAttribute("aria-current");
    $(`setup-${i + 1}`).hidden = i + 1 !== step;
  });
  $("steps").replaceChildren(...steps.map((s) => el("li", {}, el("span", { className: `light ${LIGHTS[s.state]}` }),
    el("b", {}, s.name), el("span", {}, STEP[s.state]), el("span", { className: "detail" }, s.detail))));
  $("connection-error").textContent = error || "";
  $("connection-error").hidden = !error;
  $("cancel").hidden = state !== "connecting";
  $("back").hidden = $("retry").hidden = state !== "none";
  $("enter").hidden = state !== "connected";
}

function drawConnection() {
  const { state, mode, address, adapter } = status.connection;
  $("disconnect").disabled = $("leave-demo").disabled = Boolean(status.recording);
  const now = JSON.stringify(status.connection);
  if (now === shown) return;
  const first = !shown, before = first ? mode : JSON.parse(shown).mode, usable = ["demo", "connected", "lost"].includes(state);
  shown = now;
  $("source").textContent = { demo: "Демо, няма свързан автомобил", connecting: "Свързване с автомобила…",
    connected: `Свързан: ${adapter} (${address})`, lost: "Връзката прекъсна. Опит за ново свързване…",
    none: "Няма връзка с автомобила" }[state];
  $("light").className = `light ${{ connected: "on", connecting: "off busy", lost: "off busy" }[state] || "off"}`;
  $("situation").hidden = state !== "demo";
  $("disconnect").hidden = !["connected", "lost"].includes(state);
  if (first) {
    entered = usable;
    if (state === "connecting" || status.connection.error) step = 3;
  } else if (entered && (!usable || before !== mode)) leave();
  else if (!entered && state === "demo") enter();
  drawSetup();
}

function chosenPort() {
  const chosen = $("ports").querySelector("input:checked");
  return chosen ? chosen.value : "wifi";
}

async function readPorts() {
  try {
    const { ports, last } = await api("/api/ports"), wifi = (last || "").includes(":");
    const known = $("ports").children.length ? chosenPort() : last;
    const chosen = ports.some((p) => p.address === known) ? known : ports.length && !wifi ? ports[0].address : "wifi";
    $("ports").replaceChildren(...[...ports, { address: "wifi", name: "WiFi адаптер" }].map((p) =>
      el("label", { className: "card" }, el("input", { type: "radio", name: "port", value: p.address, checked: p.address === chosen }), el("span", {}, p.name))));
    if (!$("wifi").value) $("wifi").value = wifi ? last : "192.168.0.10:35000";
    $("wifi-row").hidden = chosen !== "wifi";
    $("no-ports").hidden = ports.length > 0;
  } catch (error) { problem(error); }
}

async function changeConnection(path, body = {}) {
  try {
    status = await api(path, body);
    problem(null);
    drawRecording();
    return true;
  } catch (error) { problem(error); return false; }
}

async function connect() {
  if (await changeConnection("/api/connect", { address: chosenPort() === "wifi" ? $("wifi").value.trim() : chosenPort() })) goTo(3);
}

/* Recording */

function drawRecording() {
  const { recording } = status, bar = $("recording"), readable = ["demo", "connected"].includes(status.connection.state);
  drawConnection();
  $("record").querySelector("button").disabled = Boolean(recording) || !readable;
  $("seconds").disabled = $("scenario").disabled = Boolean(recording);
  const state = recording ? `${recording.phase}` : "";
  if (bar.dataset.state !== state) {
    bar.dataset.state = state;
    bar.hidden = !state;
    bar.classList.toggle("active", Boolean(recording));
    if (recording) {
      const stop = el("button", {}, "Спри и запази");
      stop.disabled = recording.phase === "finishing";
      stop.addEventListener("click", async () => {
        stop.disabled = true;
        try { await api("/api/stop", {}); } catch (error) { problem(error); }
      });
      bar.replaceChildren(el("p", {}, el("b", {}, "Тече запис "), el("span", { ariaLive: "off" })), stop);
    }
  }
  if (recording) bar.querySelector("span").textContent =
    recording.phase === "starting" ? "– първо се четат грешките" : recording.phase === "finishing" ? "– четене на грешките и запазване" :
      `${clock(recording.elapsed)} от ${clock(recording.planned)}`;
  else announceEnd();
}

const ENDS = {
  finished: ["Записът завърши", "Избраното време изтече. Записът е запазен."],
  stopped: ["Записът е спрян", "Записът е спрян ръчно. Записаното дотук е запазено."],
  lost: ["Записът спря: връзката прекъсна"],
  error: ["Записът спря заради грешка"],
};

/* Once for each recording, also when the page was closed at the time it ended */
function announceEnd() {
  const { last } = status, dialog = $("ended");
  if (!last || [localStorage.getItem("seen-recording"), dialog.dataset.ended].includes(String(last.ended))) return;
  const [title, text] = ENDS[last.reason];
  dialog.dataset.ended = last.ended;
  $("ended-title").textContent = title;
  $("ended-text").textContent = last.error || text;
  $("ended-length").textContent = `Времетраене: ${clock(last.elapsed)} от ${clock(last.planned)}`;
  $("ended-length").hidden = $("ended-open").hidden = !last.id;
  $("ended-open").href = `#logs/${last.id}`;
  if (!dialog.open) dialog.showModal();
}

async function readStatus() {
  try {
    const before = status.recording;
    status = await api("/api/status");
    drawRecording();
    if (before && !status.recording && page === "logs") route();
  } catch (error) {
    problem(error);
  }
}

/* Fault codes */

function faultTable(result) {
  const rows = result.systems.flatMap((system) => {
    if (system.error) return [[system.name, "", `Не може да се прочете: ${system.error}`, "Неизвестно"]];
    if (!system.faults.length) return [[system.name, "", "Няма грешки", ""]];
    return system.faults.map((f) => [system.name, f.code || "",
      el("td", {}, f.name, f.name !== f.original ? el("small", { lang: "fr" }, f.original) : null),
      el("td", { className: f.present ? "nowrap red" : "nowrap" }, f.present ? "Активна" : "Запаметена")]);
  });
  return table(["Система", "Код", "Грешка", "Състояние"], rows);
}

function drawFaults() {
  if (!faults) return $("faults-result").replaceChildren();
  const input = el("input", { maxLength: 17, value: localStorage.getItem("vin") || "", autocomplete: "off", spellcheck: false });
  const verdict = el("p", { className: "note" });
  const compare = () => {
    const mine = input.value.trim().toUpperCase();
    localStorage.setItem("vin", mine);
    verdict.textContent = !faults.vin ? faults.vin_error :
      status.connection.mode === "demo" ? "Демо автомобилът е с измислен VIN и няма да съвпадне с вашия." :
      mine.length !== 17 ? "Въведете всички 17 знака за сравнение. Вашият VIN остава само в този браузър." :
      mine === faults.vin ? "VIN в блока на двигателя съвпада." :
      "VIN не съвпада. Блокът на двигателя може да е от друг автомобил.";
  };
  input.addEventListener("input", compare);
  compare();
  $("faults-result").replaceChildren(faultTable(faults),
    el("p", { className: "note" }, "Блоковете, които зависят от оборудването, например автоматична скоростна кутия или ксенонови фарове, са в страницата ", el("a", { href: "#units" }, "Блокове"), "."),
    el("h2", {}, "VIN в управляващия блок на двигателя"),
    el("div", { className: "vin" }, el("span", {}, faults.vin || "Няма данни"), el("label", {}, "Вашият VIN", input)), verdict);
}

async function readFaults() {
  const mine = generation;
  $("read-faults").disabled = true;
  $("faults-status").textContent = "Четене…";
  try {
    const result = await api("/api/faults");
    if (mine !== generation) return;
    faults = result;
    problem(null);
    drawFaults();
    $("faults-status").textContent = `Прочетени в ${new Date().toLocaleTimeString("bg-BG")}`;
    $("faults-csv").disabled = false;
  } catch (error) {
    problem(error);
    $("faults-status").textContent = "Грешките не могат да бъдат прочетени.";
  } finally {
    $("read-faults").disabled = false;
  }
}

function exportFaults() {
  download(language === "en" ? "fault-codes.csv" : "kodove-greshki.csv", [["Система", "Код", "Грешка", "Френско име", "Състояние"], ...faults.systems.flatMap((s) =>
    s.error ? [[s.name, "", `Не може да се прочете: ${s.error}`, "", "Неизвестно"]] :
      s.faults.map((f) => [s.name, f.code, f.name, f.original, f.present ? "Активна" : "Запаметена"]))]);
}

/* Control units */

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function unitFaults(unit) {
  if (unit.error) return `Не могат да се прочетат: ${unit.error}`;
  const active = unit.faults.filter((f) => f.present), stored = unit.faults.filter((f) => !f.present);
  if (!unit.faults.length) return "Няма";
  return el("td", {}, ...[...active, ...stored].map((f) => el("div", { className: f.present ? "red" : "" },
    `${f.code ? `${f.code} ` : ""}${f.name} (${f.present ? "активна" : "запаметена"})`)));
}

function drawUnits() {
  $("units-result").replaceChildren(table(["Блок", "Състояние", "Грешки", ""], info.units.map(({ address, name }) => {
    const unit = units[address] || {};
    const version = !unit.present ? null : !unit.version ? "Не съобщава версията си" : `${unit.version}${unit.known ? "" : " – непозната версия"}`;
    return [el("td", {}, name, version ? el("small", {}, version) : null), el("td", { className: "nowrap" }, unit.reading ? "Проверява се…" : unit.present === undefined ? "–" : unit.present ? "Отговаря" : "Не отговаря"),
      unit.present ? unitFaults(unit) : "",
      unit.present ? el("a", { href: `#units/${address}` }, "Стойности") : ""];
  })));
}

async function scan() {
  const mine = generation;
  units = {};
  $("scan").disabled = true;
  problem(null);
  try {
    for (const [i, { address }] of info.units.entries()) {
      units[address] = { reading: true };
      $("units-status").textContent = `Проверка на блок ${i + 1} от ${info.units.length}…`;
      drawUnits();
      const unit = await api(`/api/units/${address}`);
      if (mine !== generation) return;
      units[address] = unit;
      if (page !== "units") { // the car answers one question at a time: leave it to the open page
        $("units-status").textContent = "Проверката е прекъсната, защото отворихте друга страница.";
        return;
      }
    }
    const found = Object.values(units).filter((u) => u.present);
    const count = found.reduce((sum, u) => sum + u.faults.length, 0);
    $("units-status").textContent = `${plural(found.length, "блок отговаря", "блока отговарят")}, ${plural(count, "грешка", "грешки")}. Проверени в ${new Date().toLocaleTimeString("bg-BG")}`;
  } catch (error) {
    if (mine !== generation) return;
    problem(error);
    for (const [address, unit] of Object.entries(units)) if (unit.reading) delete units[address];
    $("units-status").textContent = "Проверката е прекъсната.";
  } finally {
    $("scan").disabled = false;
    drawUnits();
  }
}

async function showUnit(address) {
  const { name } = info.units.find((u) => u.address === address), mine = generation;
  const again = el("button", { className: "primary", disabled: true }, "Прочети отново"), csv = el("button", { disabled: true }, "Експорт в CSV");
  const filter = el("input", { type: "search", ariaLabel: "Търсене", placeholder: "Търсене", autocomplete: "off" });
  const note = el("p", { className: "note" }, "Четене…"), result = el("div", {});
  again.addEventListener("click", () => showUnit(address));
  $("unit").replaceChildren(el("p", {}, el("a", { href: "#units" }, "Всички блокове")),
    el("div", { className: "title" }, el("h1", {}, name), el("div", { className: "actions" }, filter, csv, again)), note, result);
  const current = () => mine === generation && location.hash === `#units/${address}` && note.isConnected;
  try {
    const unit = await api(`/api/units/${address}/values`);
    if (!current()) return;
    problem(null);
    const shown = (v) => v.value === null ? "–" : `${v.value}${v.unit ? ` ${v.unit}` : ""}`;
    const draw = () => {
      const text = filter.value.trim().toLowerCase();
      const groups = unit.groups.map((g) => ({ ...g, values: g.values.filter((v) => `${v.name || ""} ${t(v.name || "")} ${v.original}`.toLowerCase().includes(text)) }))
        .filter((g) => g.values.length || (!text && g.error));
      result.replaceChildren(...groups.flatMap((g) => [el("h2", {}, g.title || `Заявка ${g.command}`, " ", el("small", {}, g.title ? g.command : "")),
        g.error ? el("p", { className: "note" }, `Не може да се прочете: ${g.error}`) :
          table(["Стойност", "Прочетено"], g.values.map((v) => [
            v.name ? el("td", {}, v.name, el("small", { lang: "fr" }, v.original)) : el("td", { lang: "fr" }, v.original), shown(v)]))]));
      if (!groups.length) result.replaceChildren(el("p", {}, "Няма такава стойност."));
    };
    draw();
    filter.addEventListener("input", draw);
    csv.addEventListener("click", () => download(`vel-satis-${language === "en" ? "unit" : "blok"}-${address}.csv`, [["Заявка", "Стойност", "Френско име", "Прочетено", "Единица"],
      ...unit.groups.flatMap((g) => g.values.map((v) => [g.command, v.name || v.original, v.original, v.value, v.unit]))]));
    csv.disabled = false;
    note.textContent = `Версия: ${unit.version || "не я съобщава"}. Стойности като 0x1F са без описание в базата данни. Прочетени в ${new Date().toLocaleTimeString("bg-BG")}`;
    if (!unit.known) note.after(el("p", { className: "red" }, "Тази версия на блока не е в базата данни. Стойностите може да са грешни."));
  } catch (error) {
    if (!current()) return;
    problem(error);
    note.textContent = "Стойностите не могат да бъдат прочетени.";
  } finally {
    again.disabled = false;
  }
}

/* Mileage and injectors */

const count = (value, unit) => value === null ? "–" : `${value}${unit}`;

function drawHistory({ mileage, injectors }) {
  const parts = [el("h2", {}, "Пробег с грешки")];
  if (mileage.error) parts.push(el("p", { className: "red" }, `Не може да се прочете: ${mileage.error}`));
  else {
    parts.push(table(["Памет на блока на двигателя", "Стойност"], [
      ["Запаметени грешки", String(mileage.count)],
      ["Изминати с лампа „Check Engine“", `${mileage.mil_km} km`],
      ["Изминати със сервизна лампа (степен 1)", `${mileage.service_km} km`]], [1]));
    if (mileage.faults.length) parts.push(el("h2", {}, "Подробности за грешките"),
      table(["Код", "Грешка", "Състояние", "Пробег с нея", "Появявания", "Обороти при поява"], mileage.faults.map((f) => [f.code,
        el("td", {}, f.name, f.name !== f.original ? el("small", { lang: "fr" }, f.original) : null),
        el("td", { className: f.present ? "nowrap red" : "nowrap" }, f.present ? "Активна" : "Запаметена"),
        count(f.km, " km"), count(f.times, ""), count(f.rpm, " об/мин")]), [3, 4, 5]));
    if (mileage.count > mileage.faults.length)
      parts.push(el("p", { className: "note" }, "Блокът дава подробности за най-много две грешки. Вижте всички в „Кодове за грешки“."));
  }
  parts.push(el("h2", {}, "Корекционни кодове на дюзите (IMA)"));
  if (injectors.error) parts.push(el("p", { className: "red" }, `Не може да се прочете: ${injectors.error}`));
  else parts.push(table(["Дюза", "Код в управляващия блок"], injectors.codes.map((code, i) => [String(i + 1), code])),
    el("p", { className: "note" }, `Състояние на кодовете: ${injectors.status.toLowerCase()}. Сравнете ги с кодовете, отпечатани върху самите дюзи.`));
  if (status.connection.mode === "demo") parts.push(el("p", { className: "note" }, "Демо: пробегът и кодовете са измислени."));
  $("history-result").replaceChildren(...parts);
}

async function readHistory() {
  const mine = generation;
  $("read-history").disabled = true;
  $("history-status").textContent = "Четене…";
  try {
    const result = await api("/api/history");
    if (mine !== generation) return;
    problem(null);
    drawHistory(result);
    $("history-status").textContent = `Прочетени в ${new Date().toLocaleTimeString("bg-BG")}`;
  } catch (error) {
    problem(error);
    $("history-status").textContent = "Данните не могат да бъдат прочетени.";
  } finally {
    $("read-history").disabled = false;
  }
}

/* Logs */

async function showLogs() {
  const list = await api("/api/logs");
  if (location.hash !== "#logs") return;
  logCharts = null;
  $("logs").replaceChildren(el("div", { className: "title" }, el("h1", {}, "Записи")),
    list.length ? table(["Записано", "Източник", "Времетраене", "Анализ", ""], list.map((log) => [
      el("td", { className: "nowrap" }, when(log.started)), source(log),
      `${clock(log.seconds)}${["interrupted", "lost"].includes(log.reason) ? " (прекъснат)" : ""}`,
      log.attention.length ? el("td", { className: "red" }, `За проверка: ${log.attention.join(", ").toLowerCase()}`) :
        log.not_judged ? `Няма отклонения, проверки без оценка: ${log.not_judged}` : "Няма отклонения",
      el("a", { href: `#logs/${log.id}` }, "Отвори")])) :
      el("p", {}, "Още няма записи. Започнете запис от страницата ", el("a", { href: "#monitor" }, "Живи данни"), "."),
    el("p", { className: "note" }, `Записите са в папка ${info.folder}`));
}

async function showLog(id) {
  const { log, analysis } = await api(`/api/logs/${encodeURIComponent(id)}`);
  if (location.hash !== `#logs/${id}`) return;
  const csv = el("button", {}, "Експорт в CSV");
  csv.addEventListener("click", () => {
    const keys = info.signals.map((s) => s.key);
    download(`vel-satis-${log.mode}-${log.id.slice(0, 15)}.csv`, [
      ["Секунди", ...keys.map((k) => `${signals[k].label} (${signals[k].unit})`)],
      ...log.samples.map((s) => [s.t, ...keys.map((k) => s.values[k])])]);
  });
  logCharts = new ChartStack(true, CHARTS);
  for (const check of analysis.checks) if (check.signal) logCharts.flags[check.signal] = check.spans;
  const flagged = analysis.checks.some((c) => c.spans.length);
  const health = log.health_end || log.health_start;
  $("logs").replaceChildren(
    el("p", {}, el("a", { href: "#logs" }, "Всички записи")),
    el("div", { className: "title" }, el("h1", {}, when(log.started)), csv),
    el("p", { className: "note" }, `${source(log)}. Времетраене ${clock(analysis.seconds)}. ${REASONS[log.reason]}.`),
    el("h2", {}, "Анализ"),
    table(["Проверка", "Резултат", "Подробности"], analysis.checks.map((c) => [el("td", { className: "nowrap" }, c.name),
      el("td", { className: c.status === "attention" ? "nowrap red" : "nowrap" }, RESULTS[c.status]), c.detail])),
    el("p", { className: "note" }, "По ориентировъчни граници, не по данни на Renault. Използвайте анализа, за да решите какво да проверите, а не за смяна на части."),
    el("h2", {}, "Графики"), logCharts.node,
    el("p", { className: "note" }, `Където има зададена стойност, синьото е действителната, а черното – зададената.${flagged ? " Оцветено: отбелязано в анализа." : ""} Посочете графика, за да видите стойностите в този момент, и щракнете за цял екран.`),
    el("h2", {}, "Статистика"),
    table(["Параметър", "Най-ниска", "Средна", "Най-висока", "Единица"], analysis.statistics.map((s) =>
      [signals[s.key].label, format(s.key, s.min), format(s.key, s.avg), format(s.key, s.max), signals[s.key].unit]), [1, 2, 3]),
    el("h2", {}, "Кодове за грешки"), health ? faultTable(health) : el("p", {}, "Не са прочетени."));
  logCharts.show(log.samples);
}

/* Pages */

async function route() {
  $("menu").hidden = !entered;
  $("setup").hidden = entered;
  if (!entered) {
    page = "";
    for (const section of document.querySelectorAll("main > section:not(#setup)")) section.hidden = true;
    return drawSetup();
  }
  const [name, id] = location.hash.slice(1).split("/");
  const next = ["home", "monitor", "egr", "wheels", "faults", "units", "history", "logs"].includes(name) ? name : "home";
  if (next !== page) problem(null);
  page = next;
  for (const section of document.querySelectorAll("main > section")) section.hidden = section.id !== page;
  for (const link of document.querySelectorAll("nav a"))
    link.hash === `#${page}` ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
  if (live[page]) { live[page].draw(); live[page].read(); }
  if (page === "units") {
    const one = info.units.some((u) => u.address === id);
    $("units-list").hidden = one;
    $("unit").hidden = !one;
    if (one) showUnit(id);
    else { problem(null); drawUnits(); }
  }
  if (page === "logs") {
    try { await (id ? showLog(id) : showLogs()); } catch (error) { $("logs").replaceChildren(el("a", { href: "#logs" }, "Всички записи")); problem(error); }
  }
}

async function start() {
  try {
    info = await api("/api/info");
  } catch (error) {
    problem(error);
    return setTimeout(start, 2000);
  }
  problem(null);
  signals = Object.fromEntries([...info.signals, ...info.other_signals].map((s) => [s.key, s]));
  $("scenario").replaceChildren(...Object.entries(info.scenarios).map(([key, name]) => el("option", { value: key }, name)));
  $("scenario").value = info.scenario;
  for (const [name, spec] of Object.entries(LIVE)) live[name] = new LivePage(name, spec);

  $("scenario").addEventListener("change", async () => {
    try {
      await api("/api/scenario", { scenario: $("scenario").value });
      clearData("Ситуацията е сменена. Прочетете данните отново.");
    } catch (error) { problem(error); }
  });
  $("ports").addEventListener("change", () => { $("wifi-row").hidden = chosenPort() !== "wifi"; });
  $("refresh").addEventListener("click", readPorts);
  $("setup-2").addEventListener("submit", (event) => { event.preventDefault(); connect(); });
  $("to-adapter").addEventListener("click", () => goTo(2));
  $("to-prepare").addEventListener("click", () => goTo(1));
  $("back").addEventListener("click", () => goTo(2));
  $("retry").addEventListener("click", () => changeConnection("/api/connect", { address: status.connection.address }));
  $("cancel").addEventListener("click", async () => { if (await changeConnection("/api/disconnect")) goTo(2); });
  $("enter").addEventListener("click", enter);
  $("leave-demo").addEventListener("click", () => changeConnection("/api/disconnect"));
  $("disconnect").addEventListener("click", () => changeConnection("/api/disconnect"));
  $("use-demo").addEventListener("click", () => changeConnection("/api/demo"));
  $("record").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      status = await api("/api/record", { seconds: Number($("seconds").value) });
      drawRecording();
    } catch (error) { problem(error); }
  });
  $("ended").addEventListener("close", () => localStorage.setItem("seen-recording", $("ended").dataset.ended));
  $("ended-close").addEventListener("click", () => $("ended").close());
  $("ended-open").addEventListener("click", () => $("ended").close());
  $("read-history").addEventListener("click", readHistory);
  $("scan").addEventListener("click", scan);
  $("read-faults").addEventListener("click", readFaults);
  $("faults-csv").addEventListener("click", exportFaults);
  addEventListener("hashchange", () => { $("full").close(); scrollTo(0, 0); route(); });
  addEventListener("resize", () => { for (const item of Object.values(live)) item.stack.draw(); if (logCharts) logCharts.draw(); });
  clearData();
  await readStatus();
  route();
  setInterval(() => { readStatus(); if (live[page]) live[page].read(); }, 1000);
}

start();
