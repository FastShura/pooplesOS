const CATEGORY_COLOR = {
  Priority: "#ff2bd6",
  Fleet: "#ff9f1a",
  Commercial: "#00e5ff",
  Residential: "#e8eef5",
  "Wi-Fi only": "#8b97a8",
};

const state = {
  payload: null,
  tab: "radar",
  audioCtx: null,
  lastAlertKeys: new Set(),
};

const radar = document.getElementById("radar");
const ctx = radar.getContext("2d");

function $(id) { return document.getElementById(id); }

function toast(message) {
  const el = $("toast");
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.add("hidden"), 2200);
}

async function api(path, options) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) throw new Error(`${path} failed`);
  return res.json();
}

function setTab(name) {
  state.tab = name;
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === name);
  });
  document.querySelectorAll(".view").forEach((view) => {
    view.classList.toggle("active", view.id === `view-${name}`);
  });
}

function formatTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString([], { hour12: false });
}

function rssiRadius(rssi, maxR) {
  const strength = Math.min(1, Math.max(0, (Number(rssi) + 95) / 60));
  return maxR * (0.90 - strength * 0.78);
}

function macAngle(mac) {
  let hash = 0;
  for (const ch of mac) hash = (hash * 33 + ch.charCodeAt(0)) >>> 0;
  return ((hash % 360) * Math.PI) / 180;
}

