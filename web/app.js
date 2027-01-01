/* F1 Manager 2024 Offline Trainer SPA Controller (100% offline, zero external deps) */

const state = {
  overview: null,
  race: null,
  qualiMeta: null,
  qualiEntries: [],
  career: null,
  sqlTables: [],
  liveData: null,
  liveBusy: false,
  livePitComp: 2,
  liveStratCarIdx: null,
  carModalMode: "save",
  activeTab: "live-memory",
};

// ---------------- HTTP Helpers ----------------
function markBackendOnline(online) {
  const b = document.getElementById("backendDownBanner");
  if (b) b.classList.toggle("hidden", !!online);
}

const T = (key, vars) => (window.I18N ? window.I18N.t(key, vars) : key);
const isEn = () => !!(window.I18N && window.I18N.isEn());

async function apiGet(url) {
  let res;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch (e) {
    markBackendOnline(false);
    throw new Error(T("backend_err"));
  }
  markBackendOnline(true);
  const data = await res.json();
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || `${T("req_fail")} (${res.status})`);
  }
  return data;
}

async function apiPost(url, payload = {}) {
  let res;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch (e) {
    markBackendOnline(false);
    throw new Error(T("backend_err"));
  }
  markBackendOnline(true);
  const data = await res.json();
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || `${T("op_fail")} (${res.status})`);
  }
  return data;
}

function toast(msg, type = "ok") {
  const c = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.25s";
    setTimeout(() => el.remove(), 260);
  }, 3600);
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatMoney(v) {
  const n = Number(v || 0);
  const abs = Math.abs(n);
  if (abs >= 1e6) return `$${(n / 1e6).toFixed(2)}M`;
  return `$${n.toLocaleString()}`;
}

function wearColor(pct) {
  if (pct >= 60) return "#16c784";
  if (pct >= 30) return "#f5b400";
  return "#ef4444";
}

// ---------------- Navigation & Init ----------------
function isLiveModeTab(tab) {
  return tab === "live-memory" || tab === "ai-director";
}

function syncSaveBarVisibility() {
  const grp = document.getElementById("saveBarGroup");
  if (grp) {
    const hide = isLiveModeTab(state.activeTab);
    grp.classList.toggle("hidden", hide);
    grp.style.display = hide ? "none" : "inline-flex";
  }
  updateHeaderAndSidebar();
}

function updateHeaderAndSidebar() {
  const liveSess = state.liveData?.session;
  const liveSt = state.liveData?.status;
  const metaEl = document.getElementById("saveMetaLine");
  const titleEl = document.getElementById("sbCardTitle");
  const lbl1 = document.getElementById("sbLbl1");
  const lbl2 = document.getElementById("sbLbl2");
  const lbl3 = document.getElementById("sbLbl3");
  const lbl4 = document.getElementById("sbLbl4");

  if (isLiveModeTab(state.activeTab)) {
    if (titleEl) titleEl.textContent = T("sb_live_title");
    if (lbl1) lbl1.textContent = T("sb_live_l1");
    if (lbl2) lbl2.textContent = T("sb_live_l2");
    if (lbl3) lbl3.textContent = T("sb_live_l3");
    if (lbl4) lbl4.textContent = T("sb_live_l4");

    if (liveSess) {
      const trk = (isEn() ? liveSess.track_name_en : liveSess.track_name) || liveSess.track_name || (isEn() ? "Live Circuit" : "实时赛道");
      const team = (isEn() ? liveSess.player_team_name_en : liveSess.player_team_name) || liveSess.player_team_name || `Team #${liveSess.player_team_index + 1}`;
      const stageTxt = (isEn() ? liveSess.stage_en : liveSess.stage_zh) || liveSess.stage_zh;
      const lap = liveSess.total_laps > 0 ? T("lap_fmt", { cur: liveSess.current_lap, tot: liveSess.total_laps }) : "";
      const src = liveSess.roster_source === "live_ram" ? T("sb_live_ram_src") : T("sb_live_fb_src");
      if (metaEl) metaEl.textContent = T("sb_live_meta", { trk, stage: stageTxt, lap, team });
      document.getElementById("sbTeam").textContent = team;
      document.getElementById("sbTeam").style.color = liveSess.player_team_color || "#34d399";
      document.getElementById("sbSeason").textContent = T("sb_live_cars", { n: liveSess.car_count });
      document.getElementById("sbBalance").textContent = trk;
      document.getElementById("sbMidStatus").textContent = src;
      document.getElementById("sbMidStatus").style.color = "#34d399";
      document.getElementById("sbWeekend").textContent = `${stageTxt} ${lap}`.trim();
    } else {
      if (metaEl) {
        metaEl.textContent = liveSt?.attached
          ? T("sb_live_wait_meta_att", { pid: liveSt.pid })
          : T("sb_live_wait_meta_off");
      }
      document.getElementById("sbTeam").textContent = liveSt?.attached ? T("sb_live_wait_team_att") : T("sb_live_wait_team_off");
      document.getElementById("sbTeam").style.color = "#93c5fd";
      document.getElementById("sbSeason").textContent = T("sb_live_mode_val");
      document.getElementById("sbBalance").textContent = "--";
      document.getElementById("sbMidStatus").textContent = T("sb_live_ram_lbl");
      document.getElementById("sbMidStatus").style.color = "#93c5fd";
      document.getElementById("sbWeekend").textContent = liveSt?.attached ? T("sb_live_menu") : T("sb_live_off");
    }
    return;
  }

  // Offline Save Mode tabs
  if (titleEl) titleEl.textContent = T("sb_save_title");
  if (lbl1) lbl1.textContent = T("sb_save_l1");
  if (lbl2) lbl2.textContent = T("sb_save_l2");
  if (lbl3) lbl3.textContent = T("sb_save_l3");
  if (lbl4) lbl4.textContent = T("sb_save_l4");
  const ov = state.overview;
  if (!ov) {
    if (metaEl) metaEl.textContent = T("sb_save_none_meta");
    document.getElementById("sbTeam").textContent = T("sb_save_none");
    document.getElementById("sbTeam").style.color = "#8d9bb5";
    document.getElementById("sbSeason").textContent = "--";
    document.getElementById("sbBalance").textContent = "--";
    document.getElementById("sbMidStatus").textContent = T("sb_save_no_save");
    document.getElementById("sbWeekend").textContent = "--";
    return;
  }
  if (metaEl) metaEl.textContent = T("sb_save_meta", { name: ov.save_name, season: ov.season, team: ov.player_team_name });
  document.getElementById("sbTeam").textContent = ov.player_team_name;
  document.getElementById("sbTeam").style.color = ov.player_team_color;
  document.getElementById("sbSeason").textContent = String(ov.season);
  document.getElementById("sbBalance").textContent = formatMoney(ov.player_balance);
  document.getElementById("sbMidStatus").textContent = ov.has_mid_session ? T("sb_save_mid_yes") : T("sb_save_mid_no");
  document.getElementById("sbMidStatus").style.color = ov.has_mid_session ? "#34d399" : "#93c5fd";
  document.getElementById("sbWeekend").textContent = ov.weekend
    ? `${ov.weekend.track_name} (${isEn() ? (ov.weekend.stage_en || ov.weekend.stage_zh) : ov.weekend.stage_zh})`
    : ov.next_race
      ? T("sb_save_next", { trk: ov.next_race.track_name })
      : "--";
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    const tab = btn.dataset.tab;
    state.activeTab = tab;
    document.getElementById(`tab-${tab}`).classList.add("active");
    syncSaveBarVisibility();
    refreshTab(tab);
  });
});

async function refreshTab(tab) {
  if (tab === "live-memory") {
    await pollLiveState(true);
    return;
  }
  if (tab === "ai-director") {
    await pollLiveState(true);
    await loadAiStatus(true);
    return;
  }
  if (!state.overview) return;
  try {
    if (tab === "race-control" || tab === "cars-telemetry") {
      await loadRaceState();
    } else if (tab === "qualifying") {
      await loadQualifyingMeta();
    } else if (tab === "career") {
      await loadCareer();
    } else if (tab === "backups") {
      await loadBackups();
    } else if (tab === "sql") {
      await loadSqlTables();
    }
  } catch (e) {
    toast(e.message, "err");
  }
}

async function refreshAll() {
  syncSaveBarVisibility();
  await loadSavesList().catch(() => {});
  await loadStatus().catch(() => {});
  await pollLiveState(true);
  await loadAiStatus(true).catch(() => {});
  if (state.overview && !isLiveModeTab(state.activeTab)) {
    await refreshTab(state.activeTab);
  }
}

// ---------------- Saves & Status ----------------
async function loadSavesList() {
  const res = await apiGet("/api/saves");
  const sel = document.getElementById("saveSelect");
  sel.innerHTML = "";
  if (!res.saves.length) {
    sel.innerHTML = `<option value="">未在默认目录找到存档，请点击右侧浏览</option>`;
    return;
  }
  for (const s of res.saves) {
    const opt = document.createElement("option");
    opt.value = s.path;
    opt.textContent = `${s.name}  (${s.mtime_str})`;
    if (res.active_path && s.path.toLowerCase() === res.active_path.toLowerCase()) {
      opt.selected = true;
    }
    sel.appendChild(opt);
  }
}

async function loadStatus() {
  const res = await apiGet("/api/status");
  if (!res.loaded || !res.overview) {
    state.overview = null;
    updateHeaderAndSidebar();
    return;
  }
  const ov = res.overview;
  state.overview = ov;
  document.getElementById("dirtyDot").classList.toggle("show", !!ov.dirty);
  document.getElementById("externalBanner").classList.toggle("hidden", !ov.external_update || state.activeTab === "live-memory");
  updateHeaderAndSidebar();
}

// Auto-poll external file changes gently (paused when browser tab is hidden or on live tabs)
setInterval(async () => {
  if (document.hidden || isLiveModeTab(state.activeTab)) return;
  try {
    const res = await apiGet("/api/status");
    if (res.loaded && res.overview) {
      document.getElementById("externalBanner").classList.toggle(
        "hidden",
        !res.overview.external_update || isLiveModeTab(state.activeTab)
      );
      document.getElementById("dirtyDot").classList.toggle("show", !!res.overview.dirty);
    }
  } catch (_) {}
}, 5000);

document.getElementById("saveSelect").addEventListener("change", async (e) => {
  if (!e.target.value) return;
  try {
    const res = await apiPost("/api/open", { path: e.target.value });
    toast(res.message || "存档已加载");
    await loadStatus();
    await refreshTab(state.activeTab);
  } catch (err) {
    toast(err.message, "err");
  }
});

document.getElementById("btnBrowse").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/browse_save");
    if (res.selected) {
      toast(`已打开：${res.overview.save_name}`);
      await refreshAll();
    }
  } catch (err) {
    toast(err.message, "err");
  }
});

async function doReload() {
  try {
    const res = await apiPost("/api/reload");
    toast(res.message);
    await refreshAll();
  } catch (err) {
    toast(err.message, "err");
  }
}
document.getElementById("btnReload").addEventListener("click", doReload);
document.getElementById("btnBannerReload").addEventListener("click", doReload);

document.getElementById("btnCommit").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/commit", { backup: true });
    toast(res.message, "ok");
    await loadStatus();
    if (state.activeTab === "backups") await loadBackups();
  } catch (err) {
    toast(err.message, "err");
  }
});

document.getElementById("btnLangToggle")?.addEventListener("click", async () => {
  if (!window.I18N) return;
  const next = window.I18N.isEn() ? "zh" : "en";
  await window.I18N.setLang(next);
});

window.onLangChanged = function () {
  updateHeaderAndSidebar();
  if (state.liveData) {
    renderLiveState(state.liveData);
  }
  if (state.activeTab !== "live-memory" && state.overview) {
    refreshTab(state.activeTab).catch(() => {});
  }
};

