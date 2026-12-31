/* F1 Manager 2024 Pit-Wall Trainer — Bilingual (ZH / EN) Web UI i18n Engine
 * 100% offline, zero external dependencies.
 * Snapshots original Chinese DOM text automatically so zh <-> en switching is lossless.
 */

(function () {
  const REPO_URL = "https://github.com/SailingBoat-ovo/F1M24-PitWall-Trainer";

  // Dynamic strings used by app.js
  const DICT = {
    zh: {
      page_title: "F1 Manager 2024 实时 & 离线修改器 · Pit-Wall Trainer",
      lang_btn: "🌐 EN",
      lang_btn_title: "Switch UI language to English",
      backend_err: "无法连接本地修改器后台（请确认未关闭启动器，或重新双击「F1M24_Trainer.bat」）",
      req_fail: "请求失败",
      op_fail: "操作失败",
      shutdown_ok: "修改器后台已安全关闭，可以关闭本窗口。",
      save_loaded: "存档已加载",
      save_opened: "已打开：",
      no_saves_opt: "未在默认目录找到存档，请点击右侧浏览",

      sb_live_title: "⚡ 实时游戏状态 (免存档)",
      sb_live_l1: "车队规模",
      sb_live_l2: "当前赛道",
      sb_live_l3: "名单来源",
      sb_live_l4: "实时阶段",
      sb_live_ram_src: "✅ 内存直读 (零存档)",
      sb_live_fb_src: "默认名单",
      sb_live_cars: "{n} 辆赛车",
      sb_live_meta: "⚡ 实时直连 (免存档 · 生涯/精彩瞬间通用) · {trk} · {stage} {lap} · {team}",
      sb_live_wait_meta_att: "🟡 已附加游戏 PID {pid} · 进入任意比赛（生涯/精彩瞬间/排位/练习）即自动同步",
      sb_live_wait_meta_off: "⚡ 实时修改模式就绪（免存档，支持生涯 / 精彩瞬间 / 赛事回放）",
      sb_live_wait_team_att: "等待进入赛道...",
      sb_live_wait_team_off: "等待启动游戏...",
      sb_live_mode_val: "全模式免存档",
      sb_live_ram_lbl: "实时内存直读",
      sb_live_menu: "主菜单/准备中",
      sb_live_off: "未连接",

      sb_save_title: "💾 离线生涯存档状态",
      sb_save_l1: "赛季",
      sb_save_l2: "资金",
      sb_save_l3: "中途存档",
      sb_save_l4: "当前分站",
      sb_save_none_meta: "当前未加载 .sav 存档（仅离线存档分页需要；实时比赛修改无需存档！）",
      sb_save_none: "未加载存档",
      sb_save_no_save: "无存档",
      sb_save_meta: "💾 离线存档: {name} · {season} 赛季 · {team}",
      sb_save_mid_yes: "✅ 比赛中途存档",
      sb_save_mid_no: "休赛期/菜单存档",
      sb_save_next: "下站: {trk}",

      pill_live_on: "⚡ 实时同步 · PID {pid}",
      pill_live_wait: "🟡 已附加 PID {pid} · 等待进赛道",
      pill_live_off: "⚪ 未检测到 F1Manager24.exe",
      conn_title_on: "🟢 已实时附加 {exe} (PID {pid}) · 比赛内存已锁定",
      conn_sub_on: "模块基址 {base} · ARaceSimManager @ {mgr} · 扫描耗时 {ms} ms · 所有修改无需读档立刻生效！",
      conn_title_wait: "🟡 已附加 {exe} (PID {pid}) · 尚未检测到比赛现场",
      conn_sub_wait: "当前游戏在主菜单/车队总部。请进入任意练习赛、排位赛、正赛或精彩瞬间，系统将自动定位赛道内存。",
      conn_title_off: "⚪ 未检测到运行中的 F1Manager24.exe",
      conn_sub_off: "请启动 F1 Manager 2024 并进入比赛，点击右侧「连接/扫描比赛内存」或等待自动附加。",
      freeze_cnt: "已锁定 {n} 项",

      lv_wait_track: "等待进入赛道",
      lv_not_conn: "未连接游戏",
      lv_lock_short: "锁定 {n} 项",
      lv_in_menu: "菜单中",
      lv_wait_game: "等待启动游戏",
      lv_weather_none: "当前: --",
      lv_all_auto: "全员游戏 AI 自动",
      lv_strat_wait: "等待进入比赛实时同步车手策略与轮胎库存...",
      lv_green_flag: "绿旗正常",
      lv_force_lbl: "内存触发标志：",
      lv_weather_now: "当前: {w} · 雨量 {rain} · 积水 {water}mm · 赛道 {temp}°C",
      lv_ov_badge: "⚡ 已接管 {ov} 辆 · 进站指令 {pit} 辆",
      lv_pit_this_lap: "本圈进站",
      lv_ov_tag: "接管{n}项",
      lv_me_tag: " ★本队",
      lv_dnf: "DNF 退赛",
      lv_inc_active: "事故: {name}",
      lv_inc_pending: "触发中: {name}",
      lv_pit_order_badge: "🏁进站→{comp}",
      lv_pit_req_badge: "🏁本圈进站",
      lv_no_lap: "暂无有效圈",
      lv_btn_lap: "改圈",
      lv_btn_apply: "⚡改",
      lv_strat_ov_badge: "⚡ 已接管 {n} 项",
      lv_strat_ai_badge: "🤖 游戏 AI 自动",
      lv_strat_pit_ord: "🏁 指令进站 → {comp}",
      lv_strat_info: "<strong>P{pos} {drv}</strong> · 当前胎: <strong>{comp} {pct}%</strong> · 进站: {pit} · 实时策略: 胎[{tyre}] 油[{fuel}] ERS[{ers}] DRS[{drs}] · {ov}",
      lap_fmt: "第 {cur}/{tot} 圈",

      attach_ok: "⚡ 成功连接 F1Manager24.exe (PID {pid}) 并锁定实时比赛内存！",
      attach_wait: "🟡 已附加游戏进程 (PID {pid})，请进入一场比赛后再点击扫描！",
      attach_fail: "未检测到 F1Manager24.exe 正在运行。",
      err_select_driver: "请先进入比赛连接内存后再选择车手。",
      err_select_target: "请先进入比赛并选择目标车手。",
      err_pick_strat: "请至少将一项策略从「游戏自动」修改为具体模式，再批量应用！",
      err_pick_driver_short: "请先选择目标车手。",
      modal_live_tag: "⚡ 实时内存精调 (无需存档)",
      modal_save_tag: "💾 存档车辆精调",
      dmg_0: "0 - 完好",
      dmg_1: "1 - 轻损",
      dmg_2: "2 - 重损",
      dmg_3: "3 - 损毁",
      confirm_restore: "确定用该备份覆盖当前加载的存档文件吗？（覆盖前会自动创建安全快照）",
      btn_apply_plain: "应用",
      btn_edit_plain: "精调",
      btn_remove: "移除",
      btn_restore: "⏪ 还原此备份",
      btn_mod: "修改",
      btn_edit_lap: "改圈速",
      no_backups: "暂无备份记录（首次写入修改时将自动创建备份）。",
      no_penalties: "当前无待执行的发车罚退。",
      sql_zero_rows: "查询返回 0 行。",
      sql_rows_cnt: "返回 {n} 行",

      ai_idle: "⚪ 待机中",
      ai_running: "🟢 操盘中 · 第 {n} 轮",
      ai_busy: "⏳ LLM 思考中...",
      ai_goal_done: "🏆 目标达成",
      ai_goal_active: "🎬 导演运行中",
      ai_goal_idle: "待机中",
      ai_ready: "就绪",
      ai_cd_fmt: "冷却 {s}s",
      ai_disabled: "已关闭",
      ai_key_show: "👁️ 显示",
      ai_key_hide: "🙈 隐藏",
      ai_log_empty: "AI 操盘导演尚未运行。请先在右侧填写 LLM API Key 并点击「测试连接」，再输入赛局要求启动！",
      ai_testing: "⏳ 正在测试 LLM API 连接...",
      ai_stepping: "⏳ 正在请求 LLM 进行实时局势分析与操盘...",
      ai_ex_russell: "迈阿密大奖赛乔治·拉塞尔发车在10名以外，我希望我车队前排P1/P2的两位车手能够和拉塞尔比拼轮对轮技术。请先通过锁定拉塞尔的轮胎/ERS/轻油与策略让他平滑追到前排，等他到达前3准备与我队交锋后，立刻取消对拉塞尔的锁定与策略接管，让他们100%公平决战！",
      ai_ex_hulk: "我想让第19名发车的霍肯伯格（惠肯伯格）逆袭夺冠！请优先锁定他的轮胎/ERS/适度轻油、开启进攻策略与DRS并战术安排阻挡者进站；如果中途遇到实在超不过的强敌，再低频间隔制造锁死、冲出赛道或撞车退赛，但务必保持低频自然不要让比赛失真。",
      ai_ex_tight: "让前五名车手始终保持焦灼竞争！若领跑者拉开太大差距则略微放慢其策略，助推第2~5名追近形成多车近身缠斗，全程尽量不制造退赛事故。",
      drv_copy_same: "源车手和目标车手不能是同一个人！",
      drv_no_match: "没有匹配的车手",
      drv_ovr_fmt: "综评 {ovr}",
    },
    en: {
      page_title: "F1 Manager 2024 Pit-Wall Trainer · Live Memory & Offline Save Editor",
      lang_btn: "🌐 中文",
      lang_btn_title: "切换界面语言为简体中文",
      backend_err: "Cannot reach local trainer backend. Make sure launcher is running or re-open F1M24_Trainer.bat.",
      req_fail: "Request failed",
      op_fail: "Operation failed",
      shutdown_ok: "Trainer backend shut down safely. You may close this window.",
      save_loaded: "Save loaded",
      save_opened: "Opened: ",
      no_saves_opt: "No saves found in default folder — click Browse",

      sb_live_title: "⚡ Live Session Status (No Save)",
      sb_live_l1: "Grid Size",
      sb_live_l2: "Circuit",
      sb_live_l3: "Roster Source",
      sb_live_l4: "Session",
      sb_live_ram_src: "✅ Direct RAM (Zero-Save)",
      sb_live_fb_src: "Default Roster",
      sb_live_cars: "{n} Cars",
      sb_live_meta: "⚡ Live RAM (Zero-Save · Career / Moments / Replay) · {trk} · {stage} {lap} · {team}",
      sb_live_wait_meta_att: "🟡 Attached PID {pid} · Enter any race/practice/quali/Moments to auto-sync",
      sb_live_wait_meta_off: "⚡ Live Trainer Ready (Zero-Save · Works in Career / Moments / Race Replay)",
      sb_live_wait_team_att: "Waiting for track...",
      sb_live_wait_team_off: "Waiting for game...",
      sb_live_mode_val: "All Modes (No Save)",
      sb_live_ram_lbl: "Direct RAM Read",
      sb_live_menu: "Main Menu / HQ",
      sb_live_off: "Disconnected",

      sb_save_title: "💾 Offline Career Save Status",
      sb_save_l1: "Season",
      sb_save_l2: "Balance",
      sb_save_l3: "Mid-Session",
      sb_save_l4: "Weekend",
      sb_save_none_meta: "No .sav file loaded (only needed for Offline Save tabs; Live Trainer needs NO save!)",
      sb_save_none: "No Save Loaded",
      sb_save_no_save: "None",
      sb_save_meta: "💾 Save: {name} · Season {season} · {team}",
      sb_save_mid_yes: "✅ Mid-Session Save",
      sb_save_mid_no: "HQ / Off-Track Save",
      sb_save_next: "Next: {trk}",

      pill_live_on: "⚡ Live Sync · PID {pid}",
      pill_live_wait: "🟡 Attached PID {pid} · Waiting for Track",
      pill_live_off: "⚪ F1Manager24.exe Not Found",
      conn_title_on: "🟢 Attached to {exe} (PID {pid}) · Live Race Memory Locked",
      conn_sub_on: "Base {base} · ARaceSimManager @ {mgr} · Scan {ms} ms · Edits apply live without saves!",
      conn_title_wait: "🟡 Attached to {exe} (PID {pid}) · Not On Track Yet",
      conn_sub_wait: "Game is in HQ/Menu. Enter Practice, Qualifying, Sprint, Race, or Moments to auto-locate live memory.",
      conn_title_off: "⚪ F1Manager24.exe Not Running",
      conn_sub_off: "Launch F1 Manager 2024 and enter a session, then click Attach / Scan or wait for auto-attach.",
      freeze_cnt: "{n} Frozen",

      lv_wait_track: "Waiting for Track",
      lv_not_conn: "Game Not Running",
      lv_lock_short: "{n} Frozen",
      lv_in_menu: "In Menu",
      lv_wait_game: "Waiting for Game",
      lv_weather_none: "Now: --",
      lv_all_auto: "All Cars: Native AI Auto",
      lv_strat_wait: "Enter a session to live-sync driver strategies & tyre inventory...",
      lv_green_flag: "Green Flag",
      lv_force_lbl: "Memory Flags: ",
      lv_weather_now: "Now: {w} · Rain {rain} · Water {water}mm · Track {temp}°C",
      lv_ov_badge: "⚡ {ov} Override(s) · {pit} Pit Order(s)",
      lv_pit_this_lap: "BOX",
      lv_ov_tag: "{n} Ov",
      lv_me_tag: " ★TEAM",
      lv_dnf: "DNF",
      lv_inc_active: "Inc: {name}",
      lv_inc_pending: "Trig: {name}",
      lv_pit_order_badge: "🏁Box→{comp}",
      lv_pit_req_badge: "🏁Box Lap",
      lv_no_lap: "No Lap",
      lv_btn_lap: "Set",
      lv_btn_apply: "⚡Set",
      lv_strat_ov_badge: "⚡ {n} Overridden",
      lv_strat_ai_badge: "🤖 Native AI Auto",
      lv_strat_pit_ord: "🏁 Box Order → {comp}",
      lv_strat_info: "<strong>P{pos} {drv}</strong> · Tyre: <strong>{comp} {pct}%</strong> · Pit: {pit} · Live: Tyre[{tyre}] Fuel[{fuel}] ERS[{ers}] DRS[{drs}] · {ov}",
      lap_fmt: "Lap {cur}/{tot}",

      attach_ok: "⚡ Attached to F1Manager24.exe (PID {pid}) and locked live race memory!",
      attach_wait: "🟡 Attached to PID {pid}. Enter a live session and click Scan!",
      attach_fail: "F1Manager24.exe is not running.",
      err_select_driver: "Enter a session and attach memory before selecting a driver.",
      err_select_target: "Enter a session and choose a target driver first.",
      err_pick_strat: "Change at least one strategy from Game Auto before batch-applying!",
      err_pick_driver_short: "Please choose a target driver first.",
      modal_live_tag: "⚡ Live RAM Detail Editor (Zero-Save)",
      modal_save_tag: "💾 Save Car Detail Editor",
      dmg_0: "0 - Healthy",
      dmg_1: "1 - Minor",
      dmg_2: "2 - Major",
      dmg_3: "3 - Destroyed",
      confirm_restore: "Overwrite the current save file with this backup? (A safety snapshot will be created first.)",
      btn_apply_plain: "Apply",
      btn_edit_plain: "Detail",
      btn_remove: "Remove",
      btn_restore: "⏪ Restore",
      btn_mod: "Save",
      btn_edit_lap: "Set Lap",
      no_backups: "No backups yet (auto-created before first save write).",
      no_penalties: "No pending grid penalties.",
      sql_zero_rows: "Query returned 0 rows.",
      sql_rows_cnt: "{n} row(s) returned",

      ai_idle: "⚪ Idle",
      ai_running: "🟢 Running · Step #{n}",
      ai_busy: "⏳ LLM Thinking...",
      ai_goal_done: "🏆 Goal Achieved",
      ai_goal_active: "🎬 Active",
      ai_goal_idle: "Idle",
      ai_ready: "Ready",
      ai_cd_fmt: "CD {s}s",
      ai_disabled: "Off",
      ai_key_show: "👁️ Show",
      ai_key_hide: "🙈 Hide",
      ai_log_empty: "AI Race Director is idle. Enter your LLM API key on the right, test connection, and enter a race storyline to start!",
      ai_testing: "⏳ Testing LLM API connection...",
      ai_stepping: "⏳ Requesting LLM telemetry analysis & actions...",
      ai_ex_russell: "At Miami GP George Russell starts outside the top 10. My two cars start P1/P2 and want a genuine wheel-to-wheel fight with Russell. First lock Russell's tyres/ERS/fuel and boost his pace until he reaches P3 right behind us, then IMMEDIATELY unfreeze and reset his strategy back to native AI so the battle is 100% fair!",
      ai_ex_hulk: "Make P19 starter Nico Hulkenberg win the Grand Prix! Prioritize tyre/ERS/light-fuel freeze, push/DRS strategy, and tactical rival pit stops; only use rare, spaced lockups/run-wides or occasional crashes on unbeatable leaders so the race stays natural.",
      ai_ex_tight: "Keep the top 5 drivers locked in a tight battle! Gently slow runaway leaders via strategy and boost P2-P5 slightly to keep racing close without crashes.",
      drv_copy_same: "Source and target driver cannot be the same person!",
      drv_no_match: "No matching drivers",
      drv_ovr_fmt: "OVR {ovr}",
    },
  };

  // Static HTML English map: [selector, mode ('text'|'html'|'placeholder'|'title'), enValue]
  const STATIC_EN = [
    [".brand-title", "html", 'F1 Manager 2024 Pit-Wall Trainer <span class="ver-pill">Live RAM + Offline Save</span>'],
    ["#btnBrowse", "text", "📂 Browse"],
    ["#btnReload", "text", "🔄 Reload"],
    ["#btnCommit", "html", '<span class="dirty-dot" id="dirtyDot"></span>💾 Write Save'],
    ["#btnShowOverlay", "text", "🪟 In-Game HUD"],
    ["#btnShutdown", "text", "⏻ Exit"],
    ["#backendDownBanner span", "text", "⚠️ Local trainer backend disconnected! Please double-click F1M24_Trainer.bat to restart it."],
    ["#externalBanner span", "text", "⚡ Game just updated the active save file!"],
    ["#btnBannerReload", "text", "Reload Latest Data"],

    // Sidebar nav
    [".nav-group-label:nth-of-type(1)", "text", "⚡ Live In-Game Memory (No Save)"],
    [".nav-group-label:nth-of-type(2)", "text", "💾 Offline Save Editor (Career/Quali)"],
    ['.nav-item[data-tab="live-memory"] span:nth-child(2)', "text", "Live Race Trainer"],
    ['.nav-item[data-tab="ai-director"] span:nth-child(2)', "text", "AI Race Director (LLM)"],
    ['.nav-item[data-tab="qualifying"] span:nth-child(2)', "text", "Qualifying & Grid"],
    ['.nav-item[data-tab="career"] span:nth-child(2)', "text", "Funds / Drivers / Calendar"],
    ['.nav-item[data-tab="race-control"] span:nth-child(2)', "text", "Save Flags & Crashes"],
    ['.nav-item[data-tab="cars-telemetry"] span:nth-child(2)', "text", "Save Fuel / Tyres / Damage"],
    ['.nav-item[data-tab="backups"] span:nth-child(2)', "text", "Save Backups & Restore"],
    ['.nav-item[data-tab="sql"] span:nth-child(2)', "text", "SQLite Terminal"],
    [".sidebar-tip", "html",
      "<strong>⚡ Live Mode (All Game Modes):</strong><br />" +
      "Works in <b>Career / Create A Team / Moments / Race Replay</b> with <b>ZERO save file needed</b>!<br />" +
      "Driver roster, teams &amp; tyre inventory are read live from RAM and edits apply instantly."],

    // Tab 0 Live Memory
    ["#btnLiveAttach", "text", "⚡ Attach / Scan Live Memory"],
    ["#tab-live-memory .status-strip .metric-box:nth-child(1) .metric-label", "text", "Live Session / Lap"],
    ["#tab-live-memory .status-strip .metric-box:nth-child(2) .metric-label", "text", "Live SimTime"],
    ["#tab-live-memory .status-strip .metric-box:nth-child(3) .metric-label", "text", "Safety Car / Freezes"],
    ["#tab-live-memory .status-strip .metric-box:nth-child(4) .metric-label", "text", "Live Track Flags"],
    ["#tab-live-memory > .grid-2:nth-of-type(1) .card:nth-child(1) h3", "text", "🚦 Live Race Control (Next-Tick Effect)"],
    ["#lvRcActiveTag", "text", "Direct FRaceControl"],
    [`#tab-live-memory button[onclick="liveRaceControl('red_flag')"]`, "text", "🟥 Trigger Red Flag Now"],
    [`#tab-live-memory button[onclick="liveRaceControl('safety_car')"]`, "text", "🟨 Deploy Safety Car (SC)"],
    [`#tab-live-memory button[onclick="liveRaceControl('vsc')"]`, "text", "🟧 Deploy VSC"],
    [`#tab-live-memory button[onclick="liveRaceControl('double_yellow')"]`, "text", "⚠️ Double Yellow Flag"],
    [`#tab-live-memory button[onclick="liveRaceControl('end_safety_car')"]`, "text", "🏁 SC In This Lap"],
    [`#tab-live-memory button[onclick="liveRaceControl('end_vsc')"]`, "text", "⏱️ End VSC Now"],
    [`#tab-live-memory button[onclick="liveRaceControl('green_flag')"]`, "text", "🟩 Clear All Flags · Green Flag"],
    ["#tab-live-memory > .grid-2:nth-of-type(1) .card:nth-child(1) .inline-ctrl .muted", "text", "Red Flag Skip (s)"],

    ["#tab-live-memory > .grid-2:nth-of-type(1) .card:nth-child(2) h3", "text", "💥 Live Driver Crash / Spin / Lockup"],
    ["#tab-live-memory > .grid-2:nth-of-type(1) .card:nth-child(2) .form-row:first-child label", "text", "Target Driver (Sorted by Live Pos)"],
    ["#tab-live-memory > .grid-2:nth-of-type(1) .card:nth-child(2) .form-grid-2 .form-row:first-child label", "text", "Cascade Race Control"],
    ['#lvCrashCascade option[value="none"]', "text", "Natural Game Decision"],
    ['#lvCrashCascade option[value="safety_car"]', "text", "Also Deploy Safety Car (SC)"],
    ['#lvCrashCascade option[value="red_flag"]', "text", "Also Trigger Red Flag"],
    ['#lvCrashCascade option[value="vsc"]', "text", "Also Deploy VSC"],
    [`#tab-live-memory button[onclick="liveIncident('crash_dnf')"]`, "text", "💥 Crash + DNF Now"],
    [`#tab-live-memory button[onclick="liveIncident('spin')"]`, "text", "🌀 Live Spin"],
    [`#tab-live-memory button[onclick="liveIncident('lockup')"]`, "text", "🔥 Live Lockup"],
    [`#tab-live-memory button[onclick="liveIncident('run_wide')"]`, "text", "↪️ Live Run Wide"],
    [`#tab-live-memory button[onclick="liveIncident('crash')"]`, "text", "⚠️ Crash Only (No Forced DNF)"],
    [`#tab-live-memory button[onclick="liveIncident('clear')"]`, "text", "💚 Repair Car / Clear Incident"],

    // Presets & Weather
    ["#tab-live-memory > .grid-2:nth-of-type(2) .card:nth-child(1) h3", "text", "⚡ One-Click Live Presets & 0.2s Value Lock"],
    [`button[onclick="liveBatch('player_freeze_all')"] .preset-title`, "text", "🔒 Freeze All Player Car Stats"],
    [`button[onclick="liveBatch('player_freeze_all')"] .preset-desc`, "text", "Continuously lock 100kg Fuel + 100% Tyres 95°C + Max ERS + Zero Damage"],
    [`button[onclick="liveBatch('clear_all_freezes')"] .preset-title`, "text", "🔓 Release All Live Freezes"],
    [`button[onclick="liveBatch('clear_all_freezes')"] .preset-desc`, "text", "Stop all background locks and restore normal wear"],
    [`button[onclick="liveBatch('player_god_mode')"] .preset-title`, "text", "🛡️ Instant Max Player Cars"],
    [`button[onclick="liveBatch('player_god_mode')"] .preset-desc`, "text", "One-shot 110kg Fuel + 100% Fresh Tyres + 100% ERS + Repair"],
    [`button[onclick="liveBatch('chaos_crash_sc')"] .preset-title`, "text", "🌪️ Live Chaos Mode"],
    [`button[onclick="liveBatch('chaos_crash_sc')"] .preset-desc`, "text", "Crash out Top 2 rival leaders + deploy Safety Car"],
    [`button[onclick="liveBatch('ai_empty_fuel')"] .preset-title`, "text", "⛽ Drain All Rivals Fuel"],
    [`button[onclick="liveBatch('ai_empty_fuel')"] .preset-desc`, "text", "Drop all rival cars live fuel to 0.4 kg"],
    [`button[onclick="liveBatch('ai_worn_tyres')"] .preset-title`, "text", "🔥 5% Blowout Tyres (Rivals)"],
    [`button[onclick="liveBatch('ai_worn_tyres')"] .preset-desc`, "text", "Drop all rival tyres to 5% + 135°C overheat"],

    ["#tab-live-memory > .grid-2:nth-of-type(2) .card:nth-child(2) h3", "text", "🌦️ Live Track Weather Control (FWeatherManager)"],
    ["#tab-live-memory > .grid-2:nth-of-type(2) .card:nth-child(2) .form-grid-2 .form-row:nth-child(1) label", "text", "Weather State"],
    ["#tab-live-memory > .grid-2:nth-of-type(2) .card:nth-child(2) .form-grid-2 .form-row:nth-child(2) label", "text", "Rain Intensity (0 ~ 1.0)"],
    ["#tab-live-memory > .grid-2:nth-of-type(2) .card:nth-child(2) .form-grid-3 .form-row:nth-child(1) label", "text", "Track Water (mm)"],
    ["#tab-live-memory > .grid-2:nth-of-type(2) .card:nth-child(2) .form-grid-3 .form-row:nth-child(2) label", "text", "Track Temp (°C)"],
    ["#tab-live-memory > .grid-2:nth-of-type(2) .card:nth-child(2) .form-grid-3 .form-row:nth-child(3) label", "text", "Air Temp (°C)"],
    ['#lvWeatherState option[value="1"]', "text", "☀️ Sunny"],
    ['#lvWeatherState option[value="2"]', "text", "⛅ Partly Sunny"],
    ['#lvWeatherState option[value="4"]', "text", "☁️ Cloudy"],
    ['#lvWeatherState option[value="8"]', "text", "🌦️ Light Rain"],
    ['#lvWeatherState option[value="16"]', "text", "🌧️ Moderate Rain"],
    ['#lvWeatherState option[value="32"]', "text", "⛈️ Heavy Rain"],
    [`button[onclick="lvWeatherPreset(1, 0, 0, 36, 25)"]`, "text", "☀️ Sunny"],
    [`button[onclick="lvWeatherPreset(8, 0.35, 1.8, 22, 18)"]`, "text", "🌦️ Light Rain"],
    [`button[onclick="lvWeatherPreset(16, 0.7, 3.8, 20, 16)"]`, "text", "🌧️ Rain"],
    [`button[onclick="lvWeatherPreset(32, 1.0, 6.0, 17, 14)"]`, "text", "⛈️ Storm"],
    ["#btnLvApplyWeather", "text", "⚡ Apply Live Weather"],

    // Strategy Command Center
    ["#lvStrategyCard .card-header h3", "html",
      '🔧 All-Teams Pit Stop &amp; Tyre / Fuel / ERS / DRS Strategy <span class="muted" style="font-weight:400;font-size:12px;">(Untouched = 100% Native Game AI Auto)</span>'],
    [`button[onclick="lvStratReset(false)"]`, "text", "🤖 Car → AI Auto"],
    [`button[onclick="lvStratReset(true)"]`, "text", "🤖 All → AI Auto"],
    ["#lvStrategyCard .strat-top-row label", "text", "Select Target Driver (All 20/22 Cars · Your Team & Every Rival Team)"],
    ["#lvStrategyCard .grid-2 .strat-subbox:nth-child(1) .strat-subhead > span", "html",
      '🏁 Pit Stop &amp; Tyre Order <span class="muted">(Auto-releases to AI upon pit entry)</span>'],
    [`button[onclick="lvSendPit(false, null)"]`, "text", "🏁 Box This Lap (Selected Tyre)"],
    [`button[onclick="lvSendPit(true, null)"]`, "text", "❌ Cancel Pit"],
    [`button[onclick="lvSendPit(false, 'all_ai')"]`, "text", "😈 Box All Rivals This Lap"],
    [`button[onclick="lvSendPit(false, 'player')"]`, "text", "⭐ Box Team"],
    [`button[onclick="lvSendPit(true, 'all_ai')"]`, "text", "🛑 Cancel Rival Pits"],
    ["#lvStrategyCard .grid-2 .strat-subbox:nth-child(2) .strat-subhead > span", "html",
      '⚙️ Tyre / Fuel / ERS / DRS Strategy <span class="muted">("Game Auto" = Zero Writes)</span>'],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(1) label", "text", "Tyre Pace"],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(2) label", "text", "Fuel Mode"],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(3) label", "text", "ERS Mode"],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(4) label", "text", "DRS Control"],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(5) label", "text", "ERS Battle Assist"],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(6) label", "text", "Overtake Aggression"],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(7) label", "text", "Defend Strategy"],
    ["#lvStrategyCard .strat-grid .form-row:nth-child(8) label", "text", "Clean Air / Kerbs / Team Orders"],

    ['#lvSt_tyre_strategy option[value="auto"]', "text", "🤖 Game Auto (AI)"],
    ['#lvSt_tyre_strategy option[value="0"]', "text", "🔥 Attack"],
    ['#lvSt_tyre_strategy option[value="1"]', "text", "🟠 Aggressive"],
    ['#lvSt_tyre_strategy option[value="2"]', "text", "⚪ Standard"],
    ['#lvSt_tyre_strategy option[value="3"]', "text", "🟢 Light"],
    ['#lvSt_tyre_strategy option[value="4"]', "text", "🧊 Conserve"],
    ['#lvSt_fuel_strategy option[value="auto"]', "text", "🤖 Game Auto (AI)"],
    ['#lvSt_fuel_strategy option[value="0"]', "text", "🔥 Push"],
    ['#lvSt_fuel_strategy option[value="1"]', "text", "⚪ Balanced"],
    ['#lvSt_fuel_strategy option[value="2"]', "text", "🧊 Conserve"],
    ['#lvSt_ers_strategy option[value="auto"]', "text", "🤖 Game Auto (AI)"],
    ['#lvSt_ers_strategy option[value="2"]', "text", "⚡ Deploy"],
    ['#lvSt_ers_strategy option[value="0"]', "text", "⚪ Neutral"],
    ['#lvSt_ers_strategy option[value="1"]', "text", "🔋 Harvest"],
    ['#lvSt_ers_strategy option[value="3"]', "text", "🛡️ Top-Up"],
    ['#lvSt_drs_mode option[value="auto"]', "text", "🤖 Game Auto (DRS Zones)"],
    ['#lvSt_drs_mode option[value="force_open"]', "text", "⚡ Force Always Open"],
    ['#lvSt_drs_mode option[value="force_off"]', "text", "🚫 Force Disabled"],
    ['#lvSt_ers_assist option[value="auto"]', "text", "🤖 Game Auto (AI)"],
    ['#lvSt_ers_assist option[value="1"]', "text", "✅ Assist ON"],
    ['#lvSt_ers_assist option[value="0"]', "text", "❌ Assist OFF"],
    ['#lvSt_overtake_strategy option[value="auto"]', "text", "🤖 Game Auto (AI)"],
    ['#lvSt_overtake_strategy option[value="0"]', "text", "High Risk"],
    ['#lvSt_overtake_strategy option[value="1"]', "text", "Medium"],
    ['#lvSt_overtake_strategy option[value="2"]', "text", "Low Risk"],
    ['#lvSt_defence_strategy option[value="auto"]', "text", "🤖 Game Auto (AI)"],
    ['#lvSt_defence_strategy option[value="0"]', "text", "Hold Behind"],
    ['#lvSt_defence_strategy option[value="1"]', "text", "Always Defend"],
    ['#lvSt_defence_strategy option[value="2"]', "text", "Racing Line"],
    ['#lvSt_avoid_dirty_air option[value="auto"]', "text", "Air:AI"],
    ['#lvSt_avoid_dirty_air option[value="1"]', "text", "Clean Air"],
    ['#lvSt_avoid_dirty_air option[value="0"]', "text", "Normal"],
    ['#lvSt_avoid_kerbs option[value="auto"]', "text", "Kerbs:AI"],
    ['#lvSt_avoid_kerbs option[value="1"]', "text", "Avoid"],
    ['#lvSt_avoid_kerbs option[value="0"]', "text", "Normal"],
    ['#lvSt_allow_teammate_past option[value="auto"]', "text", "TM:AI"],
    ['#lvSt_allow_teammate_past option[value="1"]', "text", "Let Past"],
    ['#lvSt_allow_teammate_past option[value="0"]', "text", "Fight"],
    [`button[onclick="lvApplyStrategy(null)"]`, "text", "⚡ Apply to Driver"],
    [`button[onclick="lvApplyStrategy('all_ai')"]`, "text", "😈 Apply to All Rivals"],
    [`button[onclick="lvApplyStrategy('player')"]`, "text", "⭐ Team Cars"],

    // Live cars table
    ["#tab-live-memory > .card:last-of-type .card-header h3", "text", "📊 Live Telemetry Grid · Fuel / Tyre% / ERS / Live Quali Lap / Locks"],
    [`#tab-live-memory button[onclick="liveBatch('all_fresh_tyres')"]`, "text", "🛞 100% Fresh Tyres (All)"],
    [`#tab-live-memory button[onclick="pollLiveState(false)"]`, "text", "🔄 Refresh"],
    ["#lvCarsEmpty", "html",
      "No active live race session detected in RAM (<code>ARaceSimManager</code>).<br />" +
      "Enter any <b>Practice / Qualifying / Sprint / Race / Moments</b> session in <strong>F1 Manager 2024</strong> to see all 20/22 cars live!"],
    ["#lvCarsWrap thead tr", "html",
      "<th>Pos</th><th>Driver / Team</th><th>Speed / Status</th><th>Fuel kg &amp; 🔒</th>" +
      "<th>Tyre % &amp; 🔒</th><th>Temp °C</th><th>ERS % &amp; 🔒</th><th>Best Lap (Live Quali)</th><th>Live Actions</th>"],

    // AI Race Director Tab
    ["#aiGuardBanner > span:first-child", "html",
      "🛡️ <strong>Hard Guardrails Active:</strong> NEVER modifies weather · NEVER triggers Safety Car / VSC / Red Flag / Yellow Flag · Strictly rate-limits crashes &amp; lockups for realistic racing!"],
    ["#tab-ai-director .status-strip .metric-box:nth-child(1) .metric-label", "text", "AI Director Status"],
    ["#tab-ai-director .status-strip .metric-box:nth-child(2) .metric-label", "text", "Current Phase"],
    ["#tab-ai-director .status-strip .metric-box:nth-child(3) .metric-label", "text", "Major Incidents (Spin/Crash/DNF)"],
    ["#tab-ai-director .status-strip .metric-box:nth-child(4) .metric-label", "text", "Minor Mistakes (Lockup/RunWide)"],
    ["#tab-ai-director .grid-2 .card:nth-child(1) h3", "text", "🎬 Race Storyline Directive · Tell AI What You Want"],
    ["#tab-ai-director .grid-2 .card:nth-child(1) label", "text", "Plain-language request (updatable mid-race; AI automatically releases locks once battle phase starts)"],
    ["#aiDirectiveInput", "placeholder", "Example: George Russell starts outside P10 at Miami; boost him to catch my P1/P2 cars, then release all locks for a fair wheel-to-wheel battle!"],
    [`button[onclick="aiFillExample('russell')"]`, "text", "🏎️ Ex 1: Russell Fair Wheel-to-Wheel"],
    [`button[onclick="aiFillExample('hulkenberg')"]`, "text", "🏆 Ex 2: P19 Hülkenberg Victory"],
    [`button[onclick="aiFillExample('tight_battle')"]`, "text", "⚔️ Ex 3: Tight Top-5 Battle"],
    ["#btnAiStart", "text", "▶ Start Autonomous AI"],
    ["#btnAiStop", "text", "⏹ Stop AI"],
    ["#btnAiStep", "text", "⚡ Step Once Now"],
    ["#btnAiUpdateDir", "text", "📝 Update Directive"],
    ["#btnAiRelease", "text", "🔓 Release AI Controls"],
    ["#tab-ai-director .grid-2 .card:nth-child(2) h3", "text", "🔌 LLM API Setup & Incident Guardrails"],
    ["#tab-ai-director .grid-2 .card:nth-child(2) .card-header .muted", "text", "Key saved locally in config.json"],
    ["#btnAiSaveCfg", "text", "💾 Save Config"],
    ["#btnAiTest", "text", "🔌 Test API Connection"],
    ["#tab-ai-director > .card:last-of-type .card-header h3", "text", "🧠 Live AI Reasoning & Action Feed"],
    ["#btnAiRefresh", "text", "🔄 Refresh"],
    ["#btnAiClearLog", "text", "🧹 Clear Log"],
    ["#btnAiResetBudget", "text", "♻️ Reset Incident Budget"],

    // Driver Ability Editor & Cloning
    ["#driverAbilityCard .card-header h3", "html",
      '🌟 Driver Ability Editor &amp; Cross-Driver Cloning <span class="muted" style="font-weight:400;font-size:12px;">(All F1 / F2 / F3 / Affiliates / Free Agents, incl. Kimi Antonelli!)</span>'],
    ["#btnSaveDriverStats", "text", "✅ Save Target Driver"],
    ["#statDriverSearch", "placeholder", "🔍 Search target driver (e.g. Antonelli / Kimi / Verstappen...)"],
    ["#copySrcSearch", "placeholder", "🔍 Search source driver (e.g. Verstappen)"],
    ["#driverAbilityCard .clone-box-head span", "text", "🧬 Clone Another Driver's Abilities onto Target Driver (e.g. Copy Max Verstappen → Kimi Antonelli)"],
    ["#driverAbilityCard .clone-box .muted", "text", "Offset ±"],
    ["#btnCopyDriver", "text", "🧬 Copy Abilities → Target"],
    [`button[onclick="applyDriverPreset('2026_rookie_star')"]`, "text", "✨ 2026 Star Seat (~86)"],
    [`button[onclick="applyDriverPreset('2026_wdc_contender')"]`, "text", "🏆 2026 Contender (~91)"],
    [`button[onclick="applyDriverPreset('boost_plus5')"]`, "text", "📈 All +5"],
    [`button[onclick="applyDriverPreset('boost_plus10')"]`, "text", "🚀 All +10"],
    ["#btnMaxDriverStats", "text", "👑 Legend All 99"],

    // Offline Save Tabs headings & key controls
    ["#midSessionWarn1 .mid-alert-title", "text", "ℹ️ Current save is an HQ / Off-Track save"],
    ["#midSessionWarn1 .mid-alert-desc", "text", "Mid-session save edits require saving during an active race. Qualifying, pre-race fuel, funds, driver stats & calendar weather can be edited now."],
    ["#tab-qualifying > .card:first-of-type h3", "text", "⏱️ Qualifying Results Editor (Races_QualifyingResults)"],
    ["#btnSaveQuali", "text", "✅ Save Qualifying Order"],
    ["#btnSetPole", "text", "Set Pole P1 (Sync Q1/Q2/Q3)"],
    ["#btnClearAllPenalties", "text", "Clear All Penalties"],
    ["#btnAddPenalty", "text", "Add Penalty"],
    ["#tab-career .grid-2 .card:nth-child(1) h3", "text", "💰 Team Balance"],
    ["#tab-career .grid-2 .card:nth-child(2) h3", "text", "⚙️ Powertrain & Aero Parts Condition"],
    ["#btnRepairPlayerParts", "text", "🔧 Repair Team Parts to 100%"],
    ["#btnRepairAllParts", "text", "Repair All Teams to 100%"],
    ["#tab-career > .card:nth-of-type(1) h3", "text", "🌟 Driver Rating Editor (9 Core Attributes)"],
    ["#btnMaxDriverStats", "text", "✨ Max All 99"],
    ["#btnSaveDriverStats", "text", "Save Driver Stats"],
    ["#tab-career > .card:nth-of-type(2) h3", "text", "📅 Season Calendar Weather & Safety Car Chance"],
    ["#tab-backups .card-header h3", "text", "🛡️ Auto Backup Manager"],
    ["#btnRefreshBackups", "text", "Refresh Backups"],
    ["#tab-sql .sql-tables-card h3", "text", "Tables (317)"],
    ["#sqlTableFilter", "placeholder", "Filter table name (e.g. Save_Race...)"],
    ["#tab-sql .sql-editor-card h3", "text", "🛠️ SQLite Interactive Console"],
    ["#btnRunSql", "text", "▶ Execute SQL"],
    ["#sqlInput", "placeholder", "Enter SQL query or statement, e.g.: SELECT * FROM Save_RaceSimCars LIMIT 22;"],

    // Car Detail Modal
    ["#carModal .modal-body .form-grid-2:first-of-type .form-row:nth-child(1) label", "text", "Fuel (kg)"],
    ["#carModal .modal-body .form-grid-2:first-of-type .form-row:nth-child(2) label", "text", "ERS Battery (%)"],
    ["#carModal .section-sub:nth-of-type(1)", "text", "4-Wheel Tyre Remaining % (0~100%) & Temp"],
    ["#carModal .form-grid-5 .form-row:nth-child(1) label", "text", "Front-L FL%"],
    ["#carModal .form-grid-5 .form-row:nth-child(2) label", "text", "Front-R FR%"],
    ["#carModal .form-grid-5 .form-row:nth-child(3) label", "text", "Rear-L RL%"],
    ["#carModal .form-grid-5 .form-row:nth-child(4) label", "text", "Rear-R RR%"],
    ["#carModal .form-grid-5 .form-row:nth-child(5) label", "text", "Temp °C"],
    ["#carModal .section-sub:nth-of-type(2)", "text", "Aero & Chassis Damage (0=OK · 1=Minor · 2=Major · 3=Destroyed)"],
    ["#carModal .form-grid-2.mt-8 .form-row:nth-child(1) label", "text", "Time Penalty (s)"],
    ["#carModal .form-grid-2.mt-8 .form-row:nth-child(2) label", "text", "Position (RacePosition)"],
    ["#cmQuickCrash", "text", "💥 Crash Car Now"],
    ["#cmQuickRepair", "text", "💚 Full Repair"],
    ["#cmSaveBtn", "text", "Apply Changes"],
  ];

  // Checkbox label text nodes (keep <input> intact!)
  const CHECKBOX_LABEL_EN = [
    ["#liveAutoRefresh", " Auto-Sync (1s)"],
    ["#lvCrashDamage", " Destroy Front Wing & Suspension"],
    ["#lvPitReplaceFW", " Replace Front Wing"],
    ["#aiAllowInc", " Allow low-frequency lockup/spin/crash (off = pace & pit strategy only)"],
    ["#aiAutoRel", " Auto-release AI freezes & overrides on Stop"],
    ["#copyStatsChk", " Copy 9 Core Stats"],
    ["#copyGrowthChk", " Copy Improvability / Aggression / Marketability / Super License"],
    ["#copyMentChk", " Also Copy Mentality & Unspent XP"],
    ["#drvSuperLicense", " Has F1 Super License"],
  ];

  const snapshots = new Map();
  let snapshotTaken = false;

  function takeZhSnapshots() {
    if (snapshotTaken) return;
    snapshotTaken = true;
    for (const [sel, mode] of STATIC_EN) {
      const el = document.querySelector(sel);
      if (!el) continue;
      if (mode === "html") snapshots.set(sel + "::" + mode, el.innerHTML);
      else if (mode === "placeholder") snapshots.set(sel + "::" + mode, el.getAttribute("placeholder") || "");
      else if (mode === "title") snapshots.set(sel + "::" + mode, el.getAttribute("title") || "");
      else snapshots.set(sel + "::" + mode, el.textContent);
    }
    for (const [inpSel] of CHECKBOX_LABEL_EN) {
      const inp = document.querySelector(inpSel);
      if (inp && inp.parentElement) {
        const txtNodes = [...inp.parentElement.childNodes].filter((n) => n.nodeType === Node.TEXT_NODE);
        const orig = txtNodes.map((n) => n.textContent).join("");
        snapshots.set("CHK::" + inpSel, orig);
      }
    }
    // Tyre picker buttons (keep span.tyre-stock intact!)
    document.querySelectorAll("#lvPitTyrePicker .tyre-pick-btn").forEach((btn) => {
      const comp = btn.dataset.comp;
      if (btn.firstChild && btn.firstChild.nodeType === Node.TEXT_NODE) {
        snapshots.set("TYRE::" + comp, btn.firstChild.textContent);
      }
    });
  }

  const TYRE_PICK_EN = {
    "0": "⚪ Hard H ",
    "1": "🟡 Med M ",
    "2": "🔴 Soft S ",
    "3": "🟢 Inter I ",
    "4": "🔵 Wet W ",
  };

  function normLang(l) {
    return String(l || "").toLowerCase().startsWith("en") ? "en" : "zh";
  }

  const I18N = {
    lang: "zh",
    repoUrl: REPO_URL,
    isEn() {
      return this.lang === "en";
    },
    t(key, vars = {}) {
      const tbl = DICT[this.lang] || DICT.zh;
      let s = tbl[key] ?? DICT.zh[key] ?? key;
      for (const [k, v] of Object.entries(vars)) {
        s = s.replaceAll(`{${k}}`, String(v ?? ""));
      }
      return s;
    },
    applyPageI18n() {
      takeZhSnapshots();
      const en = this.isEn();
      document.documentElement.lang = en ? "en" : "zh-CN";
      document.title = this.t("page_title");

      const langBtn = document.getElementById("btnLangToggle");
      if (langBtn) {
        langBtn.textContent = this.t("lang_btn");
        langBtn.title = this.t("lang_btn_title");
      }

      for (const [sel, mode, enVal] of STATIC_EN) {
        const el = document.querySelector(sel);
        if (!el) continue;
        const val = en ? enVal : snapshots.get(sel + "::" + mode);
        if (val === undefined) continue;
        if (mode === "html") el.innerHTML = val;
        else if (mode === "placeholder") el.setAttribute("placeholder", val);
        else if (mode === "title") el.setAttribute("title", val);
        else el.textContent = val;
      }

      for (const [inpSel, enTxt] of CHECKBOX_LABEL_EN) {
        const inp = document.querySelector(inpSel);
        if (!inp || !inp.parentElement) continue;
        const lbl = inp.parentElement;
        const txtNodes = [...lbl.childNodes].filter((n) => n.nodeType === Node.TEXT_NODE);
        const targetTxt = en ? enTxt : (snapshots.get("CHK::" + inpSel) || enTxt);
        if (txtNodes.length) {
          txtNodes[txtNodes.length - 1].textContent = targetTxt;
        } else {
          lbl.appendChild(document.createTextNode(targetTxt));
        }
      }

      document.querySelectorAll("#lvPitTyrePicker .tyre-pick-btn").forEach((btn) => {
        const comp = btn.dataset.comp;
        if (btn.firstChild && btn.firstChild.nodeType === Node.TEXT_NODE) {
          btn.firstChild.textContent = en ? (TYRE_PICK_EN[comp] || "") : (snapshots.get("TYRE::" + comp) || "");
        }
      });

      // Refresh damage dropdowns in car modal
      const dmgOpts = [
        [0, this.t("dmg_0")],
        [1, this.t("dmg_1")],
        [2, this.t("dmg_2")],
        [3, this.t("dmg_3")],
      ];
      document.querySelectorAll(".dmg-sel").forEach((sel) => {
        const cur = sel.value || "0";
        sel.innerHTML = dmgOpts.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
        sel.value = cur;
      });
    },
    async init() {
      takeZhSnapshots();
      const params = new URLSearchParams(window.location.search);
      const qLang = params.get("lang");
      if (qLang) {
        this.lang = normLang(qLang);
        try { localStorage.setItem("f1m24_lang", this.lang); } catch (_) {}
      } else {
        try {
          const r = await fetch("/api/lang", { cache: "no-store" });
          if (r.ok) {
            const d = await r.json();
            if (d && d.lang) this.lang = normLang(d.lang);
          }
        } catch (_) {
          try {
            const saved = localStorage.getItem("f1m24_lang");
            if (saved) this.lang = normLang(saved);
          } catch (__) {}
        }
      }
      this.applyPageI18n();
      return this.lang;
    },
    async setLang(newLang) {
      this.lang = normLang(newLang);
      try { localStorage.setItem("f1m24_lang", this.lang); } catch (_) {}
      this.applyPageI18n();
      try {
        await fetch("/api/lang", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ lang: this.lang }),
        });
      } catch (_) {}
      if (typeof window.onLangChanged === "function") {
        window.onLangChanged(this.lang);
      }
    },
  };

  window.I18N = I18N;
})();