function drawRadar(devices) {
  const w = radar.width;
  const h = radar.height;
  const cx = w / 2;
  const cy = h / 2;
  const maxR = Math.min(cx, cy) - 8;
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#05090d";
  ctx.beginPath();
  ctx.arc(cx, cy, maxR, 0, Math.PI * 2);
  ctx.fill();

  ctx.strokeStyle = "rgba(0, 229, 255, 0.35)";
  ctx.lineWidth = 1;
  for (let i = 1; i <= 4; i += 1) {
    ctx.beginPath();
    ctx.arc(cx, cy, (maxR * i) / 4, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.moveTo(cx - maxR, cy);
  ctx.lineTo(cx + maxR, cy);
  ctx.moveTo(cx, cy - maxR);
  ctx.lineTo(cx, cy + maxR);
  ctx.stroke();

  const sweep = ((Date.now() / 18) % 360) * (Math.PI / 180);
  const gradient = ctx.createRadialGradient(cx, cy, 0, cx, cy, maxR);
  gradient.addColorStop(0, "rgba(0, 229, 255, 0.18)");
  gradient.addColorStop(1, "rgba(0, 229, 255, 0)");
  ctx.fillStyle = gradient;
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.arc(cx, cy, maxR, sweep, sweep + 0.45);
  ctx.closePath();
  ctx.fill();

  ctx.strokeStyle = "rgba(0, 229, 255, 0.9)";
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.cos(sweep) * maxR, cy + Math.sin(sweep) * maxR);
  ctx.stroke();

  (devices || []).forEach((device) => {
    const angle = macAngle(device.mac);
    const radius = rssiRadius(device.rssi, maxR);
    const x = cx + Math.cos(angle) * radius;
    const y = cy + Math.sin(angle) * radius;
    ctx.fillStyle = CATEGORY_COLOR[device.category] || CATEGORY_COLOR["Wi-Fi only"];
    ctx.beginPath();
    ctx.arc(x, y, device.radio === "ble" ? 4.5 : 3.5, 0, Math.PI * 2);
    ctx.fill();
  });
}

function deviceCard(device) {
  const hidden = device.hidden || device.ssid === "<hidden>";
  const freq = device.freq_mhz ? `${device.freq_mhz} MHz` : "—";
  const catClass = device.category === "Wi-Fi only" ? "cat-Wi-Fi" : `cat-${device.category}`;
  return `
    <article class="card ${device.category}" data-category="${device.category}">
      <div class="card-top">
        <div class="ssid ${hidden ? "is-hidden" : ""}">${escapeHtml(device.ssid)}</div>
        <div class="rssi">${device.rssi} dBm</div>
      </div>
      <div class="meta">${escapeHtml(device.mac)} · ${escapeHtml(device.radio.toUpperCase())}</div>
      <div class="sub"><span class="${catClass}">${escapeHtml(device.category)}</span> · ${escapeHtml(device.vendor || "Unknown")}</div>
      <div class="sub">${escapeHtml(device.association || "")}</div>
      <div class="sub">${freq} · ch ${device.channel ?? "—"} · ${escapeHtml(device.trend)}</div>
      <div class="sub">First ${formatTime(device.first_seen)} · Last ${formatTime(device.last_seen)}</div>
      <div class="card-actions">
        <button class="promote" data-kind="mac" data-value="${escapeHtml(device.mac)}" type="button">Promote</button>
        <button class="ignore" data-kind="mac" data-value="${escapeHtml(device.mac)}" type="button">Ignore</button>
      </div>
    </article>
  `;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderCards(devices) {
  const root = $("device-cards");
  if (!devices.length) {
    root.innerHTML = `<div class="empty">No live signals yet. In demo mode, devices appear within a second.</div>`;
    return;
  }
  root.innerHTML = devices.map(deviceCard).join("");
}

function renderSightings(sightings) {
  const root = $("sightings-list");
  if (!sightings.length) {
    root.innerHTML = `<div class="empty">No patrol marks yet. Tap MARK PATROL CAR when a unit is nearby.</div>`;
    return;
  }
  root.innerHTML = sightings.map((sighting) => {
    const gps = sighting.lat != null ? `${sighting.lat.toFixed(5)}, ${sighting.lon.toFixed(5)}` : "no GPS";
    const preview = (sighting.devices || []).slice(0, 4).map((d) => escapeHtml(d.ssid || d.mac)).join(" · ");
    return `
      <article class="row">
        <div class="row-top"><strong>Mark #${sighting.id}</strong><span>${formatTime(sighting.created_at)}</span></div>
        <div class="sub">${sighting.device_count} signals · ${gps}</div>
        <div class="meta">${preview}</div>
      </article>
    `;
  }).join("");
}

function renderCorrelations(items) {
  const root = $("correlations-list");
  if (!items.length) {
    root.innerHTML = `<div class="empty">Correlations appear after the same MAC, OUI, or SSID shows up in multiple marks.</div>`;
    return;
  }
  root.innerHTML = items.map((item) => `
    <article class="row">
      <div class="row-top"><strong>${escapeHtml(item.kind.toUpperCase())} ${escapeHtml(item.value)}</strong><span>${item.sighting_count} marks</span></div>
      <div class="sub">${escapeHtml(item.reason)}</div>
      <div class="meta">${escapeHtml(item.vendor || "")} ${item.ssid ? "· " + escapeHtml(item.ssid) : ""}</div>
      <div class="row-actions">
        <button class="promote" data-kind="${escapeHtml(item.kind)}" data-value="${escapeHtml(item.value)}" type="button">Promote to Priority</button>
        <button class="ignore" data-kind="${escapeHtml(item.kind)}" data-value="${escapeHtml(item.value)}" type="button">Ignore</button>
      </div>
    </article>
  `).join("");
}

function renderList(rootId, items, empty, action) {
  const root = $(rootId);
  if (!items.length) {
    root.innerHTML = `<div class="empty">${empty}</div>`;
    return;
  }
  root.innerHTML = items.map((item) => `
    <article class="row">
      <div class="row-top"><strong>${escapeHtml(item.kind)} ${escapeHtml(item.value)}</strong></div>
      <div class="sub">${escapeHtml(item.note || item.category || "")}</div>
      <div class="row-actions">
        <button class="mini" data-action="${action}" data-kind="${escapeHtml(item.kind)}" data-value="${escapeHtml(item.value)}" type="button">Remove</button>
      </div>
    </article>
  `).join("");
}

function unlockAudio() {
  try {
    state.audioCtx = state.audioCtx || new AudioContext();
    if (state.audioCtx.state === "suspended") state.audioCtx.resume();
  } catch (_err) {
    /* kiosk browsers may block audio until a tap */
  }
}

function beep() {
  try {
    if (!state.audioCtx) return;
    const osc = state.audioCtx.createOscillator();
    const gain = state.audioCtx.createGain();
    osc.frequency.value = 880;
    gain.gain.value = 0.07;
    osc.connect(gain);
    gain.connect(state.audioCtx.destination);
    osc.start();
    setTimeout(() => osc.stop(), 160);
  } catch (_err) {
    /* ignore playback errors */
  }
}

function applyState(payload) {
  state.payload = payload;
  const devices = payload.devices || [];
  $("pill-mode").textContent = (payload.mode || "live").toUpperCase();
  $("pill-wifi").textContent = `Wi-Fi ${payload.wifi?.status || "—"}`;
  $("pill-ble").textContent = payload.ble_enabled ? "BLE on" : "BLE off";
  $("count-wifi").textContent = `Wi-Fi radar points ${payload.counts?.wifi ?? 0}`;
  $("count-ble").textContent = `BLE devices ${payload.counts?.ble ?? 0}`;
  $("last-refresh").textContent = `Last refresh ${formatTime(payload.last_refresh)}`;
  $("device-count").textContent = `${devices.length} live`;
  $("btn-ble").textContent = payload.ble_enabled ? "STOP BLE" : "START BLE";
  $("btn-ble").classList.toggle("on", !!payload.ble_enabled);
  $("btn-mute").textContent = payload.audio_muted ? "UNMUTE ALERTS" : "MUTE ALERTS";
  $("btn-mute").classList.toggle("on", !!payload.audio_muted);
  renderCards(devices);
  renderSightings(payload.sightings || []);
  renderCorrelations(payload.correlations || []);
  renderList("watchlist-list", payload.watchlist || [], "No promoted signatures yet.", "unpromote");
  renderList("ignore-list", payload.ignore_list || [], "Ignore list is empty.", "unignore");
  drawRadar(devices);

  if (!payload.audio_muted) {
    (payload.alerts || []).forEach((device) => {
      const key = `${device.key}:${device.last_seen}`;
      if (!state.lastAlertKeys.has(device.key)) {
        beep();
      }
      state.lastAlertKeys.add(device.key);
    });
  }
}

function connectWs() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "state") applyState(msg.payload);
  };
  ws.onclose = () => setTimeout(connectWs, 1200);
  setInterval(() => {
    if (ws.readyState === WebSocket.OPEN) ws.send("ping");
  }, 15000);
}

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => setTab(btn.dataset.tab));
});