document.getElementById("btnShowOverlay").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/overlay/show", {});
    toast(res.message, "ok");
  } catch (err) {
    toast(err.message, "err");
  }
});

document.getElementById("btnShutdown").addEventListener("click", async () => {
  try {
    await apiPost("/api/shutdown", {});
    toast(T("shutdown_ok"), "ok");
    setTimeout(() => window.close(), 350);
  } catch (_) {
    window.close();
  }
});

// ---------------- TAB 1 & 2: RACE CONTROL, CRASH, FUEL, TYRES ----------------
async function loadRaceState() {
  const res = await apiGet("/api/race");
  const d = res.data;
  state.race = d;

  const hasMid = !!d.has_mid_session;
  document.getElementById("midSessionWarn1").classList.toggle("hidden", hasMid);
  document.getElementById("liveCarsEmpty").classList.toggle("hidden", hasMid);
  document.getElementById("liveCarsWrap").classList.toggle("hidden", !hasMid);

  // Status strip
  const wk = state.overview?.weekend;
  document.getElementById("rcStageLap").textContent = wk
    ? `${wk.stage_zh} · 第 ${wk.current_lap}/${wk.lap_count} 圈`
    : hasMid ? "比赛中途" : "非比赛中途";
  document.getElementById("rcSimTime").textContent = hasMid ? `${d.sim_time.toFixed(1)} s` : "--";
  document.getElementById("rcScState").textContent = d.safety_car_state_zh || "无安全车";

  const ft = document.getElementById("rcFlagTags");
  if (!d.active_flags.length) {
    ft.innerHTML = `<span class="badge badge-green">绿旗正常</span>`;
  } else {
    ft.innerHTML = d.active_flags
      .map((f) => {
        const cls = f.bit === 256 ? "badge-red" : (f.bit === 1 || f.bit === 2 || f.bit === 4 || f.bit === 64) ? "badge-amber" : "badge-blue";
        return `<span class="badge ${cls}">${esc(f.label)}</span>`;
      })
      .join("");
  }

  // Populate driver dropdowns
  const carList = hasMid ? d.cars : d.pre_configs;
  for (const selId of ["rcTargetCar", "crashTargetCar"]) {
    const sel = document.getElementById(selId);
    const prev = sel.value;
    sel.innerHTML = "";
    for (const c of carList) {
      const opt = document.createElement("option");
      opt.value = c.car_index;
      const posTxt = hasMid ? `P${c.race_position} ` : "";
      const me = c.is_player ? " ★本队" : "";
      opt.textContent = `${posTxt}${c.driver_name} (${c.driver_code}) · ${c.team_name}${me}`;
      sel.appendChild(opt);
    }
    if (prev && [...sel.options].some((o) => o.value === prev)) sel.value = prev;
  }

  // Active RC incidents list
  const incEl = document.getElementById("rcIncidentsList");
  if (d.race_control_incidents.length) {
    incEl.innerHTML = `<div class="muted mt-8">当前赛会事故队列 (${d.race_control_incidents.length}):</div>` +
      d.race_control_incidents.map((i) =>
        `<div class="incident-chip"><span>${esc(i.driver_name)} · 严重度: ${esc(i.severity_zh)}</span><span class="badge badge-amber">${esc(i.response_zh)}</span></div>`
      ).join("");
  } else {
    incEl.innerHTML = "";
  }

  // Live weather inputs
  if (d.latest_weather) {
    document.getElementById("liveWeatherState").value = String(d.latest_weather.WeatherState || 1);
    document.getElementById("liveRain").value = Number(d.latest_weather.Rain || 0).toFixed(2);
    document.getElementById("liveWater").value = Number(d.latest_weather.WaterOnTrack || 0).toFixed(1);
    document.getElementById("liveTrackTemp").value = Number(d.latest_weather.TrackTemperature || 32).toFixed(1);
  }

  // Live cars table
  const tbody = document.getElementById("liveCarsTbody");
  tbody.innerHTML = "";
  for (const c of d.cars) {
    const tr = document.createElement("tr");
    if (c.is_player) tr.className = "player-row";
    let statusHtml = `<span class="badge badge-green">${esc(c.race_complete_zh)}</span>`;
    if (c.race_complete_state === 3) {
      statusHtml = `<span class="badge badge-red">DNF 退赛</span>`;
    } else if (c.wanted_incident > 0) {
      statusHtml = `<span class="badge badge-red">待触发: ${esc(c.wanted_incident_zh)}</span>`;
    } else if (c.faults && c.faults.length) {
      statusHtml = `<span class="badge badge-amber">故障: ${esc(c.faults[0].fault_zh)}</span>`;
    }

    const compLetter = (c.tyre_compound || "S")[0].toUpperCase();
    tr.innerHTML = `
      <td><strong>P${c.race_position}</strong></td>
      <td>
        <div class="drv-cell">
          <span class="team-stripe" style="background:${esc(c.team_color)}"></span>
          <div>
            <div class="drv-name">${esc(c.driver_name)} ${c.is_player ? "⭐" : ""}</div>
            <div class="drv-sub">${esc(c.driver_code)} · ${esc(c.team_name)}</div>
          </div>
        </div>
      </td>
      <td>${statusHtml}</td>
      <td>
        <div class="inline-ctrl">
          <input type="number" step="0.5" min="0" max="115" class="text-input text-input-sm" id="fuel_${c.car_index}" value="${c.fuel}" />
          <button class="btn btn-sm btn-ghost" title="110kg满油" onclick="quickCarSet(${c.car_index}, {fuel:110})">满</button>
          <button class="btn btn-sm btn-ghost" title="0.5kg亏油" onclick="quickCarSet(${c.car_index}, {fuel:0.5})">空</button>
        </div>
      </td>
      <td>
        <div class="wear-bar-wrap">
          <span class="tyre-pill" style="background:${esc(c.tyre_compound_color)}" title="${esc(c.tyre_compound_zh)}">${compLetter}</span>
          <div class="wear-bar"><div class="wear-fill" style="width:${Math.max(0, Math.min(100, c.tyre_pct))}%;background:${wearColor(c.tyre_pct)}"></div></div>
          <input type="number" step="1" min="0" max="100" class="text-input text-input-sm" id="tyre_${c.car_index}" value="${c.tyre_pct}" />
          <button class="btn btn-sm btn-ghost" title="100%新胎" onclick="quickCarSet(${c.car_index}, {tyre_pct:100, tyre_temp:95})">新</button>
          <button class="btn btn-sm btn-ghost" title="5%爆胎预警" onclick="quickCarSet(${c.car_index}, {tyre_pct:5, tyre_temp:135})">废</button>
        </div>
      </td>
      <td><input type="number" step="1" min="20" max="160" class="text-input text-input-sm" id="temp_${c.car_index}" value="${c.tyre_temp}" /></td>
      <td><input type="number" step="5" min="0" max="100" class="text-input text-input-sm" id="ers_${c.car_index}" value="${c.ers_pct}" /></td>
      <td><input type="number" step="5" min="0" max="120" class="text-input text-input-sm" id="pen_${c.car_index}" value="${c.time_penalty}" /></td>
      <td>
        <div class="inline-ctrl">
          <button class="btn btn-sm btn-primary" onclick="saveCarRow(${c.car_index})">应用</button>
          <button class="btn btn-sm btn-ghost" onclick="openCarModal(${c.car_index})">精调</button>
          <button class="btn btn-sm btn-red" title="立即强制撞车" onclick="quickCrash(${c.car_index})">💥</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  }

  // Pre-session configs table
  const preBody = document.getElementById("preConfigTbody");
  preBody.innerHTML = "";
  for (const p of d.pre_configs) {
    const tr = document.createElement("tr");
    if (p.is_player) tr.className = "player-row";
    const idKey = `${p.config_team_id}_${p.config_loadout_id}`;
    tr.innerHTML = `
      <td>
        <div class="drv-cell">
          <span class="team-stripe" style="background:${esc(p.team_color)}"></span>
          <div>
            <div class="drv-name">${esc(p.driver_name)} ${p.is_player ? "⭐" : ""}</div>
            <div class="drv-sub">${esc(p.driver_code)} · ${esc(p.team_name)}</div>
          </div>
        </div>
      </td>
      <td><input type="number" step="0.5" min="1" max="115" class="text-input text-input-sm" id="pfuel_${idKey}" value="${p.fuel_load}" /></td>
      <td><input type="number" step="1" min="0" max="100" class="text-input text-input-sm" id="pconf_${idKey}" value="${p.confidence}" /></td>
      <td>
        <select class="select-input" style="width:110px;padding:4px 6px;" id="ptyre_${idKey}">
          <option value="0" ${p.tyre_type === 0 ? "selected" : ""}>硬胎 (H)</option>
          <option value="1" ${p.tyre_type === 1 ? "selected" : ""}>中性胎 (M)</option>
          <option value="2" ${p.tyre_type === 2 ? "selected" : ""}>软胎 (S)</option>
          <option value="3" ${p.tyre_type === 3 ? "selected" : ""}>半雨胎 (I)</option>
          <option value="4" ${p.tyre_type === 4 ? "selected" : ""}>全雨胎 (W)</option>
        </select>
      </td>
      <td>${p.acclimatisation}%</td>
      <td><button class="btn btn-sm btn-primary" onclick="savePreConfig(${p.config_team_id}, ${p.config_loadout_id})">应用</button></td>
    `;
    preBody.appendChild(tr);
  }
}

window.triggerRaceControl = async function (action) {
  try {
    const carIdx = document.getElementById("rcTargetCar").value;
    const res = await apiPost("/api/race/control", {
      action,
      car_index: carIdx !== "" ? Number(carIdx) : null,
      sc_immediate: document.getElementById("rcScImmediate").checked,
      duration_sec: Number(document.getElementById("rcDuration").value || 120),
      red_flag_skip_sec: Number(document.getElementById("rcRedSkip").value || 600),
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
};

document.getElementById("btnForceCrash").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/race/incident", {
      car_index: Number(document.getElementById("crashTargetCar").value),
      incident_type: Number(document.getElementById("crashType").value),
      add_damage: document.getElementById("crashAddDamage").checked,
      immediate_dnf: document.getElementById("crashImmediateDnf").checked,
      trigger_sc_or_rf: document.getElementById("crashCascade").value,
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnClearCar").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/race/clear_car", {
      car_index: Number(document.getElementById("crashTargetCar").value),
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnInjectFault").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/race/fault", {
      car_index: Number(document.getElementById("crashTargetCar").value),
      fault_type: Number(document.getElementById("faultType").value),
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
});

window.applyBatch = async function (preset) {
  try {
    const res = await apiPost("/api/race/batch", { preset });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
};

window.setWeatherPreset = function (st, rain, water, ttemp) {
  document.getElementById("liveWeatherState").value = String(st);
  document.getElementById("liveRain").value = String(rain);
  document.getElementById("liveWater").value = String(water);
  document.getElementById("liveTrackTemp").value = String(ttemp);
};

document.getElementById("btnApplyLiveWeather").addEventListener("click", async () => {
  try {
    const ttemp = Number(document.getElementById("liveTrackTemp").value || 32);
    const res = await apiPost("/api/race/weather", {
      weather_state: Number(document.getElementById("liveWeatherState").value),
      rain: Number(document.getElementById("liveRain").value || 0),
      water_on_track: Number(document.getElementById("liveWater").value || 0),
      track_temp: ttemp,
      ambient_temp: Math.max(10, ttemp - 8),
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
});

window.quickCarSet = async function (carIdx, patch) {
  try {
    const res = await apiPost("/api/race/car", { car_index: carIdx, ...patch });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
};

window.saveCarRow = async function (carIdx) {
  try {
    const res = await apiPost("/api/race/car", {
      car_index: carIdx,
      fuel: Number(document.getElementById(`fuel_${carIdx}`).value),
      tyre_pct: Number(document.getElementById(`tyre_${carIdx}`).value),
      tyre_temp: Number(document.getElementById(`temp_${carIdx}`).value),
      ers_pct: Number(document.getElementById(`ers_${carIdx}`).value),
      time_penalty: Number(document.getElementById(`pen_${carIdx}`).value),
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
};

window.quickCrash = async function (carIdx) {
  try {
    const res = await apiPost("/api/race/incident", {
      car_index: carIdx,
      incident_type: 5,
      add_damage: true,
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
};

window.savePreConfig = async function (tid, lid) {
  const k = `${tid}_${lid}`;
  try {
    const res = await apiPost("/api/race/presession", {
      config_team_id: tid,
      config_loadout_id: lid,
      fuel_load: Number(document.getElementById(`pfuel_${k}`).value),
      confidence_pct: Number(document.getElementById(`pconf_${k}`).value),
      tyre_type: Number(document.getElementById(`ptyre_${k}`).value),
    });
    toast(res.message);
    await loadStatus();
    await loadRaceState();
  } catch (e) {
    toast(e.message, "err");
  }
};

// Car Detail Modal
(function initDamageSelects() {
  const opts = [
    [0, "0 - 完好"],
    [1, "1 - 轻损"],
    [2, "2 - 重损"],
    [3, "3 - 损毁"],
  ];
  document.querySelectorAll(".dmg-sel").forEach((sel) => {
    sel.innerHTML = opts.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
  });
})();

window.openCarModal = function (carIdx, mode = "save") {
  state.carModalMode = mode;
  const list = mode === "live" ? (state.liveData?.session?.cars || []) : (state.race?.cars || []);
  const c = list.find((x) => x.car_index === carIdx);
  if (!c) return;
  document.getElementById("cmCarIndex").value = String(carIdx);
  const tag = mode === "live" ? T("modal_live_tag") : T("modal_save_tag");
  const tname = (isEn() ? c.team_name_en : c.team_name) || c.team_name;
  document.getElementById("carModalTitle").textContent = `${tag} · ${c.driver_name} (${tname})`;
  document.getElementById("cmFuel").value = c.fuel;
  document.getElementById("cmErs").value = c.ers_pct;
  document.getElementById("cmFl").value = c.tyre_fl;
  document.getElementById("cmFr").value = c.tyre_fr;
  document.getElementById("cmRl").value = c.tyre_rl;
  document.getElementById("cmRr").value = c.tyre_rr;
  document.getElementById("cmTemp").value = c.tyre_temp;
  document.getElementById("cmDmgFW").value = c.damage.front_wing;
  document.getElementById("cmDmgRW").value = c.damage.rear_wing;
  document.getElementById("cmDmgBody").value = c.damage.body;
  document.getElementById("cmDmgSP").value = c.damage.sidepods;
  document.getElementById("cmDmgFloor").value = c.damage.floor;
  document.getElementById("cmDmgSusp").value = c.damage.suspension;
  document.getElementById("cmPenalty").value = c.time_penalty ?? 0;
  document.getElementById("cmPos").value = c.race_position;
  document.getElementById("cmPenalty").disabled = mode === "live";
  document.getElementById("cmPos").disabled = mode === "live";
  document.getElementById("carModal").classList.remove("hidden");
};

window.closeCarModal = function () {
  document.getElementById("carModal").classList.add("hidden");
};

document.getElementById("cmSaveBtn").addEventListener("click", async () => {
  const ci = Number(document.getElementById("cmCarIndex").value);
  const dmg = {
    front_wing: Number(document.getElementById("cmDmgFW").value),
    rear_wing: Number(document.getElementById("cmDmgRW").value),
    body: Number(document.getElementById("cmDmgBody").value),
    sidepods: Number(document.getElementById("cmDmgSP").value),
    floor: Number(document.getElementById("cmDmgFloor").value),
    suspension: Number(document.getElementById("cmDmgSusp").value),
  };
  try {
    if (state.carModalMode === "live") {
      const res = await apiPost("/api/live/car", {
        car_index: ci,
        fuel: Number(document.getElementById("cmFuel").value),
        ers_pct: Number(document.getElementById("cmErs").value),
        tyre_fl: Number(document.getElementById("cmFl").value),
        tyre_fr: Number(document.getElementById("cmFr").value),
        tyre_rl: Number(document.getElementById("cmRl").value),
        tyre_rr: Number(document.getElementById("cmRr").value),
        tyre_temp: Number(document.getElementById("cmTemp").value),
        damage: dmg,
      });
      toast(res.message);
      closeCarModal();
      await pollLiveState(false);
    } else {
      const res = await apiPost("/api/race/car", {
        car_index: ci,
        fuel: Number(document.getElementById("cmFuel").value),
        ers_pct: Number(document.getElementById("cmErs").value),
        tyre_fl: Number(document.getElementById("cmFl").value),
        tyre_fr: Number(document.getElementById("cmFr").value),
        tyre_rl: Number(document.getElementById("cmRl").value),
        tyre_rr: Number(document.getElementById("cmRr").value),
        tyre_temp: Number(document.getElementById("cmTemp").value),
        time_penalty: Number(document.getElementById("cmPenalty").value),
        race_position: Number(document.getElementById("cmPos").value),
        damage: dmg,
      });
      toast(res.message);
      closeCarModal();
      await loadStatus();
      await loadRaceState();
    }
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("cmQuickCrash").addEventListener("click", async () => {
  const ci = Number(document.getElementById("cmCarIndex").value);
  if (state.carModalMode === "live") {
    await liveQuickIncident(ci, "crash_dnf");
  } else {
    await quickCrash(ci);
  }
  closeCarModal();
});

document.getElementById("cmQuickRepair").addEventListener("click", async () => {
  const ci = Number(document.getElementById("cmCarIndex").value);
  try {
    if (state.carModalMode === "live") {
      await liveQuickRepair(ci);
      closeCarModal();
    } else {
      const res = await apiPost("/api/race/clear_car", { car_index: ci });
      toast(res.message);
      closeCarModal();
      await loadStatus();
      await loadRaceState();
    }
  } catch (e) {
    toast(e.message, "err");
  }
});

// ---------------- TAB 3: QUALIFYING RESULTS & GRID ----------------
async function loadQualifyingMeta() {
  const res = await apiGet("/api/qualifying/meta");
  const d = res.data;
  state.qualiMeta = d;

  const raceSel = document.getElementById("qualiRaceSelect");
  const prevRace = raceSel.value;
  raceSel.innerHTML = "";
  const curSeasonRaces = d.races.filter((r) => r.season_id === d.current_season);
  const racesToShow = curSeasonRaces.length ? curSeasonRaces : d.races;

  let defaultRaceId = "";
  for (const r of racesToShow) {
    const opt = document.createElement("option");
    opt.value = r.race_id;
    const tag = r.has_quali_results ? "✅有排位成绩" : "未开始";
    opt.textContent = `${r.season_id} · ${r.track_name} [${tag}]`;
    raceSel.appendChild(opt);
    if (r.has_quali_results) defaultRaceId = String(r.race_id);
  }
  if (prevRace && [...raceSel.options].some((o) => o.value === prevRace)) {
    raceSel.value = prevRace;
  } else if (defaultRaceId) {
    raceSel.value = defaultRaceId;
  }

  // Pole & penalty driver selectors
  const poleSel = document.getElementById("poleDriverSelect");
  const penDrvSel = document.getElementById("penDriverSelect");
  poleSel.innerHTML = "";
  penDrvSel.innerHTML = "";
  for (const drv of d.drivers) {
    const label = `${drv.name} (${drv.code}) · ${drv.team_name}${drv.is_player ? " ★" : ""}`;
    const o1 = document.createElement("option");
    o1.value = drv.staff_id;
    o1.textContent = label;
    poleSel.appendChild(o1);

    const o2 = document.createElement("option");
    o2.value = `${drv.team_id}:${drv.parts_loadout_id}`;
    o2.textContent = label;
    penDrvSel.appendChild(o2);
  }

  const penReasonSel = document.getElementById("penReasonSelect");
  penReasonSel.innerHTML = d.penalty_types.map((p) => `<option value="${p.value}">${esc(p.label)}</option>`).join("");

  // Penalties list
  const penList = document.getElementById("penaltiesList");
  if (!d.grid_penalties.length) {
    penList.innerHTML = `<div class="muted">当前无待执行的发车罚退。</div>`;
  } else {
    penList.innerHTML = d.grid_penalties
      .map((p) => `
        <div class="incident-chip">
          <span><strong>${esc(p.driver_name)}</strong> (${esc(p.team_name)}) · ${esc(p.reason_zh)} ${p.pit_lane_start ? "[维修区起步]" : ""}</span>
          <button class="btn btn-sm btn-ghost" onclick="deletePenalty(${p.penalty_id})">移除</button>
        </div>
      `)
      .join("");
  }

  // Mid-session live laps
  const hasLaps = d.mid_session_laps && d.mid_session_laps.length > 0;
  document.getElementById("midLapsEmpty").classList.toggle("hidden", hasLaps);
  document.getElementById("midLapsWrap").classList.toggle("hidden", !hasLaps);
  const mlBody = document.getElementById("midLapsTbody");
  mlBody.innerHTML = "";
  for (const l of d.mid_session_laps || []) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>P${l.pos}</strong></td>
      <td>${esc(l.driver_name)} (${esc(l.driver_code)})</td>
      <td><input type="text" class="text-input" style="width:110px;padding:4px 7px;" id="mlap_${l.car_index}" value="${esc(l.best_lap_str)}" /></td>
      <td><button class="btn btn-sm btn-primary" onclick="saveMidLap(${l.car_index})">改圈速</button></td>
    `;
    mlBody.appendChild(tr);
  }

  await loadQualifyingTable();
}

