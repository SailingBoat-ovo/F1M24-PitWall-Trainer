"""Bilingual (Simplified Chinese / English) localization, config persistence & open-source metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

REPO_URL = "https://github.com/SailingBoat-ovo/F1M24-PitWall-Trainer"
LICENSE_NAME = "GNU General Public License v3.0 (GPL-3.0)"
LICENSE_URL = "https://www.gnu.org/licenses/gpl-3.0.html"
APP_VERSION = "1.0.0"

SUPPORTED_LANGS = ("zh", "en")


def normalize_lang(lang: str | None) -> str:
    if not lang:
        return "zh"
    s = str(lang).strip().lower()
    if s.startswith("en"):
        return "en"
    return "zh"


def load_saved_lang(trainer_root: Path) -> str:
    cfg = trainer_root / "config.json"
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            return normalize_lang(data.get("lang"))
        except Exception:
            pass
    return "zh"


def save_lang(trainer_root: Path, lang: str) -> str:
    norm = normalize_lang(lang)
    cfg = trainer_root / "config.json"
    data = {}
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
    data["lang"] = norm
    try:
        cfg.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return norm


# ---------------------------------------------------------------------------
# Overlay HUD Bilingual Strings
# ---------------------------------------------------------------------------
HUD_STRINGS: Dict[str, Dict[str, str]] = {
    "zh": {
        "pill_title": "F1M24 修改器 [F9]",
        "pill_wait_game": "F1M24 等待游戏 [F9]",
        "pill_wait_race": "F1M24 等待比赛 [F9]",
        "pill_expand": "展开",
        "hdr_wait_exe": "⚪ 等待 F1Manager24.exe ...",
        "hdr_no_exe": "⚪ 未检测到 F1Manager24.exe",
        "hdr_attached_wait": "🟡 已附加 PID {pid} · 等待进赛道",
        "meta_default": "阶段: --  |  旗帜: 绿旗  |  锁值: 0",
        "meta_menu": "游戏在主菜单/总部，进入练习/排位/正赛/精彩瞬间后自动同步",
        "meta_wait_hint": "启动游戏后自动附加",
        "btn_rescan": "🔄 重扫",
        "fs_banner": "💡 检测到游戏为独占全屏，切换无边框全屏后浮窗可无缝置顶！",
        "fs_switch": "一键切换",
        "tab_race": "🚦赛会",
        "tab_strategy": "🔧进站/策略",
        "tab_cars": "🏎️改值",
        "tab_weather": "🌦️天气",
        "tab_settings": "⚙️设置",
        "toast_default": "⚡ 快捷键 F9 / Insert 展开收起 · 拖拽顶栏可移动浮窗",
        # Race tab
        "rc_title": "🚦 实时赛会控制 (下一帧立刻生效)",
        "btn_red_flag": "🟥 立刻触发红旗",
        "btn_sc": "🟨 立刻召唤安全车",
        "btn_vsc": "🟧 召唤虚拟安全车",
        "btn_dyellow": "⚠️ 立刻出示双黄旗",
        "btn_end_sc": "🏁 安全车本圈撤回",
        "btn_end_vsc": "⏱️ 立即结束 VSC",
        "btn_green": "🟩 清除全部旗帜 · 恢复绿旗",
        "inc_title": "💥 实时指定车手撞车 / 失控 / 修车",
        "wait_enter_race": "等待进入比赛...",
        "lbl_cascade": "联动:",
        "casc_none": "自然判定",
        "casc_sc": "同步出安全车",
        "casc_rf": "同步出红旗",
        "casc_vsc": "同步出VSC",
        "chk_dmg": "前翼/悬挂损毁",
        "btn_crash_dnf": "💥 撞车退赛 (DNF)",
        "btn_spin": "🌀 实时打滑 (Spin)",
        "btn_lockup": "🔥 刹车锁死 (Lockup)",
        "btn_run_wide": "↪️ 冲出赛道 (RunWide)",
        "btn_clear_inc": "💚 实时修车/解除事故",
        "preset_title": "⚡ 一键实时预设 & 后台 0.2s 数值锁定",
        "btn_freeze_all": "🔒 本队全项无限锁定",
        "btn_clear_freeze": "🔓 解除全部数值锁定",
        "btn_god_mode": "🛡️ 本队立刻满油满胎",
        "btn_chaos": "🌪️ 领跑前二撞车+SC",
        "btn_ai_fuel": "⛽ 对手全员抽空油量",
        "btn_ai_tyres": "🔥 对手全员 5% 爆胎",
        # Strategy tab
        "st_sel_title": "🎯 选择要指挥的车手 (所有车队均可指挥)",
        "st_all_auto": "全员游戏AI自动",
        "st_ov_badge": "⚡ 策略接管 {ov} · 进站指令 {pit}",
        "st_default_info": "不动任何选项 = 100% 游戏自带 AI 自动决策",
        "btn_car_auto": "🤖 该车恢复AI自动",
        "btn_all_auto": "🤖 全场恢复AI自动",
        "st_pit_title": "🏁 进站换胎指令 (进站后自动交还游戏AI)",
        "chk_pit_fw": "换前翼",
        "btn_box_now": "🏁 本圈进站 (Box Now)",
        "btn_cancel_pit": "❌ 取消进站",
        "btn_ai_box": "😈 全部对手进站换此胎",
        "btn_ai_cancel_pit": "🛑 取消全部对手进站",
        "st_strat_title": "⚙️ 轮胎 / 油量 / ERS / DRS 策略 (选「游戏自动」即不干预)",
        "lbl_st_tyre": "轮胎推进",
        "lbl_st_fuel": "燃油模式",
        "lbl_st_ers": "ERS 策略",
        "lbl_st_drs": "DRS 控制",
        "lbl_st_assist": "ERS 攻防辅助",
        "lbl_st_ot": "超车风险",
        "lbl_st_def": "防守策略",
        "lbl_st_air": "洁净空气",
        "lbl_st_kerbs": "避开路肩",
        "lbl_st_tm": "队友指令",
        "btn_apply_car": "⚡ 应用到此车手",
        "btn_apply_ai": "😈 批量应用到全部对手",
        # Cars tab
        "chk_only_player": "只看本队",
        "btn_all_fresh": "🛞 全员100%新胎",
        "cars_hdr": "名次  车手       油kg  胎%   ERS%  最快圈",
        "lbl_sel_car_hint": "选中上方任意车手即可实时修改：",
        "lbl_sel_car": "已选中：P{pos} {name} ({team})",
        "lbl_fuel": "油量 kg",
        "lbl_tyre_pct": "轮胎 %",
        "lbl_tyre_temp": "胎温 °C",
        "lbl_ers_pct": "ERS %",
        "btn_apply_vals": "⚡ 应用数值",
        "btn_freeze_car": "🔒 锁油/胎/ERS",
        "btn_quick_crash": "💥 撞车",
        "btn_quick_repair": "💚 修满",
        "lbl_quali_lap": "排位圈速:",
        "btn_set_lap": "⏱️ 实时改圈重排",
        # Weather tab
        "w_title": "🌦️ 实时赛道天气立即切换 (直连 FWeatherManager)",
        "w_now_default": "当前实时天气：--",
        "w_now": "当前: {w} · 雨量 {rain} · 积水 {water}mm · 赛道 {trk}°C",
        "btn_w_sun": "☀️ 立刻转晴 · 干地 (0mm)",
        "btn_w_light": "🌦️ 立刻小雨 · 半雨胎 (1.8mm)",
        "btn_w_mod": "🌧️ 立刻中雨 · 湿滑 (3.8mm)",
        "btn_w_heavy": "⛈️ 立刻暴雨 · 全雨胎 (6.0mm)",
        "w_custom_lbl": "自定义天气参数：",
        "lbl_w_rain": "降雨(0-1)",
        "lbl_w_water": "积水(mm)",
        "lbl_w_trk": "赛温°C",
        "lbl_w_air": "气温°C",
        "btn_w_apply": "⚡ 立即应用自定义实时天气",
        # Settings tab
        "set_title": "🪟 游戏内浮窗设置",
        "lbl_alpha": "浮窗不透明度:",
        "lbl_lang": "界面语言 / Language:",
        "chk_only_game": "仅在游戏窗口处于前台时显示浮窗 (切回桌面自动隐藏)",
        "chk_autostart": "⚡ 随游戏自动启动 (开 F1 Manager 2024 自动弹出浮窗，关游戏自动退出)",
        "btn_redock": "📌 吸附到游戏右上角",
        "btn_borderless": "🖥️ 设为无边框全屏",
        "btn_open_web": "🌐 打开网页完整版 (改资金 / 车手9属性 / 赛后排位 / SQL / 备份)",
        "btn_quit": "⏻ 完全关闭修改器与后台服务",
        "hk_title": "⌨️ 游戏内全局快捷键 (无需切出游戏)",
        "hk_toggle": "展开 / 收起游戏内悬浮修改器",
        "hk_rf": "立刻触发红旗 (Red Flag)",
        "hk_sc": "立刻召唤实体安全车 (SC)",
        "hk_freeze": "一键开关本队全项无限锁定",
        "lbl_gpl": "GPL-3.0 开源 · github.com/SailingBoat-ovo/F1M24-PitWall-Trainer",
        # Toasts
        "toast_redock": "📌 已将浮窗重新吸附至游戏窗口右上角！",
        "toast_scanning": "🔍 正在扫描 F1Manager24.exe 实时内存...",
        "toast_locked": "🟢 已锁定比赛内存 @ {addr} ({ms} ms)",
        "toast_wait_track": "🟡 已附加 PID {pid}，进入比赛赛道后将自动同步",
        "toast_pick_car": "⚠️ 请先进入比赛并选择目标车手！",
        "toast_pick_row": "⚠️ 请先在上方车手列表中点选一位车手！",
        "toast_bad_num": "⚠️ 请输入有效数字！",
        "toast_pick_strat": "ℹ️ 请至少先将一项策略从「游戏自动」改为具体模式，再批量应用！",
        "toast_open_web": "🌐 已打开网页完整版修改器！",
        "toast_lang_switched": "🌐 界面语言已切换为简体中文！",
        "green_flag_short": "绿旗",
        "tyre_h": "硬H",
        "tyre_m": "中M",
        "tyre_s": "软S",
        "tyre_i": "半雨I",
        "tyre_w": "全雨W",
        "tag_pit": "进站",
        "tag_ov": "接管",
        "st_ai_auto": "🤖游戏AI自动",
        "st_ov_n": "⚡已接管{n}项",
        "st_box_to": "🏁指令进站→{comp}",
        "meta_line": "时间 {t:.0f}s | {sc} | 旗帜: {flags} | 🔒{frz}{ov}{pit}",
    },
    "en": {
        "pill_title": "F1M24 Trainer [F9]",
        "pill_wait_game": "F1M24 Waiting [F9]",
        "pill_wait_race": "F1M24 Menu [F9]",
        "pill_expand": "Open",
        "hdr_wait_exe": "⚪ Waiting for F1Manager24.exe ...",
        "hdr_no_exe": "⚪ F1Manager24.exe Not Running",
        "hdr_attached_wait": "🟡 Attached PID {pid} · Enter Session",
        "meta_default": "Stage: --  |  Flag: Green  |  Locks: 0",
        "meta_menu": "In menu/HQ — auto-syncs when entering Race/Quali/Practice/Moments",
        "meta_wait_hint": "Launch game to auto-attach",
        "btn_rescan": "🔄 Scan",
        "fs_banner": "💡 Exclusive Fullscreen detected. Switch to Borderless for seamless overlay!",
        "fs_switch": "Fix Now",
        "tab_race": "🚦Race",
        "tab_strategy": "🔧Pit/Strat",
        "tab_cars": "🏎️Cars",
        "tab_weather": "🌦️Weather",
        "tab_settings": "⚙️Setup",
        "toast_default": "⚡ Hotkeys F9 / Insert to toggle · Drag header to move",
        # Race tab
        "rc_title": "🚦 Live Race Control (Next-Frame Effect)",
        "btn_red_flag": "🟥 Trigger Red Flag",
        "btn_sc": "🟨 Deploy Safety Car",
        "btn_vsc": "🟧 Deploy VSC",
        "btn_dyellow": "⚠️ Double Yellow Flag",
        "btn_end_sc": "🏁 SC In This Lap",
        "btn_end_vsc": "⏱️ End VSC Now",
        "btn_green": "🟩 Clear All Flags · Green Flag",
        "inc_title": "💥 Live Driver Incident / Crash / Repair",
        "wait_enter_race": "Waiting for active session...",
        "lbl_cascade": "Cascade:",
        "casc_none": "Natural RC",
        "casc_sc": "+ Safety Car",
        "casc_rf": "+ Red Flag",
        "casc_vsc": "+ VSC",
        "chk_dmg": "Destroy FW/Susp",
        "btn_crash_dnf": "💥 Crash + DNF",
        "btn_spin": "🌀 Live Spin",
        "btn_lockup": "🔥 Lockup",
        "btn_run_wide": "↪️ Run Wide",
        "btn_clear_inc": "💚 Repair / Clear Incident",
        "preset_title": "⚡ One-Click Presets & 0.2s Value Lock",
        "btn_freeze_all": "🔒 Lock Player Team All",
        "btn_clear_freeze": "🔓 Unlock All Values",
        "btn_god_mode": "🛡️ Player Full Fuel/Tyres",
        "btn_chaos": "🌪️ Top-2 AI Crash + SC",
        "btn_ai_fuel": "⛽ Drain All AI Fuel",
        "btn_ai_tyres": "🔥 Wear AI Tyres to 5%",
        # Strategy tab
        "st_sel_title": "🎯 Target Driver (All 20/22 Cars Supported)",
        "st_all_auto": "All Native AI Auto",
        "st_ov_badge": "⚡ Overrides {ov} · Pit Orders {pit}",
        "st_default_info": "Untouched = 100% Native Game AI (Zero Writes)",
        "btn_car_auto": "🤖 Reset Car to AI",
        "btn_all_auto": "🤖 Reset Grid to AI",
        "st_pit_title": "🏁 Pit Stop & Tyre Call (Auto-Releases on Pit Entry)",
        "chk_pit_fw": "New FW",
        "btn_box_now": "🏁 Box This Lap",
        "btn_cancel_pit": "❌ Cancel Pit",
        "btn_ai_box": "😈 Box All AI onto Compound",
        "btn_ai_cancel_pit": "🛑 Cancel AI Pits",
        "st_strat_title": "⚙️ Tyre / Fuel / ERS / DRS (AI Auto = Untouched)",
        "lbl_st_tyre": "Tyre Pace",
        "lbl_st_fuel": "Fuel Mode",
        "lbl_st_ers": "ERS Mode",
        "lbl_st_drs": "DRS Override",
        "lbl_st_assist": "ERS Assist",
        "lbl_st_ot": "Overtake Risk",
        "lbl_st_def": "Defence Mode",
        "lbl_st_air": "Clean Air",
        "lbl_st_kerbs": "Avoid Kerbs",
        "lbl_st_tm": "Team Orders",
        "btn_apply_car": "⚡ Apply to Driver",
        "btn_apply_ai": "😈 Apply to All AI",
        # Cars tab
        "chk_only_player": "My Team Only",
        "btn_all_fresh": "🛞 All 100% Tyres",
        "cars_hdr": "Pos  Driver     Fuel  Tyre  ERS%  Best Lap",
        "lbl_sel_car_hint": "Select any driver above to edit live:",
        "lbl_sel_car": "Selected: P{pos} {name} ({team})",
        "lbl_fuel": "Fuel kg",
        "lbl_tyre_pct": "Tyre %",
        "lbl_tyre_temp": "Temp °C",
        "lbl_ers_pct": "ERS %",
        "btn_apply_vals": "⚡ Apply Values",
        "btn_freeze_car": "🔒 Lock Car",
        "btn_quick_crash": "💥 Crash",
        "btn_quick_repair": "💚 Max",
        "lbl_quali_lap": "Best Lap:",
        "btn_set_lap": "⏱️ Set Lap & Re-Sort",
        # Weather tab
        "w_title": "🌦️ Live Track Weather (Direct FWeatherManager)",
        "w_now_default": "Live Weather: --",
        "w_now": "Now: {w} · Rain {rain} · Water {water}mm · Track {trk}°C",
        "btn_w_sun": "☀️ Dry & Sunny (0mm)",
        "btn_w_light": "🌦️ Light Rain · Inter (1.8mm)",
        "btn_w_mod": "🌧️ Moderate Rain (3.8mm)",
        "btn_w_heavy": "⛈️ Heavy Rain · Wet (6.0mm)",
        "w_custom_lbl": "Custom Weather Parameters:",
        "lbl_w_rain": "Rain(0-1)",
        "lbl_w_water": "Water(mm)",
        "lbl_w_trk": "Track°C",
        "lbl_w_air": "Air°C",
        "btn_w_apply": "⚡ Apply Custom Live Weather",
        # Settings tab
        "set_title": "🪟 In-Game Overlay Settings",
        "lbl_alpha": "Overlay Opacity:",
        "lbl_lang": "Language / 界面语言:",
        "chk_only_game": "Show overlay only when game window is focused",
        "chk_autostart": "⚡ Auto-start with F1 Manager 2024 (auto-exits when game closes)",
        "btn_redock": "📌 Dock Top-Right",
        "btn_borderless": "🖥️ Set Borderless",
        "btn_open_web": "🌐 Open Web Pit-Wall Full Edition (Career / Stats / Grid / SQL)",
        "btn_quit": "⏻ Exit Trainer & Background Server",
        "hk_title": "⌨️ Global In-Game Hotkeys",
        "hk_toggle": "Expand / Collapse In-Game Overlay HUD",
        "hk_rf": "Trigger Live Red Flag",
        "hk_sc": "Deploy Live Safety Car (SC)",
        "hk_freeze": "Toggle Player Team Full Lock",
        "lbl_gpl": "GPL-3.0 Open Source · github.com/SailingBoat-ovo/F1M24-PitWall-Trainer",
        # Toasts
        "toast_redock": "📌 Re-docked overlay to game window top-right!",
        "toast_scanning": "🔍 Scanning F1Manager24.exe live memory...",
        "toast_locked": "🟢 Locked ARaceSimManager @ {addr} ({ms} ms)",
        "toast_wait_track": "🟡 Attached PID {pid} — waiting for active race session",
        "toast_pick_car": "⚠️ Enter a session and pick a driver first!",
        "toast_pick_row": "⚠️ Select a driver from the list above first!",
        "toast_bad_num": "⚠️ Please enter valid numeric values!",
        "toast_pick_strat": "ℹ️ Change at least one strategy from AI Auto before batch apply!",
        "toast_open_web": "🌐 Opened Web Pit-Wall Full Edition!",
        "toast_lang_switched": "🌐 Switched interface language to English!",
        "green_flag_short": "Green",
        "tyre_h": "Hard",
        "tyre_m": "Med",
        "tyre_s": "Soft",
        "tyre_i": "Inter",
        "tyre_w": "Wet",
        "tag_pit": "PIT",
        "tag_ov": "OV",
        "st_ai_auto": "🤖 Native AI Auto",
        "st_ov_n": "⚡ {n} Overridden",
        "st_box_to": "🏁 Box→{comp}",
        "meta_line": "T {t:.0f}s | {sc} | Flag: {flags} | 🔒{frz}{ov}{pit}",
    },
}

HUD_STRAT_CHOICES: Dict[str, Dict[str, list]] = {
    "zh": {
        "tyre_strategy": [("auto", "🤖 游戏自动"), ("0", "全力推胎"), ("1", "激进"), ("2", "标准"), ("3", "轻踩"), ("4", "省胎")],
        "fuel_strategy": [("auto", "🤖 游戏自动"), ("0", "推油"), ("1", "标准"), ("2", "省油")],
        "ers_strategy": [("auto", "🤖 游戏自动"), ("2", "全力部署"), ("0", "中性"), ("1", "回收充电"), ("3", "保电")],
        "drs_mode": [("auto", "🤖 游戏自动"), ("force_open", "⚡ 强制常开DRS"), ("force_off", "🚫 强制禁用DRS")],
        "ers_assist": [("auto", "🤖 游戏自动"), ("1", "开启攻防辅助"), ("0", "关闭攻防辅助")],
        "overtake_strategy": [("auto", "🤖 游戏自动"), ("0", "高风险超车"), ("1", "标准超车"), ("2", "低风险超车")],
        "defence_strategy": [("auto", "🤖 游戏自动"), ("0", "压车阻挡"), ("1", "强硬防守"), ("2", "守线防守")],
        "avoid_dirty_air": [("auto", "🤖 游戏自动"), ("1", "开启避脏空气"), ("0", "关闭")],
        "avoid_kerbs": [("auto", "🤖 游戏自动"), ("1", "开启避路肩"), ("0", "关闭")],
        "allow_teammate_past": [("auto", "🤖 游戏自动"), ("1", "允许让队友过"), ("0", "不让队友过")],
    },
    "en": {
        "tyre_strategy": [("auto", "🤖 AI Auto"), ("0", "Attack"), ("1", "Aggressive"), ("2", "Standard"), ("3", "Light"), ("4", "Conserve")],
        "fuel_strategy": [("auto", "🤖 AI Auto"), ("0", "Push"), ("1", "Balanced"), ("2", "Conserve")],
        "ers_strategy": [("auto", "🤖 AI Auto"), ("2", "Deploy"), ("0", "Neutral"), ("1", "Harvest"), ("3", "Top Up")],
        "drs_mode": [("auto", "🤖 AI Auto"), ("force_open", "⚡ Force Open DRS"), ("force_off", "🚫 Disable DRS")],
        "ers_assist": [("auto", "🤖 AI Auto"), ("1", "Assist On"), ("0", "Assist Off")],
        "overtake_strategy": [("auto", "🤖 AI Auto"), ("0", "High Risk"), ("1", "Medium"), ("2", "Low Risk")],
        "defence_strategy": [("auto", "🤖 AI Auto"), ("0", "Hold Behind"), ("1", "Always Defend"), ("2", "Racing Line")],
        "avoid_dirty_air": [("auto", "🤖 AI Auto"), ("1", "Avoid Dirty Air"), ("0", "Off")],
        "avoid_kerbs": [("auto", "🤖 AI Auto"), ("1", "Avoid Kerbs"), ("0", "Off")],
        "allow_teammate_past": [("auto", "🤖 AI Auto"), ("1", "Don't Fight TM"), ("0", "Fight TM")],
    },
}