$("btn-mark").addEventListener("click", async () => {
  unlockAudio();
  const result = await api("/api/mark", { method: "POST", body: JSON.stringify({ note: "MARK PATROL CAR" }) });
  toast(`Marked ${result.sighting.device_count} signals`);
});

$("btn-ble").addEventListener("click", async () => {
  unlockAudio();
  const enabled = !(state.payload && state.payload.ble_enabled);
  if (state.payload) state.payload.ble_enabled = enabled;
  $("btn-ble").textContent = enabled ? "STOP BLE" : "START BLE";
  $("btn-ble").classList.toggle("on", enabled);
  $("pill-ble").textContent = enabled ? "BLE on" : "BLE off";
  await api(enabled ? "/api/ble/start" : "/api/ble/stop", { method: "POST" });
  toast(enabled ? "BLE scan started" : "BLE scan stopped");
});

$("btn-mute").addEventListener("click", async () => {
  unlockAudio();
  const muted = !(state.payload && state.payload.audio_muted);
  if (state.payload) state.payload.audio_muted = muted;
  $("btn-mute").textContent = muted ? "UNMUTE ALERTS" : "MUTE ALERTS";
  $("btn-mute").classList.toggle("on", muted);
  await api("/api/audio/mute", { method: "POST", body: JSON.stringify({ muted }) });
});

document.body.addEventListener("click", async (event) => {
  const btn = event.target.closest("button");
  if (!btn) return;
  if (btn.classList.contains("promote")) {
    await api("/api/promote", { method: "POST", body: JSON.stringify({ kind: btn.dataset.kind, value: btn.dataset.value }) });
    toast(`Promoted ${btn.dataset.value} to Priority`);
  }
  if (btn.classList.contains("ignore")) {
    await api("/api/ignore", { method: "POST", body: JSON.stringify({ kind: btn.dataset.kind, value: btn.dataset.value }) });
    toast(`Ignored ${btn.dataset.value}`);
  }
  if (btn.dataset.action === "unpromote") {
    await api("/api/unpromote", { method: "POST", body: JSON.stringify({ kind: btn.dataset.kind, value: btn.dataset.value }) });
  }
  if (btn.dataset.action === "unignore") {
    await api("/api/unignore", { method: "POST", body: JSON.stringify({ kind: btn.dataset.kind, value: btn.dataset.value }) });
  }
});

function tickRadar() {
  if (state.payload) drawRadar(state.payload.devices || []);
  requestAnimationFrame(tickRadar);
}

connectWs();
requestAnimationFrame(tickRadar);
api("/api/status").then(() => {}).catch(() => {});