async function loadQualifyingTable() {
  const raceId = document.getElementById("qualiRaceSelect").value;
  if (!raceId) return;
  const stage = document.getElementById("qualiStageSelect").value;
  const sprint = document.getElementById("qualiSprintSelect").value;
  const res = await apiGet(`/api/qualifying/results?race_id=${raceId}&stage=${stage}&sprint_shootout=${sprint}`);
  state.qualiEntries = res.data.entries || [];
  renderQualiTable();
}

function renderQualiTable() {
  const entries = state.qualiEntries;
  document.getElementById("qualiEmpty").classList.toggle("hidden", entries.length > 0);
  document.getElementById("qualiTableWrap").classList.toggle("hidden", entries.length === 0);
  const tbody = document.getElementById("qualiTbody");
  tbody.innerHTML = "";
  entries.forEach((e, idx) => {
    const tr = document.createElement("tr");
    if (e.is_player) tr.className = "player-row";
    tr.innerHTML = `
      <td><strong>P${idx + 1}</strong></td>
      <td>
        <div class="inline-ctrl">
          <button class="btn btn-sm btn-ghost" onclick="moveQualiRow(${idx}, -1)" ${idx === 0 ? "disabled" : ""}>↑</button>
          <button class="btn btn-sm btn-ghost" onclick="moveQualiRow(${idx}, 1)" ${idx === entries.length - 1 ? "disabled" : ""}>↓</button>
          <button class="btn btn-sm btn-amber" onclick="moveQualiTop(${idx})" ${idx === 0 ? "disabled" : ""}>P1</button>
        </div>
      </td>
      <td>
        <div class="drv-cell">
          <span class="team-stripe" style="background:${esc(e.team_color)}"></span>
          <div>
            <div class="drv-name">${esc(e.driver_name)} ${e.is_player ? "⭐" : ""}</div>
            <div class="drv-sub">${esc(e.driver_code)} · ${esc(e.team_name)}</div>
          </div>
        </div>
      </td>
      <td><input type="text" class="text-input" style="width:120px;padding:4px 8px;" value="${esc(e.fastest_lap_str)}" onchange="updateQualiField(${idx}, 'fastest_lap_str', this.value)" /></td>
      <td><input type="checkbox" ${e.dnf ? "checked" : ""} onchange="updateQualiField(${idx}, 'dnf', this.checked ? 1 : 0)" /></td>
      <td><input type="number" min="0" max="20" class="text-input text-input-sm" value="${e.grid_penalty}" onchange="updateQualiField(${idx}, 'grid_penalty', Number(this.value))" /></td>
    `;
    tbody.appendChild(tr);
  });
}

