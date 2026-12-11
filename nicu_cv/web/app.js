"use strict";

const PARAMS = new URLSearchParams(location.search);
const WS_URL = PARAMS.get("ws") || `ws://${location.hostname}:8765`;
const MOCK_URL = PARAMS.get("mock");

const MAX_POINTS = 400;
const MAX_ROWS = 300;

const el = (id) => document.getElementById(id);

const state = {
  rr: [],
  stress: [],
  rows: [],
  alerts: [],
  connected: false,
  lastSeq: 0,
  sessionId: null,
  sessionStatus: null,
  sessionEnd: null,
  eventIds: new Set(),
  beepOn: false,
  audio: null,
};

const BAND = {
  normal: "#35d07f",
  elevated: "#ffb020",
  critical: "#ff4d4d",
};

function fmt(v, digits = 1, dash = "—") {
  if (v === null || v === undefined || Number.isNaN(v)) return dash;
  return Number(v).toFixed(digits);
}

function setText(id, text) {
  const node = el(id);
  if (node && node.textContent !== text) node.textContent = text;
}

function drawChart(canvas, series, opts) {
  if (!canvas) return;
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth || 900;
  const w = Math.max(320, Math.floor(cssW * dpr));
  const h = Math.max(120, Math.floor((opts.height || 220) * dpr));
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const W = canvas.width / dpr;
  const H = canvas.height / dpr;

  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#1a2438";
  ctx.fillRect(0, 0, W, H);

  let lo = opts.min === undefined ? null : opts.min;
  let hi = opts.max === undefined ? null : opts.max;
  if (lo === null || hi === null) {
    let mn = Infinity;
    let mx = -Infinity;
    for (const v of series) {
      const n = typeof v === "number" ? v : v.v;
      if (n === null || Number.isNaN(n)) continue;
      if (n < mn) mn = n;
      if (n > mx) mx = n;
    }
    if (!isFinite(mn)) {
      mn = 0;
      mx = 1;
    }
    const pad = Math.max(1, (mx - mn) * 0.15);
    lo = mn - pad;
    hi = mx + pad;
  }
  if (hi - lo < 1e-6) hi = lo + 1;

  const padL = 38;
  const padR = 8;
  const padT = 10;
  const padB = 18;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const yOf = (v) => padT + plotH - ((v - lo) / (hi - lo)) * plotH;
  const xOf = (i, n) => padL + (n <= 1 ? 0 : (i / (n - 1)) * plotW);

  ctx.strokeStyle = "#263149";
  ctx.fillStyle = "#8fa0b8";
  ctx.font = "10px system-ui, sans-serif";
  ctx.lineWidth = 1;
  for (let k = 0; k <= 4; k++) {
    const v = lo + ((hi - lo) * k) / 4;
    const y = yOf(v);
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(W - padR, y);
    ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(v.toFixed(opts.decimals ?? 0), padL - 6, y + 3);
  }

  if (opts.threshold !== undefined && opts.threshold >= lo && opts.threshold <= hi) {
    const y = yOf(opts.threshold);
    ctx.save();
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = opts.thresholdColor || "#ffb020";
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(W - padR, y);
    ctx.stroke();
    ctx.restore();
  }

  if (!series.length) {
    ctx.fillStyle = "#8fa0b8";
    ctx.textAlign = "center";
    ctx.fillText("waiting for telemetry…", W / 2, H / 2);
    return;
  }

  const anyValue = series.some((s) => {
    const v = typeof s === "number" ? s : s.v;
    return v !== null && v !== undefined && !Number.isNaN(v);
  });
  if (!anyValue) {
    ctx.fillStyle = "#8fa0b8";
    ctx.textAlign = "center";
    ctx.fillText(opts.emptyText || "no respiratory signal", W / 2, H / 2);
    ctx.save();
    ctx.setLineDash([3, 5]);
    ctx.strokeStyle = "#3b4a63";
    ctx.beginPath();
    ctx.moveTo(padL, padT + plotH);
    ctx.lineTo(W - padR, padT + plotH);
    ctx.stroke();
    ctx.restore();
    return;
  }

  if (opts.fill) {
    ctx.beginPath();
    ctx.moveTo(xOf(0, series.length), yOf(lo));
    series.forEach((item, i) => {
      const v = typeof item === "number" ? item : item.v;
      if (v === null) return;
      ctx.lineTo(xOf(i, series.length), yOf(v));
    });
    ctx.lineTo(xOf(series.length - 1, series.length), yOf(lo));
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, padT, 0, padT + plotH);
    grad.addColorStop(0, opts.fill);
    grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = grad;
    ctx.fill();
  }

  ctx.beginPath();
  let started = false;
  series.forEach((item, i) => {
    const v = typeof item === "number" ? item : item.v;
    if (v === null || v === undefined) return;
    const x = xOf(i, series.length);
    const y = yOf(v);
    if (!started) {
      ctx.moveTo(x, y);
      started = true;
    } else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = opts.stroke;
  ctx.lineWidth = 2;
  ctx.lineJoin = "round";
  ctx.stroke();

  const last = [...series].reverse().find((s) => (typeof s === "number" ? s : s.v) !== null);
  if (last !== undefined) {
    const v = typeof last === "number" ? last : last.v;
    ctx.beginPath();
    ctx.arc(xOf(series.length - 1, series.length), yOf(v), 3.5, 0, Math.PI * 2);
    ctx.fillStyle = opts.stroke;
    ctx.fill();
  }
}

function renderTiles(rec) {
  const resp = rec.respiration || {};
  const stress = rec.stress || {};
  const pose = rec.pose || {};

  setText("rr", fmt(resp.rate_bpm, 1));
  const status = rec.status || (resp.rate_bpm == null ? "no_estimate" : "ok");
  const STATUS_TEXT = {
    ok: `confidence ${fmt(resp.confidence, 2)}`,
    warming_up: "no estimate yet (warming up)",
    no_estimate: "no estimate (signal too weak / no breaths)",
    tracking_lost: "TRACKING LOST - no estimate",
    invalid_input: "invalid input frame - no estimate",
  };
  setText("rrConf", STATUS_TEXT[status] || status);

  const band = stress.band || "normal";
  setText("stress", fmt(stress.score, 2));
  setText("band", band);
  const bandNode = el("band");
  bandNode.className = `band ${band}`;

  setText("gap", fmt(resp.seconds_since_breath, 1));
  setText("apneaFlag", stress.apnea ? "APNEA DETECTED" : "no apnea");
  if (el("apneaFlag")) el("apneaFlag").style.color = stress.apnea ? "#ff4d4d" : "";

  setText("posture", pose.detected ? pose.posture : "not detected");
  setText("postureScore", pose.detected ? `score ${fmt(pose.posture_score, 2)}` : "pose unavailable");

  const tileStress = el("tileStress");
  tileStress.className = `tile ${band === "critical" ? "critical" : band === "elevated" ? "elevated" : ""}`;
  const tileRR = el("tileRR");
  tileRR.className = `tile ${stress.apnea ? "critical" : ""}`;
}

function renderTable() {
  const body = document.querySelector("#history tbody");
  if (!body) return;
  const rows = state.rows.slice(-MAX_ROWS).reverse();
  const html = rows
    .map((r) => {
      const resp = r.respiration || {};
      const st = r.stress || {};
      return `<tr>
        <td>${fmt(r.monotonic, 1)}</td>
        <td>${fmt(resp.rate_bpm, 1)}</td>
        <td>${fmt(resp.confidence, 2)}</td>
        <td>${fmt(resp.seconds_since_breath, 1)}</td>
        <td>${fmt(st.score, 2)}</td>
        <td>${st.band || "—"}</td>
        <td>${st.apnea ? "YES" : "no"}</td>
        <td>${r.roi_mode || "—"}</td>
      </tr>`;
    })
    .join("");
  body.innerHTML = html;
}

function renderAlerts() {
  const list = el("alerts");
  if (!list) return;
  if (!state.alerts.length) {
    list.innerHTML = '<li class="empty">no alerts yet</li>';
    return;
  }
  list.innerHTML = state.alerts
    .slice(0, 40)
    .map((a) => {
      const sev = a.severity || "info";
      const t = a.started_at !== undefined ? `${fmt(a.started_at, 1)}s` : "";
      const label = a.label ? `[${a.label}] ` : "";
      return `<li class="${sev}"><span>${label}${a.message || a.kind}</span><span class="when">${a.kind} · ${t}</span></li>`;
    })
    .join("");
}

function beep(severity) {
  if (!state.beepOn || !state.audio) return;
  const ctx = state.audio;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.type = severity === "critical" ? "square" : "sine";
  osc.frequency.value = severity === "critical" ? 880 : 620;
  const now = ctx.currentTime;
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(0.18, now + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + (severity === "critical" ? 0.45 : 0.22));
  osc.start(now);
  osc.stop(now + 0.5);
}

function resetSession(session) {
  state.rr = [];
  state.stress = [];
  state.rows = [];
  state.alerts = [];
  state.lastSeq = 0;
  state.eventIds = new Set();
  state.sessionId = session ? session.session_id : null;
  state.sessionEnd = session && session.end_reason ? session : null;
  renderSession(session);
}

function renderSession(session) {
  const node = el("session");
  if (!node) return;
  if (!session) {
    node.textContent = "no session";
    return;
  }
  const end = state.sessionEnd;
  let text = `session ${session.session_id} · ${session.clip_id}${session.test ? " · TEST" : ""}`;
  if (end) text += end.end_reason === "error" ? ` · FAILED: ${end.error}` : ` · replay ${end.end_reason}`;
  node.textContent = text;
  node.className = end && end.end_reason === "error" ? "session error" : "session";
}

function pushState(rec) {
  if (rec.session_id && state.sessionId && rec.session_id !== state.sessionId) return; // stale session
  if (rec.seq && rec.seq <= state.lastSeq) return;
  state.lastSeq = rec.seq || state.lastSeq;

  state.rr.push({ v: rec.respiration?.rate_bpm ?? null });
  state.stress.push({ v: rec.stress?.score ?? 0 });
  if (state.rr.length > MAX_POINTS) state.rr.shift();
  if (state.stress.length > MAX_POINTS) state.stress.shift();
  state.rows.push(rec);
  if (state.rows.length > MAX_ROWS) state.rows.shift();
  if (rec.alerts && rec.alerts.length && !rec.session_id) rec.alerts.forEach((a) => onAlert({ type: "alert", data: a }));
}

function paint() {
  const last = state.rows[state.rows.length - 1];
  if (last) renderTiles(last);
  drawChart(el("rrChart"), state.rr, {
    stroke: "#4da3ff",
    fill: "rgba(77,163,255,.18)",
    decimals: 0,
    emptyText: "no respiratory signal",
  });
  drawChart(el("stressChart"), state.stress, {
    stroke: "#ffb020",
    fill: "rgba(255,176,32,.18)",
    min: 0,
    max: 1,
    decimals: 1,
    threshold: 0.7,
    thresholdColor: "#ff4d4d",
  });
  renderTable();
  renderAlerts();
}

function onTelemetry(rec) {
  pushState(rec);
  paint();
}

function onAlert(msg) {
  const a = msg.data || {};
  if (a.session_id && state.sessionId && a.session_id !== state.sessionId) return;
  if (a.event_id) {
    if (state.eventIds.has(a.event_id)) return; // one logical alert, no duplicates on resync
    state.eventIds.add(a.event_id);
  }
  state.alerts.unshift(a);
  state.alerts = state.alerts.slice(0, 200);
  renderAlerts();
  beep(msg.data?.severity);
}

function setConn(on, text) {
  state.connected = on;
  const dot = el("dot");
  dot.className = `dot ${on ? "on" : "wait"}`;
  setText("connText", text);
}

function connect() {
  let ws;
  try {
    ws = new WebSocket(WS_URL);
  } catch (err) {
    setConn(false, `bad url: ${WS_URL}`);
    return;
  }
  setConn(false, `connecting to ${WS_URL}…`);

  ws.onopen = () => setConn(true, "live");
  ws.onclose = () => {
    setConn(false, "disconnected — retrying…");
    setTimeout(connect, 2000);
  };
  ws.onerror = () => setConn(false, "connection error");
  ws.onmessage = (evt) => {
    let msg;
    try {
      msg = JSON.parse(evt.data);
    } catch {
      return;
    }
    if (msg.type === "telemetry") {
      if (!state.sessionId && msg.data && msg.data.session_id) state.sessionId = msg.data.session_id;
      onTelemetry(msg.data);
    } else if (msg.type === "alert") onAlert(msg);
    else if (msg.type === "session_start") {
      resetSession(msg.data);
      paint();
    } else if (msg.type === "session_end") {
      if (msg.data && msg.data.session_id === state.sessionId) {
        state.sessionEnd = msg.data;
        renderSession(msg.data);
        setConn(true, msg.data.end_reason === "error" ? `replay failed: ${msg.data.error}` : `live · replay ${msg.data.end_reason}`);
      }
    } else if (msg.type === "snapshot") {
      const d = msg.data || {};
      // A (re)connect resyncs from scratch: no stale rows, no duplicate alerts.
      resetSession(d.session || null);
      if (Array.isArray(d.history)) {
        d.history.forEach(pushState);
      }
      if (Array.isArray(d.alerts)) {
        d.alerts.slice().reverse().forEach((a) => onAlert({ data: a }));
      }
      paint();
    } else if (msg.type === "pong") {
      setConn(true, "live");
    }
  };
}

async function runMock(url) {
  setConn(false, `replaying recorded telemetry: ${url}`);
  let text;
  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    text = await res.text();
  } catch (err) {
    setConn(false, `failed to load ${url}: ${err.message}`);
    return;
  }
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  const records = lines.map((l) => {
    const rec = JSON.parse(l);
    rec.seq = rec.seq ?? rec.frame_index;
    return rec;
  });

  setConn(true, `recorded replay (${records.length} frames)`);

  if (PARAMS.get("instant") === "1") {
    records.forEach(pushState);
    paint();
    return;
  }

  const speed = Number(PARAMS.get("speed") || 20);
  let i = 0;
  return new Promise(() => {
    const step = () => {
      if (i >= records.length) {
        renderTable();
        renderAlerts();
        return;
      }
      onTelemetry(records[i++]);
      const dt = i > 1 ? (records[i - 1].monotonic - records[i - 2].monotonic) : 0.033;
      setTimeout(step, Math.max(0, (dt * 1000) / speed));
    };
    step();
  });
}

let deferredInstallPrompt = null;

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredInstallPrompt = e;
  const btn = el("installBtn");
  if (btn) btn.hidden = false;
});

window.addEventListener("appinstalled", () => {
  deferredInstallPrompt = null;
  const btn = el("installBtn");
  if (btn) btn.hidden = true;
});

async function init() {
  el("beep").addEventListener("click", async () => {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    if (!state.audio) state.audio = new Ctx();
    state.beepOn = !state.beepOn;
    el("beep").textContent = state.beepOn ? "🔔 alerts on" : "🔇 alerts";
    if (state.audio.state === "suspended") await state.audio.resume();
  });

  el("installBtn").addEventListener("click", async () => {
    if (!deferredInstallPrompt) return;
    deferredInstallPrompt.prompt();
    await deferredInstallPrompt.userChoice;
    deferredInstallPrompt = null;
    el("installBtn").hidden = true;
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }

  if (MOCK_URL) {
    runMock(MOCK_URL);
  } else {
    connect();
  }
  setInterval(() => {
    if (state.connected) renderTable();
  }, 4000);
}

document.addEventListener("DOMContentLoaded", init);