window.moveQualiRow = function (idx, delta) {
  const target = idx + delta;
  if (target < 0 || target >= state.qualiEntries.length) return;
  const tmp = state.qualiEntries[idx];
  state.qualiEntries[idx] = state.qualiEntries[target];
  state.qualiEntries[target] = tmp;
  renderQualiTable();
};

window.moveQualiTop = function (idx) {
  if (idx <= 0) return;
  const [item] = state.qualiEntries.splice(idx, 1);
  state.qualiEntries.unshift(item);
  renderQualiTable();
};

window.updateQualiField = function (idx, field, val) {
  state.qualiEntries[idx][field] = val;
};

["qualiRaceSelect", "qualiSprintSelect", "qualiStageSelect"].forEach((id) => {
  document.getElementById(id).addEventListener("change", loadQualifyingTable);
});

document.getElementById("btnSaveQuali").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/qualifying/results", {
      race_id: Number(document.getElementById("qualiRaceSelect").value),
      stage: Number(document.getElementById("qualiStageSelect").value),
      sprint_shootout: Number(document.getElementById("qualiSprintSelect").value),
      entries: state.qualiEntries,
    });
    toast(res.message);
    await loadStatus();
    await loadQualifyingTable();
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnSetPole").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/qualifying/pole", {
      race_id: Number(document.getElementById("qualiRaceSelect").value),
      driver_id: Number(document.getElementById("poleDriverSelect").value),
      sprint_shootout: Number(document.getElementById("qualiSprintSelect").value),
    });
    toast(res.message);
    await loadStatus();
    await loadQualifyingTable();
  } catch (e) {
    toast(e.message, "err");
  }
});

window.saveMidLap = async function (carIdx) {
  try {
    const lapStr = document.getElementById(`mlap_${carIdx}`).value;
    const res = await apiPost("/api/qualifying/mid_lap", { car_index: carIdx, lap_time_str: lapStr });
    toast(res.message);
    await loadStatus();
    await loadQualifyingMeta();
  } catch (e) {
    toast(e.message, "err");
  }
};

document.getElementById("btnAddPenalty").addEventListener("click", async () => {
  try {
    const [tid, cid] = document.getElementById("penDriverSelect").value.split(":").map(Number);
    const res = await apiPost("/api/qualifying/penalty/add", {
      team_id: tid,
      car_id: cid,
      reason: Number(document.getElementById("penReasonSelect").value),
      pit_lane_start: document.getElementById("penPitLane").checked,
      serve_in_sprint: document.getElementById("penSprint").checked,
    });
    toast(res.message);
    await loadStatus();
    await loadQualifyingMeta();
  } catch (e) {
    toast(e.message, "err");
  }
});

window.deletePenalty = async function (pid) {
  try {
    const res = await apiPost("/api/qualifying/penalty/delete", { penalty_id: pid });
    toast(res.message);
    await loadStatus();
    await loadQualifyingMeta();
  } catch (e) {
    toast(e.message, "err");
  }
};

document.getElementById("btnClearAllPenalties").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/qualifying/penalty/delete", {});
    toast(res.message);
    await loadStatus();
    await loadQualifyingMeta();
  } catch (e) {
    toast(e.message, "err");
  }
});

// ---------------- TAB 4: CAREER EXTRAS ----------------
async function loadCareer() {
  const res = await apiGet("/api/career");
  const d = res.data;
  state.career = d;

  // Teams Balance
  const tb = document.getElementById("teamsBalanceTbody");
  tb.innerHTML = "";
  for (const t of d.teams) {
    const tr = document.createElement("tr");
    if (t.is_player) tr.className = "player-row";
    tr.innerHTML = `
      <td>
        <div class="drv-cell">
          <span class="team-stripe" style="background:${esc(t.color)}"></span>
          <strong>${esc(t.name)} ${t.is_player ? "⭐" : ""}</strong>
        </div>
      </td>
      <td><input type="number" step="1000000" class="text-input" style="width:155px;padding:4px 8px;" id="bal_${t.team_id}" value="${t.balance}" /></td>
      <td>
        <div class="inline-ctrl">
          <button class="btn btn-sm btn-primary" onclick="saveBalance(${t.team_id})">修改</button>
          <button class="btn btn-sm btn-green" onclick="addBalance(${t.team_id}, 50000000)">+50M</button>
          <button class="btn btn-sm btn-amber" onclick="addBalance(${t.team_id}, 100000000)">+100M</button>
        </div>
      </td>
    `;
    tb.appendChild(tr);
  }

  // Player parts
  const pb = document.getElementById("playerPartsTbody");
  pb.innerHTML = "";
  for (const p of d.player_parts) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>赛车 #${p.loadout_id}</td>
      <td>${esc(p.part_name)}</td>
      <td>
        <div class="wear-bar-wrap">
          <div class="wear-bar"><div class="wear-fill" style="width:${p.condition_pct}%;background:${wearColor(p.condition_pct)}"></div></div>
          <span>${p.condition_pct}%</span>
        </div>
      </td>
    `;
    pb.appendChild(tr);
  }

  // All Drivers Selector (F1 + F1 Affiliates + F2 + F3 + Free Agents, e.g. Kimi Antonelli!)
  populateDriverSelectors(true);
  renderSelectedDriverStats();

  // Calendar weather & SC chance
  const cb = document.getElementById("calendarTbody");
  cb.innerHTML = "";
  const wOpts = (cur) => d.weather_states.map((w) => `<option value="${w.value}" ${w.value === cur ? "selected" : ""}>${esc(w.zh)}</option>`).join("");
  const stNames = { 0: "未开始", 1: "进行中", 2: "已完赛" };
  for (const r of d.calendar) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${esc(r.track_name)}</strong> (${r.laps}圈)</td>
      <td><span class="badge ${r.state === 2 ? "badge-blue" : r.state === 1 ? "badge-amber" : "badge-green"}">${stNames[r.state] || r.state}</span></td>
      <td><select class="select-input" style="padding:4px 6px;" id="wp_${r.race_id}">${wOpts(r.weather_practice)}</select></td>
      <td><select class="select-input" style="padding:4px 6px;" id="wq_${r.race_id}">${wOpts(r.weather_quali)}</select></td>
      <td><select class="select-input" style="padding:4px 6px;" id="wr_${r.race_id}">${wOpts(r.weather_race)}</select></td>
      <td><input type="number" step="1" min="5" max="50" class="text-input text-input-sm" id="wt_${r.race_id}" value="${r.temp_race}" /></td>
      <td><input type="number" step="5" min="0" max="100" class="text-input text-input-sm" id="wsc_${r.race_id}" value="${r.sc_chance}" /></td>
      <td><button class="btn btn-sm btn-primary" onclick="saveRaceWeather(${r.race_id}, ${r.track_id})">应用</button></td>
    `;
    cb.appendChild(tr);
  }
}

function getCareerDriverPool() {
  return state.career?.all_drivers || state.career?.drivers || [];
}

function driverOptionLabel(drv) {
  const en = isEn();
  const team = (en ? drv.team_name_en : drv.team_name) || drv.team_name || "";
  const ser = drv.series ? `[${drv.series}] ` : "";
  return `${ser}${drv.name} (${drv.code}) · ${team} · ${T("drv_ovr_fmt", { ovr: drv.overall })}${drv.is_player ? " ⭐" : ""}`;
}

function matchesDriverQuery(drv, query, seriesFilter = "ALL") {
  if (seriesFilter && seriesFilter !== "ALL" && drv.series !== seriesFilter) return false;
  if (!query) return true;
  const q = query.toLowerCase();
  const hay = `${drv.name} ${drv.code} ${drv.team_name || ""} ${drv.team_name_en || ""} ${drv.series || ""}`.toLowerCase();
  return hay.includes(q);
}

function populateDriverSelectors(preserveSelected = true) {
  const pool = getCareerDriverPool();
  // 1. Target driver selector
  const ds = document.getElementById("statDriverSelect");
  const prevTgt = preserveSelected ? ds.value : "";
  const qTgt = (document.getElementById("statDriverSearch")?.value || "").trim();
  const serTgt = document.getElementById("statDriverSeries")?.value || "ALL";
  const tgtList = pool.filter((drv) => matchesDriverQuery(drv, qTgt, serTgt));
  ds.innerHTML = "";
  if (!tgtList.length) {
    ds.innerHTML = `<option value="">${esc(T("drv_no_match"))}</option>`;
  } else {
    for (const drv of tgtList) {
      const o = document.createElement("option");
      o.value = drv.staff_id;
      o.textContent = driverOptionLabel(drv);
      ds.appendChild(o);
    }
    if (prevTgt && [...ds.options].some((o) => o.value === prevTgt)) {
      ds.value = prevTgt;
    }
  }

  // 2. Source driver selector (for Copy From Another Driver)
  const srcSel = document.getElementById("copySrcSelect");
  if (srcSel) {
    const prevSrc = preserveSelected ? srcSel.value : "";
    const qSrc = (document.getElementById("copySrcSearch")?.value || "").trim();
    const srcList = pool.filter((drv) => matchesDriverQuery(drv, qSrc, "ALL"));
    srcSel.innerHTML = "";
    if (!srcList.length) {
      srcSel.innerHTML = `<option value="">${esc(T("drv_no_match"))}</option>`;
    } else {
      for (const drv of srcList) {
        const o = document.createElement("option");
        o.value = drv.staff_id;
        o.textContent = driverOptionLabel(drv);
        srcSel.appendChild(o);
      }
      if (prevSrc && [...srcSel.options].some((o) => o.value === prevSrc)) {
        srcSel.value = prevSrc;
      } else if (!qSrc) {
        // Default source to Max Verstappen (or highest OVR driver) for quick cloning
        const maxV = srcList.find((x) => x.name.toLowerCase().includes("verstappen"));
        if (maxV) srcSel.value = String(maxV.staff_id);
      }
    }
  }
}

function updateLiveDriverOvrBadge() {
  const ranges = [...document.querySelectorAll(".stat-range")];
  if (!ranges.length) return;
  const avg = ranges.reduce((acc, el) => acc + Number(el.value || 0), 0) / ranges.length;
  const b = document.getElementById("drvLiveOvr");
  if (b) b.textContent = `OVR ${avg.toFixed(1)}`;
}

function renderSelectedDriverStats() {
  const sid = Number(document.getElementById("statDriverSelect").value);
  const drv = getCareerDriverPool().find((x) => x.staff_id === sid);
  if (!drv) return;
  const grid = document.getElementById("driverStatsGrid");
  grid.innerHTML = state.career.driver_stat_defs
    .map((def) => {
      const v = drv.stats[String(def.id)] ?? 75;
      return `
        <div class="stat-card">
          <div class="stat-head">
            <span>${esc(def.zh)} (${esc(def.en)})</span>
            <strong id="sv_${def.id}">${v}</strong>
          </div>
          <input type="range" min="1" max="100" value="${v}" class="stat-range" data-stat-id="${def.id}"
                 oninput="document.getElementById('sv_${def.id}').textContent=this.value; updateLiveDriverOvrBadge();" />
        </div>
      `;
    })
    .join("");
  document.getElementById("drvImprovability").value = drv.improvability ?? 50;
  document.getElementById("drvAggression").value = drv.aggression ?? 50;
  document.getElementById("drvMarketability").value = drv.marketability ?? 50;
  document.getElementById("drvUnspentXp").value = drv.unspent_xp ?? 0;
  document.getElementById("drvMentality").value = String(drv.mentality_opinion ?? 2);
  document.getElementById("drvSuperLicense").checked = !!drv.has_super_license;
  updateLiveDriverOvrBadge();
}
window.updateLiveDriverOvrBadge = updateLiveDriverOvrBadge;

document.getElementById("statDriverSelect").addEventListener("change", renderSelectedDriverStats);
document.getElementById("statDriverSearch")?.addEventListener("input", () => {
  populateDriverSelectors(true);
  renderSelectedDriverStats();
});
document.getElementById("statDriverSeries")?.addEventListener("change", () => {
  populateDriverSelectors(true);
  renderSelectedDriverStats();
});
document.getElementById("copySrcSearch")?.addEventListener("input", () => {
  populateDriverSelectors(true);
});

document.getElementById("btnMaxDriverStats").addEventListener("click", () => {
  document.querySelectorAll(".stat-range").forEach((inp) => {
    inp.value = "99";
    document.getElementById(`sv_${inp.dataset.statId}`).textContent = "99";
  });
  document.getElementById("drvImprovability").value = "100";
  document.getElementById("drvMarketability").value = "99";
  document.getElementById("drvMentality").value = "0";
  document.getElementById("drvSuperLicense").checked = true;
  updateLiveDriverOvrBadge();
});

document.getElementById("btnSaveDriverStats").addEventListener("click", async () => {
  const sid = Number(document.getElementById("statDriverSelect").value);
  if (!sid) return;
  const stats = {};
  document.querySelectorAll(".stat-range").forEach((inp) => {
    stats[inp.dataset.statId] = Number(inp.value);
  });
  try {
    const res = await apiPost("/api/career/driver_stats", {
      staff_id: sid,
      stats,
      improvability: Number(document.getElementById("drvImprovability").value || 50),
      aggression: Number(document.getElementById("drvAggression").value || 50),
      marketability: Number(document.getElementById("drvMarketability").value || 50),
      has_super_license: !!document.getElementById("drvSuperLicense").checked,
      unspent_xp: Number(document.getElementById("drvUnspentXp").value || 0),
      mentality_opinion: Number(document.getElementById("drvMentality").value || 2),
    });
    toast(res.message);
    await loadStatus();
    await loadCareer();
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnCopyDriver")?.addEventListener("click", async () => {
  const srcId = Number(document.getElementById("copySrcSelect").value);
  const tgtId = Number(document.getElementById("statDriverSelect").value);
  if (!srcId || !tgtId) return;
  if (srcId === tgtId) {
    toast(T("drv_copy_same"), "warn");
    return;
  }
  try {
    const res = await apiPost("/api/career/driver_copy", {
      source_staff_id: srcId,
      target_staff_id: tgtId,
      copy_stats: !!document.getElementById("copyStatsChk").checked,
      copy_growth: !!document.getElementById("copyGrowthChk").checked,
      copy_mentality: !!document.getElementById("copyMentChk").checked,
      delta: Number(document.getElementById("copyDelta").value || 0),
    });
    toast(res.message);
    await loadStatus();
    await loadCareer();
  } catch (e) {
    toast(e.message, "err");
  }
});

window.applyDriverPreset = async function (preset) {
  const tgtId = Number(document.getElementById("statDriverSelect").value);
  if (!tgtId) return;
  try {
    const res = await apiPost("/api/career/driver_preset", { staff_id: tgtId, preset });
    toast(res.message);
    await loadStatus();
    await loadCareer();
  } catch (e) {
    toast(e.message, "err");
  }
};

window.saveBalance = async function (tid) {
  const bal = Number(document.getElementById(`bal_${tid}`).value);
  try {
    const res = await apiPost("/api/career/balance", { team_id: tid, balance: bal });
    toast(res.message);
    await loadStatus();
    await loadCareer();
  } catch (e) {
    toast(e.message, "err");
  }
};

window.addBalance = async function (tid, delta) {
  const cur = Number(document.getElementById(`bal_${tid}`).value || 0);
  document.getElementById(`bal_${tid}`).value = String(cur + delta);
  await saveBalance(tid);
};

document.getElementById("btnRepairPlayerParts").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/career/repair_parts", { team_id: state.overview.player_team_id, condition_pct: 100 });
    toast(res.message);
    await loadStatus();
    await loadCareer();
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnRepairAllParts").addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/career/repair_parts", { condition_pct: 100 });
    toast(res.message);
    await loadStatus();
    await loadCareer();
  } catch (e) {
    toast(e.message, "err");
  }
});

window.saveRaceWeather = async function (raceId, trackId) {
  try {
    const res = await apiPost("/api/career/race_weather", {
      race_id: raceId,
      track_id: trackId,
      weather_practice: Number(document.getElementById(`wp_${raceId}`).value),
      weather_quali: Number(document.getElementById(`wq_${raceId}`).value),
      weather_race: Number(document.getElementById(`wr_${raceId}`).value),
      temp_race: Number(document.getElementById(`wt_${raceId}`).value),
      sc_chance_pct: Number(document.getElementById(`wsc_${raceId}`).value),
    });
    toast(res.message);
    await loadStatus();
  } catch (e) {
    toast(e.message, "err");
  }
};

// ---------------- TAB 5: BACKUPS ----------------
async function loadBackups() {
  const res = await apiGet("/api/backups");
  document.getElementById("backupDirLabel").textContent = res.backup_dir;
  const tb = document.getElementById("backupsTbody");
  tb.innerHTML = "";
  if (!res.backups.length) {
    tb.innerHTML = `<tr><td colspan="4" class="muted" style="text-align:center;padding:18px;">暂无备份记录（首次写入修改时将自动创建备份）。</td></tr>`;
    return;
  }
  for (const b of res.backups) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><code>${esc(b.name)}</code></td>
      <td>${esc(b.mtime_str)}</td>
      <td>${(b.size / 1024 / 1024).toFixed(2)} MB</td>
      <td><button class="btn btn-sm btn-amber" onclick="restoreBackup(decodeURIComponent('${encodeURIComponent(b.path)}'))">⏪ 还原此备份</button></td>
    `;
    tb.appendChild(tr);
  }
}

document.getElementById("btnRefreshBackups").addEventListener("click", loadBackups);

window.restoreBackup = async function (path) {
  if (!confirm("确定用该备份覆盖当前加载的存档文件吗？（覆盖前会自动创建安全快照）")) return;
  try {
    const res = await apiPost("/api/backups/restore", { backup_path: path });
    toast(res.message);
    await refreshAll();
  } catch (e) {
    toast(e.message, "err");
  }
};

// ---------------- TAB 6: SQL CONSOLE ----------------
async function loadSqlTables() {
  const res = await apiGet("/api/sql/tables");
  state.sqlTables = res.tables;
  renderSqlTables("");
}

function renderSqlTables(filter) {
  const f = filter.toLowerCase();
  const list = document.getElementById("sqlTableList");
  list.innerHTML = state.sqlTables
    .filter((t) => !f || t.name.toLowerCase().includes(f))
    .map((t) => `<button class="sql-tbl-btn" onclick="previewTable('${esc(t.name)}')"><span>${esc(t.name)}</span><span class="muted">${t.rows}</span></button>`)
    .join("");
}

document.getElementById("sqlTableFilter").addEventListener("input", (e) => renderSqlTables(e.target.value));

window.previewTable = async function (name) {
  document.getElementById("sqlInput").value = `SELECT * FROM "${name}" LIMIT 50;`;
  await runSql();
};

async function runSql() {
  const sql = document.getElementById("sqlInput").value;
  try {
    const res = await apiPost("/api/sql/exec", { sql });
    const out = document.getElementById("sqlOutput");
    if (res.result.type === "exec") {
      out.innerHTML = `<div class="badge badge-green">${esc(res.result.message)}</div>`;
      await loadStatus();
    } else {
      const cols = res.result.columns;
      const rows = res.result.rows;
      if (!rows.length) {
        out.innerHTML = `<div class="muted">查询返回 0 行。</div>`;
        return;
      }
      out.innerHTML = `
        <div class="muted mb-8">返回 ${rows.length} 行</div>
        <table class="data-table">
          <thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
          <tbody>
            ${rows.map((r) => `<tr>${r.map((v) => `<td>${esc(v === null ? "NULL" : String(v).slice(0, 80))}</td>`).join("")}</tr>`).join("")}
          </tbody>
        </table>
      `;
    }
  } catch (e) {
    document.getElementById("sqlOutput").innerHTML = `<div class="badge badge-red">${esc(e.message)}</div>`;
  }
}

document.getElementById("btnRunSql").addEventListener("click", runSql);

// Boot
(async function boot() {
  if (window.I18N) {
    await window.I18N.init();
  }
  await refreshAll();
})().catch((e) => toast(e.message, "err"));

// =========================================================================
// TAB 0: REAL-TIME IN-GAME WIN32 MEMORY TRAINER CONTROLLER
// =========================================================================
function updateLiveTopPill(st) {
  const pill = document.getElementById("liveStatusPill");
  const pillTxt = document.getElementById("liveStatusPillText");
  const navTag = document.getElementById("navLiveTag");
  const bar = document.getElementById("liveConnBar");
  const title = document.getElementById("liveConnTitle");
  const sub = document.getElementById("liveConnSub");
  const errEl = document.getElementById("liveConnErr");

  pill.classList.remove("live-on", "live-wait", "live-off");
  bar.classList.remove("is-live", "is-wait");

  if (st && st.attached && st.in_session) {
    pill.classList.add("live-on");
    bar.classList.add("is-live");
    pillTxt.textContent = T("pill_live_on", { pid: st.pid });
    navTag.textContent = "ON";
    title.textContent = T("conn_title_on", { exe: st.exe_name, pid: st.pid });
    sub.textContent = T("conn_sub_on", { base: st.module_base, mgr: st.manager_addr, ms: st.last_scan_ms });
  } else if (st && st.attached) {
    pill.classList.add("live-wait");
    bar.classList.add("is-wait");
    pillTxt.textContent = T("pill_live_wait", { pid: st.pid });
    navTag.textContent = "WAIT";
    title.textContent = T("conn_title_wait", { exe: st.exe_name, pid: st.pid });
    sub.textContent = T("conn_sub_wait");
  } else {
    pill.classList.add("live-off");
    pillTxt.textContent = T("pill_live_off");
    navTag.textContent = "OFF";
    title.textContent = T("conn_title_off");
    sub.textContent = T("conn_sub_off");
  }

  if (st && st.last_error) {
    errEl.textContent = `⚠️ ${st.last_error}`;
    errEl.classList.remove("hidden");
  } else {
    errEl.textContent = "";
    errEl.classList.add("hidden");
  }

  document.getElementById("lvFreezeCount").textContent = T("freeze_cnt", { n: st ? st.freeze_count : 0 });
}

function isEditingInside(elId) {
  const el = document.getElementById(elId);
  const active = document.activeElement;
  if (!el || !active) return false;
  return el.contains(active) && (active.tagName === "INPUT" || active.tagName === "SELECT");
}

function setInputIfNotFocused(id, val) {
  const inp = document.getElementById(id);
  if (!inp || document.activeElement === inp) return;
  inp.value = String(val);
}

async function pollLiveState(autoAttach = true) {
  if (state.liveBusy) return;
  state.liveBusy = true;
  try {
    const res = await apiGet(`/api/live/state?auto=${autoAttach ? "1" : "0"}`);
    const data = res.data;
    state.liveData = data;
    renderLiveState(data);
  } catch (_) {
    // Keep silent on background polling failures
  } finally {
    state.liveBusy = false;
  }
}
window.pollLiveState = pollLiveState;

function renderLiveState(data) {
  const st = data.status || {};
  const sess = data.session;
  updateLiveTopPill(st);
  updateHeaderAndSidebar();

  if (!sess) {
    document.getElementById("lvStageLap").textContent = st.attached ? T("lv_wait_track") : T("lv_not_conn");
    document.getElementById("lvSimTime").textContent = "--";
    document.getElementById("lvScState").textContent = T("lv_lock_short", { n: st.freeze_count || 0 });
    document.getElementById("lvFlags").innerHTML = `<span class="badge badge-blue">${st.attached ? T("lv_in_menu") : T("lv_wait_game")}</span>`;
    document.getElementById("lvCarsEmpty").classList.remove("hidden");
    document.getElementById("lvCarsWrap").classList.add("hidden");
    document.getElementById("lvForceIndicators").innerHTML = "";
    document.getElementById("lvWeatherNow").textContent = T("lv_weather_none");
    const ovB = document.getElementById("lvOverrideBadge");
    if (ovB) {
      ovB.textContent = T("lv_all_auto");
      ovB.className = "badge badge-green";
    }
    const si = document.getElementById("lvStratInfo");
    if (si) si.textContent = T("lv_strat_wait");
    return;
  }

  const en = isEn();
  const lapStr = sess.total_laps > 0 ? ` · ${T("lap_fmt", { cur: sess.current_lap, tot: sess.total_laps })}` : "";
  const trkRaw = (en ? sess.track_name_en : sess.track_name) || sess.track_name || "";
  const trkStr = trkRaw ? `${trkRaw} · ` : "";
  const stageTxt = (en ? sess.stage_en : sess.stage_zh) || sess.stage_zh;
  const scTxt = (en ? sess.safety_car_state_en : sess.safety_car_state_zh) || sess.safety_car_state_zh;
  document.getElementById("lvStageLap").textContent = `${trkStr}${stageTxt}${lapStr}`;
  document.getElementById("lvSimTime").textContent = `${sess.sim_time.toFixed(1)} s`;
  document.getElementById("lvScState").textContent = `${scTxt} · 🔒${st.freeze_count || 0}`;

  const ft = document.getElementById("lvFlags");
  if (!sess.active_flags.length) {
    ft.innerHTML = `<span class="badge badge-green">${T("lv_green_flag")}</span>`;
  } else {
    ft.innerHTML = sess.active_flags
      .map((f) => {
        const cls = f.bit === 256 ? "badge-red" : (f.bit === 1 || f.bit === 2 || f.bit === 4 || f.bit === 64) ? "badge-amber" : "badge-blue";
        const flbl = (en ? f.label_en : f.label) || f.label;
        return `<span class="badge ${cls}">${esc(flbl)}</span>`;
      })
      .join("");
  }

  document.getElementById("lvForceIndicators").innerHTML = `
    <span>${T("lv_force_lbl")}</span>
    <span class="badge ${sess.force_sc ? "badge-amber" : "badge-blue"}">bForceSC=${sess.force_sc ? 1 : 0}</span>
    <span class="badge ${sess.force_vsc ? "badge-amber" : "badge-blue"}">bForceVSC=${sess.force_vsc ? 1 : 0}</span>
    <span class="badge ${sess.force_red_flag ? "badge-red" : "badge-blue"}">bForceRedFlag=${sess.force_red_flag ? 1 : 0}</span>
  `;

  // Live weather display (only overwrite inputs if user isn't editing weather card)
  if (sess.weather) {
    const w = sess.weather;
    document.getElementById("lvWeatherNow").textContent = T("lv_weather_now", {
      w: (en ? w.weather_en : w.weather_zh) || w.weather_zh,
      rain: w.rain,
      water: w.water_on_track,
      temp: w.track_temp,
    });
    setInputIfNotFocused("lvWeatherState", w.weather_state);
    setInputIfNotFocused("lvRain", w.rain);
    setInputIfNotFocused("lvWater", w.water_on_track);
    setInputIfNotFocused("lvTrackTemp", w.track_temp);
    setInputIfNotFocused("lvAmbientTemp", w.ambient_temp);
  }

  // Update crash dropdown without losing user selection
  const crashSel = document.getElementById("lvCrashCar");
  if (document.activeElement !== crashSel) {
    const prevVal = crashSel.value;
    crashSel.innerHTML = "";
    for (const c of sess.cars) {
      const opt = document.createElement("option");
      opt.value = c.car_index;
      const me = c.is_player ? T("lv_me_tag") : "";
      const dnf = c.race_complete_state === 3 ? " [DNF]" : "";
      const tname = (en ? c.team_name_en : c.team_name) || c.team_name;
      opt.textContent = `P${c.race_position} ${c.driver_name} (${c.driver_code}) · ${tname}${me}${dnf}`;
      crashSel.appendChild(opt);
    }
    if (prevVal && [...crashSel.options].some((o) => o.value === prevVal)) {
      crashSel.value = prevVal;
    }
  }

  // Update strategy car dropdown & override badge
  const ovCnt = st.override_count || 0;
  const pitCnt = st.pit_order_count || 0;
  const ovBadge = document.getElementById("lvOverrideBadge");
  if (ovBadge) {
    if (ovCnt || pitCnt) {
      ovBadge.textContent = T("lv_ov_badge", { ov: ovCnt, pit: pitCnt });
      ovBadge.className = "badge badge-amber";
    } else {
      ovBadge.textContent = T("lv_all_auto");
      ovBadge.className = "badge badge-green";
    }
  }

  const stratSel = document.getElementById("lvStratCar");
  const compLetters = { 0: "H", 1: "M", 2: "S", 3: "I", 4: "W" };
  if (stratSel && document.activeElement !== stratSel) {
    const prevCi = state.liveStratCarIdx;
    stratSel.innerHTML = "";
    for (const c of sess.cars) {
      const opt = document.createElement("option");
      opt.value = String(c.car_index);
      const cl = compLetters[c.tyre_compound] || "S";
      const me = c.is_player ? T("lv_me_tag") : "";
      const dnf = c.race_complete_state === 3 ? " [DNF]" : "";
      const tname = (en ? c.team_name_en : c.team_name) || c.team_name;
      const tags = [];
      if (c.pit_order || c.pit_state === 1) tags.push(T("lv_pit_this_lap"));
      if (c.strategy_overrides && Object.keys(c.strategy_overrides).length) {
        tags.push(T("lv_ov_tag", { n: Object.keys(c.strategy_overrides).length }));
      }
      const tagTxt = tags.length ? ` [${tags.join("/")}]` : "";
      opt.textContent = `P${c.race_position} [${cl}] ${c.driver_name} (${c.driver_code}) · ${tname}${me}${dnf}${tagTxt}`;
      stratSel.appendChild(opt);
    }
    if (prevCi !== null && sess.cars.some((x) => x.car_index === prevCi)) {
      stratSel.value = String(prevCi);
    } else if (sess.cars.length) {
      state.liveStratCarIdx = sess.cars[0].car_index;
      stratSel.value = String(state.liveStratCarIdx);
      syncLvStratControls(state.liveStratCarIdx);
    }
  }
  updateLvStratCarInfo();

  // Render live cars table (skip full DOM rebuild if user is typing in an input inside the table)
  document.getElementById("lvCarsEmpty").classList.add("hidden");
  document.getElementById("lvCarsWrap").classList.remove("hidden");

  const tbody = document.getElementById("lvCarsTbody");
  if (isEditingInside("lvCarsTbody")) {
    // Soft in-place update of non-focused inputs and status badges only
    for (const c of sess.cars) {
      setInputIfNotFocused(`lv_fuel_${c.car_index}`, c.fuel);
      setInputIfNotFocused(`lv_tyre_${c.car_index}`, c.tyre_pct);
      setInputIfNotFocused(`lv_temp_${c.car_index}`, c.tyre_temp);
      setInputIfNotFocused(`lv_ers_${c.car_index}`, c.ers_pct);
      if (c.best_lap_ms > 0) setInputIfNotFocused(`lv_lap_${c.car_index}`, c.best_lap_str);
    }
    return;
  }

  tbody.innerHTML = "";
  for (const c of sess.cars) {
    const tr = document.createElement("tr");
    if (c.is_player) tr.className = "player-row";
    const fr = c.freezes || {};
    const fFuel = fr.fuel !== undefined;
    const fTyre = fr.tyre_pct !== undefined;
    const fErs = fr.ers_pct !== undefined;
    const tname = (en ? c.team_name_en : c.team_name) || c.team_name;

    let stHtml = `<span class="badge badge-green">${c.speed_kph.toFixed(0)} km/h</span>`;
    if (c.race_complete_state === 3) {
      stHtml = `<span class="badge badge-red">${T("lv_dnf")}</span>`;
    } else if (c.active_incident > 0) {
      stHtml = `<span class="badge badge-red">${T("lv_inc_active", { name: esc((en ? c.active_incident_en : c.active_incident_zh) || c.active_incident_zh) })}</span>`;
    } else if (c.wanted_incident > 0) {
      stHtml = `<span class="badge badge-amber">${T("lv_inc_pending", { name: esc((en ? c.wanted_incident_en : c.wanted_incident_zh) || c.wanted_incident_zh) })}</span>`;
    } else if (c.pit_order) {
      const pcomp = en ? (c.pit_order.tyre_compound_en || "Tyre") : ((c.pit_order.tyre_compound_zh || "").split(" ")[0]);
      stHtml = `<span class="badge badge-amber">${T("lv_pit_order_badge", { comp: esc(pcomp) })}</span>`;
    } else if (c.pit_state === 1) {
      stHtml = `<span class="badge badge-amber">${T("lv_pit_req_badge")}</span>`;
    } else if (c.pit_state >= 2 && c.pit_state <= 12) {
      stHtml = `<span class="badge badge-blue">🔧${esc((en ? c.pit_state_en : c.pit_state_zh) || c.pit_state_zh)}</span>`;
    }
    if (c.strategy_overrides && Object.keys(c.strategy_overrides).length) {
      stHtml += ` <span class="badge badge-amber">🎛️${Object.keys(c.strategy_overrides).length}</span>`;
    }
    if (c.drs_state === 3) {
      stHtml += ` <span class="badge badge-green">DRS</span>`;
    }

    const cl = compLetters[c.tyre_compound] || "S";
    const compLbl = (en ? c.tyre_compound_en : c.tyre_compound_zh) || "Soft";
    const lapPlaceholder = c.can_edit_best_lap ? c.best_lap_str : T("lv_no_lap");
    const lapVal = c.best_lap_ms > 0 ? c.best_lap_str : "";

    tr.innerHTML = `
      <td><strong>P${c.race_position}</strong></td>
      <td>
        <div class="drv-cell">
          <span class="team-stripe" style="background:${esc(c.team_color)}"></span>
          <div>
            <div class="drv-name">${esc(c.driver_name)} ${c.is_player ? "⭐" : ""}</div>
            <div class="drv-sub">${esc(c.driver_code)} · ${esc(tname)} · L${c.lap_count}</div>
          </div>
        </div>
      </td>
      <td>${stHtml}</td>
      <td>
        <div class="inline-ctrl">
          <input type="number" step="0.5" min="0" max="115" class="text-input text-input-sm" id="lv_fuel_${c.car_index}" value="${c.fuel}" />
          <button class="lock-btn ${fFuel ? "locked" : ""}" onclick="liveToggleFreeze(${c.car_index}, 'fuel', ${!fFuel})">🔒</button>
        </div>
      </td>
      <td>
        <div class="wear-bar-wrap">
          <span class="tyre-pill" style="background:${esc(c.tyre_compound_color || "#e10600")}" title="${esc(compLbl)}">${cl}</span>
          <div class="wear-bar"><div class="wear-fill" style="width:${Math.max(0, Math.min(100, c.tyre_pct))}%;background:${wearColor(c.tyre_pct)}"></div></div>
          <input type="number" step="1" min="0" max="100" class="text-input text-input-sm" id="lv_tyre_${c.car_index}" value="${c.tyre_pct}" />
          <button class="lock-btn ${fTyre ? "locked" : ""}" onclick="liveToggleFreeze(${c.car_index}, 'tyre_pct', ${!fTyre})">🔒</button>
        </div>
      </td>
      <td>
        <input type="number" step="1" min="20" max="160" class="text-input text-input-sm" id="lv_temp_${c.car_index}" value="${c.tyre_temp}" />
      </td>
      <td>
        <div class="inline-ctrl">
          <input type="number" step="5" min="0" max="100" class="text-input text-input-sm" id="lv_ers_${c.car_index}" value="${c.ers_pct}" />
          <button class="lock-btn ${fErs ? "locked" : ""}" onclick="liveToggleFreeze(${c.car_index}, 'ers_pct', ${!fErs})">🔒</button>
        </div>
      </td>
      <td>
        <div class="inline-ctrl">
          <input type="text" class="text-input lap-input-sm" id="lv_lap_${c.car_index}" value="${esc(lapVal)}" placeholder="${esc(lapPlaceholder)}" />
          <button class="btn btn-sm btn-ghost" onclick="liveSaveQualiLap(${c.car_index})">${T("lv_btn_lap")}</button>
        </div>
      </td>
      <td>
        <div class="inline-ctrl">
          <button class="btn btn-sm btn-primary" onclick="liveSaveCarRow(${c.car_index})">${T("lv_btn_apply")}</button>
          <button class="btn btn-sm btn-ghost" onclick="openCarModal(${c.car_index}, 'live')">🛠️</button>
          <button class="btn btn-sm btn-ghost" onclick="lvJumpToStrat(${c.car_index})">🔧</button>
          <button class="btn btn-sm btn-red" onclick="liveQuickIncident(${c.car_index}, 'crash_dnf')">💥</button>
          <button class="btn btn-sm btn-orange" onclick="liveQuickIncident(${c.car_index}, 'spin')">🌀</button>
          <button class="btn btn-sm btn-green" onclick="liveQuickRepair(${c.car_index})">💚</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  }
}

async function doLiveAttach() {
  try {
    const res = await apiPost("/api/live/attach", { scan: true });
    updateLiveTopPill(res.status);
    if (res.status.in_session) {
      toast(T("attach_ok", { pid: res.status.pid }));
    } else if (res.status.attached) {
      toast(T("attach_wait", { pid: res.status.pid }), "warn");
    } else {
      toast(res.status.last_error || T("attach_fail"), "err");
    }
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
}

document.getElementById("btnLiveAttach").addEventListener("click", doLiveAttach);
document.getElementById("liveStatusPill").addEventListener("click", () => {
  const liveNav = document.querySelector('.nav-item[data-tab="live-memory"]');
  if (liveNav) liveNav.click();
  doLiveAttach();
});

window.liveRaceControl = async function (action) {
  try {
    const res = await apiPost("/api/live/race_control", {
      action,
      red_flag_skip_sec: Number(document.getElementById("lvRedSkip").value || 600),
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.liveIncident = async function (mode) {
  try {
    const sel = document.getElementById("lvCrashCar");
    if (!sel.value && sel.value !== "0") {
      toast("请先进入比赛连接内存后再选择车手。", "err");
      return;
    }
    const res = await apiPost("/api/live/incident", {
      car_index: Number(sel.value),
      mode,
      add_damage: document.getElementById("lvCrashDamage").checked,
      cascade: mode === "clear" ? "none" : document.getElementById("lvCrashCascade").value,
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.liveQuickIncident = async function (carIndex, mode) {
  try {
    const res = await apiPost("/api/live/incident", {
      car_index: carIndex,
      mode,
      add_damage: true,
      cascade: "none",
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.liveQuickRepair = async function (carIndex) {
  try {
    await apiPost("/api/live/incident", { car_index: carIndex, mode: "clear" });
    const res = await apiPost("/api/live/car", {
      car_index: carIndex,
      fuel: 100.0,
      tyre_pct: 100.0,
      tyre_temp: 95.0,
      ers_pct: 100.0,
      damage: { body: 0, front_wing: 0, rear_wing: 0, sidepods: 0, floor: 0, suspension: 0 },
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.liveSaveCarRow = async function (carIndex) {
  try {
    const res = await apiPost("/api/live/car", {
      car_index: carIndex,
      fuel: Number(document.getElementById(`lv_fuel_${carIndex}`).value),
      tyre_pct: Number(document.getElementById(`lv_tyre_${carIndex}`).value),
      tyre_temp: Number(document.getElementById(`lv_temp_${carIndex}`).value),
      ers_pct: Number(document.getElementById(`lv_ers_${carIndex}`).value),
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.liveToggleFreeze = async function (carIndex, field, enabled) {
  try {
    let val = null;
    if (enabled) {
      if (field === "fuel") val = Number(document.getElementById(`lv_fuel_${carIndex}`)?.value || 100);
      else if (field === "tyre_pct") val = Number(document.getElementById(`lv_tyre_${carIndex}`)?.value || 100);
      else if (field === "ers_pct") val = Number(document.getElementById(`lv_ers_${carIndex}`)?.value || 100);
    }
    const res = await apiPost("/api/live/freeze", {
      car_index: carIndex,
      field,
      enabled,
      value: val,
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.liveSaveQualiLap = async function (carIndex) {
  try {
    const lapStr = document.getElementById(`lv_lap_${carIndex}`).value.trim();
    const res = await apiPost("/api/live/qualifying_lap", {
      car_index: carIndex,
      lap_time: lapStr,
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.liveBatch = async function (preset) {
  try {
    const res = await apiPost("/api/live/batch", { preset });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.lvWeatherPreset = async function (st, rain, water, ttemp, atemp) {
  document.getElementById("lvWeatherState").value = String(st);
  document.getElementById("lvRain").value = String(rain);
  document.getElementById("lvWater").value = String(water);
  document.getElementById("lvTrackTemp").value = String(ttemp);
  document.getElementById("lvAmbientTemp").value = String(atemp);
  await applyLvWeather();
};

async function applyLvWeather() {
  try {
    const res = await apiPost("/api/live/weather", {
      weather_state: Number(document.getElementById("lvWeatherState").value),
      rain: Number(document.getElementById("lvRain").value),
      water_on_track: Number(document.getElementById("lvWater").value),
      track_temp: Number(document.getElementById("lvTrackTemp").value),
      ambient_temp: Number(document.getElementById("lvAmbientTemp").value),
    });
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
}

document.getElementById("btnLvApplyWeather").addEventListener("click", applyLvWeather);

// ---- All-Teams Live Pit Stop & Strategy Controller ----
const LV_STRAT_FIELDS = [
  "tyre_strategy",
  "fuel_strategy",
  "ers_strategy",
  "drs_mode",
  "ers_assist",
  "overtake_strategy",
  "defence_strategy",
  "avoid_dirty_air",
  "avoid_kerbs",
  "allow_teammate_past",
];

window.lvSelectPitComp = function (compId) {
  state.livePitComp = Number(compId);
  document.querySelectorAll("#lvPitTyrePicker .tyre-pick-btn").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.comp) === state.livePitComp);
  });
};

function syncLvStratControls(carIndex) {
  const cars = state.liveData?.session?.cars || [];
  const car = cars.find((x) => x.car_index === Number(carIndex));
  const ov = car?.strategy_overrides || {};
  for (const key of LV_STRAT_FIELDS) {
    const el = document.getElementById(`lvSt_${key}`);
    if (!el) continue;
    el.value = ov[key] !== undefined && ov[key] !== null ? String(ov[key]) : "auto";
  }
}

function updateLvStratCarInfo() {
  const infoEl = document.getElementById("lvStratInfo");
  if (!infoEl) return;
  const cars = state.liveData?.session?.cars || [];
  const car = cars.find((x) => x.car_index === Number(state.liveStratCarIdx));
  if (!car) {
    infoEl.textContent = T("lv_strat_wait");
    return;
  }
  const en = isEn();
  const av = car.tyre_avail || {};
  for (let i = 0; i <= 4; i++) {
    const stk = document.getElementById(`lvStk${i}`);
    if (stk) stk.textContent = av[String(i)] !== undefined ? `(${av[String(i)]})` : "";
  }
  const s = car.strategy || {};
  const ovKeys = Object.keys(car.strategy_overrides || {});
  const ovLabel = ovKeys.length
    ? `<span class="badge badge-amber">${T("lv_strat_ov_badge", { n: ovKeys.length })}</span>`
    : `<span class="badge badge-green">${T("lv_strat_ai_badge")}</span>`;
  let pitLabel = esc((en ? car.pit_state_en : car.pit_state_zh) || car.pit_state_zh || (en ? "On Track" : "赛道行驶"));
  if (car.pit_order) {
    const pcomp = en ? (car.pit_order.tyre_compound_en || "Tyre") : car.pit_order.tyre_compound_zh;
    pitLabel = `<strong style="color:#fde047;">${T("lv_strat_pit_ord", { comp: esc(pcomp) })}</strong>`;
  }
  infoEl.innerHTML = T("lv_strat_info", {
    pos: car.race_position,
    drv: esc(car.driver_name),
    comp: esc((en ? car.tyre_compound_en : car.tyre_compound_zh) || car.tyre_compound_zh),
    pct: car.tyre_pct,
    pit: pitLabel,
    tyre: esc((en ? s.tyre_en : s.tyre_zh) || s.tyre_zh),
    fuel: esc((en ? s.fuel_en : s.fuel_zh) || s.fuel_zh),
    ers: esc((en ? s.ers_en : s.ers_zh) || s.ers_zh),
    drs: esc((en ? car.drs_state_en : car.drs_state_zh) || car.drs_state_zh),
    ov: ovLabel,
  });
}

const lvStratCarEl = document.getElementById("lvStratCar");
if (lvStratCarEl) {
  lvStratCarEl.addEventListener("change", (e) => {
    if (e.target.value === "") return;
    state.liveStratCarIdx = Number(e.target.value);
    syncLvStratControls(state.liveStratCarIdx);
    updateLvStratCarInfo();
  });
}

window.lvJumpToStrat = function (carIndex) {
  state.liveStratCarIdx = Number(carIndex);
  const sel = document.getElementById("lvStratCar");
  if (sel) sel.value = String(carIndex);
  syncLvStratControls(carIndex);
  updateLvStratCarInfo();
  const card = document.getElementById("lvStrategyCard");
  if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
};

window.lvSendPit = async function (cancel, target) {
  try {
    const payload = {
      tyre_compound: state.livePitComp,
      replace_front_wing: !!document.getElementById("lvPitReplaceFW")?.checked,
      cancel: !!cancel,
    };
    if (target) {
      payload.target = target;
    } else {
      if (state.liveStratCarIdx === null) {
        toast(T("err_select_target"), "err");
        return;
      }
      payload.car_index = state.liveStratCarIdx;
    }
    const res = await apiPost("/api/live/pit", payload);
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.lvApplyStrategy = async function (target) {
  try {
    const payload = {};
    let nonAutoCount = 0;
    for (const key of LV_STRAT_FIELDS) {
      const el = document.getElementById(`lvSt_${key}`);
      if (!el) continue;
      const v = el.value;
      if (target && v === "auto") continue; // batch only applies explicitly set non-auto overrides
      if (v !== "auto") nonAutoCount++;
      payload[key] = v === "auto" ? "auto" : (key === "drs_mode" ? v : Number(v));
    }
    if (target && nonAutoCount === 0) {
      toast(T("err_pick_strat"), "warn");
      return;
    }
    if (target) {
      payload.target = target;
    } else {
      if (state.liveStratCarIdx === null) {
        toast(T("err_select_target"), "err");
        return;
      }
      payload.car_index = state.liveStratCarIdx;
    }
    const res = await apiPost("/api/live/strategy", payload);
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

window.lvStratReset = async function (resetAll) {
  try {
    const payload = { reset_auto: true };
    if (resetAll) {
      payload.target = "all";
    } else {
      if (state.liveStratCarIdx === null) {
        toast(T("err_pick_driver_short"), "err");
        return;
      }
      payload.car_index = state.liveStratCarIdx;
    }
    for (const key of LV_STRAT_FIELDS) {
      const el = document.getElementById(`lvSt_${key}`);
      if (el) el.value = "auto";
    }
    const res = await apiPost("/api/live/strategy", payload);
    toast(res.message);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
};

// Gentle 1.5s real-time auto-polling loop (sleeps when browser tab is hidden in background!)
let _hiddenHeartbeatTick = 0;
setInterval(() => {
  if (document.hidden) {
    // Minimal 15s keepalive so --web-only server knows browser tab is still open (0% DOM/memory work)
    _hiddenHeartbeatTick++;
    if (_hiddenHeartbeatTick >= 10) {
      _hiddenHeartbeatTick = 0;
      fetch("/api/lang", { cache: "no-store" }).catch(() => {});
    }
    return;
  }
  _hiddenHeartbeatTick = 0;
  const autoBox = document.getElementById("liveAutoRefresh");
  if (!autoBox || !autoBox.checked) return;
  if (state.activeTab === "live-memory") {
    pollLiveState(true);
  } else if (state.activeTab === "ai-director") {
    pollLiveState(true);
    loadAiStatus(false).catch(() => {});
  } else {
    // Lightweight top-pill status check even when viewing Save tabs
    apiGet("/api/live/status")
      .then((res) => updateLiveTopPill(res.status))
      .catch(() => {});
  }
}, 1500);

// =========================================================================
// TAB AI: AUTONOMOUS LLM AI RACE DIRECTOR CONTROLLER
// =========================================================================
let aiPresetsCache = null;
let aiCfgLoadedOnce = false;

function collectAiConfigFromForm() {
  return {
    provider: document.getElementById("aiProvider").value,
    api_type: document.getElementById("aiApiType").value,
    base_url: document.getElementById("aiBaseUrl").value.trim(),
    model: document.getElementById("aiModel").value.trim(),
    api_key: document.getElementById("aiApiKey").value.trim(),
    interval_sec: Number(document.getElementById("aiInterval").value || 15),
    major_cooldown_sim: Number(document.getElementById("aiMajorCd").value || 200),
    max_major_incidents: Number(document.getElementById("aiMaxMajor").value || 3),
    minor_cooldown_sim: Number(document.getElementById("aiMinorCd").value || 90),
    max_minor_incidents: Number(document.getElementById("aiMaxMinor").value || 6),
    temperature: Number(document.getElementById("aiTemp").value || 0.35),
    allow_incidents: !!document.getElementById("aiAllowInc").checked,
    auto_release_on_stop: !!document.getElementById("aiAutoRel").checked,
  };
}

function populateAiConfigForm(cfg) {
  if (!cfg) return;
  setInputIfNotFocused("aiProvider", cfg.provider || "gemini");
  setInputIfNotFocused("aiApiType", cfg.api_type || "gemini_native");
  setInputIfNotFocused("aiBaseUrl", cfg.base_url || "");
  setInputIfNotFocused("aiModel", cfg.model || "");
  setInputIfNotFocused("aiApiKey", cfg.api_key || "");
  setInputIfNotFocused("aiInterval", cfg.interval_sec ?? 15);
  setInputIfNotFocused("aiMajorCd", cfg.major_cooldown_sim ?? 200);
  setInputIfNotFocused("aiMaxMajor", cfg.max_major_incidents ?? 3);
  setInputIfNotFocused("aiMinorCd", cfg.minor_cooldown_sim ?? 90);
  setInputIfNotFocused("aiMaxMinor", cfg.max_minor_incidents ?? 6);
  setInputIfNotFocused("aiTemp", cfg.temperature ?? 0.35);
  const aiInc = document.getElementById("aiAllowInc");
  if (aiInc && document.activeElement !== aiInc) aiInc.checked = cfg.allow_incidents !== false;
  const aiRel = document.getElementById("aiAutoRel");
  if (aiRel && document.activeElement !== aiRel) aiRel.checked = cfg.auto_release_on_stop !== false;
}

function renderAiStatus(st) {
  if (!st) return;
  if (st.presets) aiPresetsCache = st.presets;
  if (!aiCfgLoadedOnce) {
    populateAiConfigForm(st.config);
    if (st.directive && !document.getElementById("aiDirectiveInput").value) {
      document.getElementById("aiDirectiveInput").value = st.directive;
    }
    aiCfgLoadedOnce = true;
  }

  const navTag = document.getElementById("navAiTag");
  if (navTag) {
    navTag.textContent = st.running ? "RUN" : "IDLE";
    navTag.classList.toggle("running", !!st.running);
  }

  const runEl = document.getElementById("aiRunState");
  if (runEl) {
    if (st.busy) runEl.textContent = T("ai_busy");
    else if (st.running) runEl.textContent = T("ai_running", { n: st.step_count || 0 });
    else runEl.textContent = T("ai_idle");
  }

  const goalBadge = document.getElementById("aiGoalBadge");
  if (goalBadge) {
    if (st.goal_achieved) {
      goalBadge.textContent = T("ai_goal_done");
      goalBadge.className = "badge badge-amber";
    } else if (st.running) {
      goalBadge.textContent = T("ai_goal_active");
      goalBadge.className = "badge badge-green";
    } else {
      goalBadge.textContent = T("ai_goal_idle");
      goalBadge.className = "badge badge-blue";
    }
  }

  const phaseEl = document.getElementById("aiPhaseVal");
  if (phaseEl) phaseEl.textContent = st.phase || "--";

  const b = st.budget || {};
  const majEl = document.getElementById("aiMajorBudget");
  const minEl = document.getElementById("aiMinorBudget");
  if (majEl) {
    const stTxt = !b.allow_incidents ? T("ai_disabled") : (b.major_ready ? T("ai_ready") : T("ai_cd_fmt", { s: Math.ceil(b.major_cooldown_rem || 0) }));
    majEl.textContent = `${b.major_used ?? 0} / ${b.major_max ?? 3} · ${stTxt}`;
  }
  if (minEl) {
    const stTxt = !b.allow_incidents ? T("ai_disabled") : (b.minor_ready ? T("ai_ready") : T("ai_cd_fmt", { s: Math.ceil(b.minor_cooldown_rem || 0) }));
    minEl.textContent = `${b.minor_used ?? 0} / ${b.minor_max ?? 6} · ${stTxt}`;
  }

  const feed = document.getElementById("aiLogFeed");
  if (feed) {
    const logs = st.logs || [];
    if (!logs.length) {
      feed.innerHTML = `<div class="empty-box">${esc(T("ai_log_empty"))}</div>`;
    } else {
      feed.innerHTML = logs.map((e) => {
        const cls = e.kind === "error" ? "err" : (e.kind === "system" || e.kind === "user" ? "sys" : "");
        const meta = e.kind === "step" ? `L${e.lap} · ${e.sim_time}s` : e.kind.toUpperCase();
        const phaseB = e.phase ? `<span class="badge badge-blue">${esc(e.phase)}</span>` : "";
        const thHtml = e.thought ? `<div class="ai-log-thought">${esc(e.thought)}</div>` : `<div class="ai-log-thought">${esc(e.summary)}</div>`;
        const chips = [
          ...(e.executed || []).map((x) => `<span class="badge badge-green">${esc(x)}</span>`),
          ...(e.blocked || []).map((x) => `<span class="badge badge-amber">${esc(x)}</span>`),
        ].join("");
        return `
          <div class="ai-log-entry ${cls}">
            <div class="ai-log-head">
              <span>${esc(e.ts)} · ${esc(meta)}</span>
              ${phaseB}
            </div>
            ${thHtml}
            ${chips ? `<div class="ai-log-chips">${chips}</div>` : ""}
          </div>
        `;
      }).join("");
    }
  }
}

async function loadAiStatus(forceForm = false) {
  const res = await apiGet("/api/ai/status");
  if (forceForm) aiCfgLoadedOnce = false;
  renderAiStatus(res.status);
}

document.getElementById("aiProvider")?.addEventListener("change", (e) => {
  const p = aiPresetsCache?.[e.target.value];
  if (!p) return;
  document.getElementById("aiApiType").value = p.api_type;
  document.getElementById("aiBaseUrl").value = p.base_url;
  document.getElementById("aiModel").value = p.model;
});

document.getElementById("btnAiToggleKey")?.addEventListener("click", () => {
  const inp = document.getElementById("aiApiKey");
  const btn = document.getElementById("btnAiToggleKey");
  if (!inp || !btn) return;
  const isPw = inp.type === "password";
  inp.type = isPw ? "text" : "password";
  btn.textContent = isPw ? T("ai_key_hide") : T("ai_key_show");
});

window.aiFillExample = function (key) {
  const map = {
    russell: T("ai_ex_russell"),
    hulkenberg: T("ai_ex_hulk"),
    tight_battle: T("ai_ex_tight"),
  };
  const inp = document.getElementById("aiDirectiveInput");
  if (inp && map[key]) inp.value = map[key];
};

document.getElementById("btnAiSaveCfg")?.addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/ai/config", collectAiConfigFromForm());
    toast(res.message);
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnAiTest")?.addEventListener("click", async () => {
  toast(T("ai_testing"), "ok");
  try {
    const res = await apiPost("/api/ai/test", collectAiConfigFromForm());
    toast(res.message, "ok");
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnAiStart")?.addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/ai/start", {
      directive: document.getElementById("aiDirectiveInput").value,
      config: collectAiConfigFromForm(),
    });
    toast(res.message);
    renderAiStatus(res.status);
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnAiStop")?.addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/ai/stop", {
      release_overrides: !!document.getElementById("aiAutoRel").checked,
    });
    toast(res.message);
    renderAiStatus(res.status);
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnAiStep")?.addEventListener("click", async () => {
  toast(T("ai_stepping"), "ok");
  try {
    const res = await apiPost("/api/ai/step", {
      directive: document.getElementById("aiDirectiveInput").value,
      config: collectAiConfigFromForm(),
    });
    toast(res.message);
    renderAiStatus(res.status);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
    await loadAiStatus(false).catch(() => {});
  }
});

document.getElementById("btnAiUpdateDir")?.addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/ai/directive", {
      directive: document.getElementById("aiDirectiveInput").value,
    });
    toast(res.message);
    renderAiStatus(res.status);
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnAiRelease")?.addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/ai/release", { all: false });
    toast(res.message);
    await loadAiStatus(false);
    await pollLiveState(false);
  } catch (e) {
    toast(e.message, "err");
  }
});

document.getElementById("btnAiRefresh")?.addEventListener("click", () => loadAiStatus(false).catch((e) => toast(e.message, "err")));
document.getElementById("btnAiClearLog")?.addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/ai/clear_log", { reset_budget: false });
    toast(res.message);
    await loadAiStatus(false);
  } catch (e) {
    toast(e.message, "err");
  }
});
document.getElementById("btnAiResetBudget")?.addEventListener("click", async () => {
  try {
    const res = await apiPost("/api/ai/clear_log", { reset_budget: true });
    toast(res.message);
    await loadAiStatus(false);
  } catch (e) {
    toast(e.message, "err");
  }
});
