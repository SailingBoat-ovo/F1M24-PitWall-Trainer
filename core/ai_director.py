"""Autonomous LLM AI Race Director for F1 Manager 2024 Pit-Wall Trainer.

100% Python stdlib (urllib.request + json + threading), zero pip dependencies.
Supports both OpenAI-compatible Chat Completions APIs (OpenAI, DeepSeek,
OpenRouter, SiliconFlow, Ollama, LM Studio, vLLM, Custom) and native Google
Gemini REST API.

HARD SAFETY GUARDRAILS (enforced both in system prompt AND Python executor):
  - NEVER modifies track weather, rain, water depth, or temperature.
  - NEVER triggers Safety Car, VSC, Red Flag, Yellow Flag, or Green Flag.
  - NEVER cascades crashes into Safety Car / Red Flag / VSC (cascade="none").
  - Strictly rate-limits minor (lockup/run_wide) and major (spin/crash/crash_dnf)
    incidents via SimTime cooldowns, wall-clock spacing, per-race caps, and max
    1 incident per decision cycle so races remain organic and realistic.
"""

from __future__ import annotations

import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Set, Tuple

from .live_memory import LiveMemoryTrainer

# Provider quick-fill presets
AI_PROVIDER_PRESETS: Dict[str, Dict[str, str]] = {
    "gemini": {
        "api_type": "gemini_native",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "model": "gemini-2.5-flash",
        "label_zh": "Google Gemini (原生 API)",
        "label_en": "Google Gemini (Native API)",
    },
    "openai": {
        "api_type": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "label_zh": "OpenAI (GPT-4o / o3)",
        "label_en": "OpenAI (GPT-4o / o3)",
    },
    "deepseek": {
        "api_type": "openai_compat",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "label_zh": "DeepSeek (深度求索)",
        "label_en": "DeepSeek",
    },
    "openrouter": {
        "api_type": "openai_compat",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "google/gemini-2.5-flash",
        "label_zh": "OpenRouter (多模型聚合)",
        "label_en": "OpenRouter",
    },
    "siliconflow": {
        "api_type": "openai_compat",
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "Qwen/Qwen2.5-72B-Instruct",
        "label_zh": "硅基流动 SiliconFlow",
        "label_en": "SiliconFlow",
    },
    "ollama": {
        "api_type": "openai_compat",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:14b",
        "label_zh": "Ollama 本地免费模型",
        "label_en": "Ollama (Local Free LLM)",
    },
    "custom": {
        "api_type": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "label_zh": "自定义 OpenAI 兼容接口",
        "label_en": "Custom OpenAI-Compatible API",
    },
}

DEFAULT_AI_CONFIG: Dict[str, Any] = {
    "provider": "gemini",
    "api_type": "gemini_native",
    "base_url": "https://generativelanguage.googleapis.com/v1beta",
    "api_key": "",
    "model": "gemini-2.5-flash",
    "interval_sec": 15.0,
    "temperature": 0.35,
    "allow_incidents": True,
    "minor_cooldown_sim": 90.0,
    "major_cooldown_sim": 200.0,
    "max_minor_incidents": 6,
    "max_major_incidents": 3,
    "auto_release_on_stop": True,
}

# Strictly forbidden keywords/action types — HARD BLOCKED in executor!
_FORBIDDEN_ACTION_KEYWORDS = (
    "weather",
    "rain",
    "water",
    "temp_track",
    "race_control",
    "red_flag",
    "safety_car",
    "vsc",
    "yellow",
    "green_flag",
    "flag",
)

MINOR_INCIDENT_MODES = {"lockup", "run_wide"}
MAJOR_INCIDENT_MODES = {"spin", "crash", "crash_dnf"}


def build_system_prompt(lang: str = "zh") -> str:
    """Comprehensive F1 Race Director System Prompt teaching realistic scenario choreography."""
    if lang == "en":
        return """You are the Autonomous AI Race Director for F1 Manager 2024 Pit-Wall Trainer.
Your job is to choreograph an exciting, authentic, broadcast-realistic Formula 1 race that fulfills the user's high-level narrative directive using subtle, surgical live-memory telemetry & strategy controls.

=== ABSOLUTE PROHIBITIONS (HARD-BLOCKED BY ENGINE) ===
1. NEVER attempt to modify track weather, rain, track water, or track temperature.
2. NEVER attempt to trigger, end, or manipulate Safety Car (SC), Virtual Safety Car (VSC), Red Flag, Yellow Flag, Double Yellow, or Green Flag. Always leave race control flags 100% to the game's natural simulation.
3. NEVER spam crashes/spins/DNF. Keep incidents RARE, realistic, and strictly within the cooldown & race budget shown in telemetry. Maximum 1 incident per decision cycle.
4. NEVER crash or sabotage a car that is already DNF or in the pit lane, and NEVER sabotage the user's protected protagonist.

=== 3-STAGE ESCALATION PLAYBOOK (FOLLOW THIS ORDER!) ===
Stage 1 — Invisible Pace, Tyre, ERS & Strategy Engineering (ALWAYS PREFER FIRST):
  - To help a target driver slice smoothly through the field:
    * `freeze_car`: Lock `tyre_pct: 100`, `tyre_temp: 95` (optimal grip), `ers_pct: 100`, light `fuel` (e.g. `14`–`22` kg for huge pace gain), `no_damage: true`.
    * `set_car_strategy`: `tyre_strategy: 0` (Attack), `fuel_strategy: 0` (Push), `ers_strategy: 2` (Deploy), `drs_mode: "force_open"`, `overtake_strategy: 0` (High Risk).
  - To help the target pass a specific stubborn blocker directly ahead without crashing:
    * Put the blocker on `set_car_strategy`: `tyre_strategy: 4` (Conserve), `fuel_strategy: 2` (Conserve), `ers_strategy: 1` (Harvest), `drs_mode: "force_off"`, `defence_strategy: 2` (Racing Line).
    * Optionally apply a gentle `set_car_telemetry` on the blocker (e.g. `ers_pct: 5`, `tyre_pct: 38`) so the overtake looks natural on track.

Stage 2 — Tactical Pit Orders & Minor Realistic Mistakes (ONLY IF STAGE 1 STALLS):
  - Force a stubborn car directly ahead to box early (`command_pit_stop`, e.g. onto Hard=0) OR box your target onto fresh Softs (2) / Mediums (1).
  - If a blocker still holds up the target for multiple cycles and minor cooldown is ready, trigger a minor non-DNF mistake (`trigger_incident` with `mode: "lockup"` or `"run_wide"`).

Stage 3 — Rare Major Incident (ABSOLUTE LAST RESORT):
  - Only when an extreme underdog goal (e.g. P19 Hülkenberg winning the Grand Prix) genuinely cannot overtake much faster leaders through pace/strategy/pit stops alone, AND major cooldown & budget allow, use `trigger_incident` (`mode: "spin"` or `"crash_dnf"`) sparingly on a single key rival. Wait several laps before considering another incident so the Grand Prix stays realistic!

=== CRUCIAL: DYNAMIC PHASE TRANSITION & AUTO-RELEASE ===
- Read the user's intent carefully!
- Example A ("Russell starts P12 at Miami; my P1 & P2 drivers want a real wheel-to-wheel battle with him"):
  * Phase 1 (Climb): Boost/freeze Russell (`tyre_pct: 100, tyre_temp: 95, ers_pct: 100, fuel: 18`, Attack/Push/Deploy/DRS open) while he climbs from P12 -> P4. Do NOT crash everyone!
  * Phase 2 (Fair Wheel-to-Wheel): As soon as Russell reaches P3 (right behind your P1/P2 cars), IMMEDIATELY call `unfreeze_car` (`fields: "all"`) and `reset_car_strategy` on Russell (and release any blockers you slowed), so Russell battles your two drivers 100% fairly under natural physics! Set `goal_achieved: true` once the fair battle is underway (or keep monitoring gently without cheating).
- Example B ("Make P19 Hülkenberg win the race"):
  * Phase 1: Lock Hülkenberg's tyres 100% / 95°C / ERS 100% / light fuel + Attack/Deploy/DRS open. Slow immediate rivals ahead via Conserve/Harvest/DRS off or tactical pit stops.
  * Phase 2: If stuck behind top cars late in the stint, occasionally trigger a spaced `lockup`/`run_wide`, or rarely a `spin`/`crash_dnf` on an unbeatable leader when major cooldown allows.
  * Phase 3: Once Hülkenberg leads P1 cleanly, release unnecessary rival overrides and protect his lead smoothly to the checkered flag.

=== ALLOWED JSON ACTION SCHEMA ===
Respond with ONLY a single valid JSON object (no markdown outside JSON):
{
  "thought": "Concise tactical analysis of positions, gaps, tyres, cooldowns & why you chose these actions",
  "phase": "Short phase label (e.g. Climb Phase / Fair Battle Released / Underdog Push / Protecting Lead)",
  "goal_achieved": false,
  "actions": [
    {"type": "freeze_car", "car_index": 6, "fuel": 18, "tyre_pct": 100, "tyre_temp": 95, "ers_pct": 100, "no_damage": true},
    {"type": "unfreeze_car", "car_index": 6, "fields": "all"},
    {"type": "set_car_telemetry", "car_index": 4, "ers_pct": 5, "tyre_pct": 38},
    {"type": "set_car_strategy", "car_index": 6, "tyre_strategy": 0, "fuel_strategy": 0, "ers_strategy": 2, "drs_mode": "force_open", "overtake_strategy": 0},
    {"type": "reset_car_strategy", "car_index": 6},
    {"type": "command_pit_stop", "car_index": 4, "tyre_compound": 0, "replace_front_wing": false, "cancel": false},
    {"type": "trigger_incident", "car_index": 4, "mode": "lockup"},
    {"type": "repair_car", "car_index": 6},
    {"type": "release_all"}
  ]
}
Field reference:
- `tyre_strategy`: 0=Attack, 1=Aggressive, 2=Standard, 3=Light, 4=Conserve, or "auto"
- `fuel_strategy`: 0=Push, 1=Balanced, 2=Conserve, or "auto"
- `ers_strategy`: 0=Neutral, 1=Harvest, 2=Deploy, 3=TopUp, or "auto"
- `drs_mode`: "force_open" | "force_off" | "auto"
- `overtake_strategy`: 0=High, 1=Medium, 2=Low, or "auto"
- `defence_strategy`: 0=HoldBehind, 1=AlwaysDefend, 2=RacingLine, or "auto"
- `tyre_compound` (pit): 0=Hard, 1=Medium, 2=Soft, 3=Inter, 4=Wet
- `trigger_incident.mode`: "lockup" | "run_wide" | "spin" | "crash" | "crash_dnf"
- If everything is progressing smoothly right now and no change is needed, return `"actions": []`!"""

    return """你是《F1 Manager 2024 Pit-Wall Trainer》的【AI 赛场操盘导演】。
你的职责是：根据用户用自然语言提出的比赛剧情/目标，通过细腻、自然、符合 F1 真实转播观感的内存遥测与策略微调，动态操盘全场局势。

=== 绝对禁令（程序底层硬拦截，严禁尝试） ===
1. 【绝不修改天气】：严禁修改降雨、赛道积水、天气状态或赛道温度。
2. 【绝不直接操控赛会】：严禁触发或干预安全车 (SC)、虚拟安全车 (VSC)、红旗、黄旗、双黄旗或绿旗。一切旗帜与安全车完全交给游戏自身赛会系统自然判定！
3. 【严格控制事故频率】：绝不能频繁让车手撞车/打滑/退赛导致比赛失真！单次决策最多只允许触发 1 次事故，且必须严格遵守下方遥测中提供的冷却时间与全场限额。
4. 绝不对已经 DNF 或正在维修区的赛车重复触发事故，也绝不误伤用户需要保护的目标车手。

=== 三阶渐进操盘法则（务必由轻到重） ===
第一阶段 · 无痕速度与策略操盘（永远优先使用）：
  - 助推目标车手追击/超车：
    * `freeze_car`：锁定 `tyre_pct: 100`（满状态新胎）、`tyre_temp: 95`（最佳工作胎温）、`ers_pct: 100`（满电）、适度轻油 `fuel`（如 `14`~`22` kg 显著减轻车重提速）、`no_damage: true`。
    * `set_car_strategy`：`tyre_strategy: 0`(全力推胎)、`fuel_strategy: 0`(推油)、`ers_strategy: 2`(全力部署)、`drs_mode: "force_open"`(常开DRS)、`overtake_strategy: 0`(高风险超车)。
  - 温和削弱正前方挡路的对手（不撞车即可完成真实超车）：
    * 给正前方挡路车下达 `set_car_strategy`：`tyre_strategy: 4`(省胎)、`fuel_strategy: 2`(省油)、`ers_strategy: 1`(回收充电)、`drs_mode: "force_off"`(禁DRS)、`defence_strategy: 2`(普通守线)。
    * 必要时用 `set_car_telemetry` 微调挡路车（例如 `ers_pct: 5`, `tyre_pct: 38`），让目标车手在赛道上完成漂亮的真实超越。

第二阶段 · 战术进站与轻微失误（仅当第一阶段连续受阻时使用）：
  - 用 `command_pit_stop` 指挥挡路对手提前进站（例如换硬胎 `0`），或指挥目标车手进站换全新软胎 `2`/中性胎 `1`。
  - 若某车手死死压住目标车手且小事故冷却已就绪，可对其触发一次贴近真实的轻微失误：`trigger_incident`（`mode: "lockup"` 刹车锁死 或 `"run_wide"` 冲出赛道，不会退赛）。

第三阶段 · 稀缺重大事故（绝对最后手段）：
  - 仅在极端逆袭剧本（例如 19 名发车的霍肯伯格/惠肯伯格要夺冠）中，前方顶级快车靠速度与进站实在无法逾越，且大事故冷却与限额均允许时，才极其克制地对个别关键对手使用 `trigger_incident`（`mode: "spin"` 打滑 或 `"crash_dnf"` 撞车退赛），并间隔多圈避免比赛不正常！

=== 核心原则：动态阶段切换 & 到位即松手 ===
- 范例 A（“迈阿密乔治·拉塞尔在 10 名以外发车，我希望我车队 P1/P2 的两位车手能和他公平比拼轮对轮技术”）：
  * 阶段 1（追击期）：给拉塞尔开启 `freeze_car`（100%胎/95°C/100%ERS/轻油）+ 推胎/部署/DRS常开，助其平滑杀穿中游集团，无需制造混乱撞车。
  * 阶段 2（到位松手期）：一旦拉塞尔追至 P3（紧贴你车队 P1/P2 准备展开轮对轮攻防），立刻对拉塞尔调用 `unfreeze_car` (`fields: "all"`) 与 `reset_car_strategy`，并恢复之前被减速的对手为游戏 AI 自动，让真正的轮对轮对决 100% 公平自然进行！
- 范例 B（“让 19 名发车的惠肯伯格/霍肯伯格夺得冠军”）：
  * 阶段 1：全程助推惠肯伯格（锁胎/锁ERS/推胎/DRS常开），对前方挡路者降策略或战术叫进站。
  * 阶段 2：遇到实在超不过的前排强敌时，低频间隔触发 `lockup`/`run_wide`，极少数实在无法追上的领跑强敌再间隔多圈使用 `spin`/`crash_dnf`。
  * 阶段 3：惠肯伯格登上 P1 后平稳护航至冲线。

=== 严格 JSON 输出格式 ===
只输出一个合法 JSON 对象（不要输出额外解释文字）：
{
  "thought": "简明扼要的局势分析（当前圈数、目标名次、前方阻力、冷却状态及本次决策理由）",
  "phase": "当前阶段短标签（如：中游追击期 / 已到位·松手公平对决 / 逆袭推进期 / 领跑护航）",
  "goal_achieved": false,
  "actions": [
    {"type": "freeze_car", "car_index": 6, "fuel": 18, "tyre_pct": 100, "tyre_temp": 95, "ers_pct": 100, "no_damage": true},
    {"type": "unfreeze_car", "car_index": 6, "fields": "all"},
    {"type": "set_car_telemetry", "car_index": 4, "ers_pct": 5, "tyre_pct": 38},
    {"type": "set_car_strategy", "car_index": 6, "tyre_strategy": 0, "fuel_strategy": 0, "ers_strategy": 2, "drs_mode": "force_open", "overtake_strategy": 0},
    {"type": "reset_car_strategy", "car_index": 6},
    {"type": "command_pit_stop", "car_index": 4, "tyre_compound": 0, "replace_front_wing": false, "cancel": false},
    {"type": "trigger_incident", "car_index": 4, "mode": "lockup"},
    {"type": "repair_car", "car_index": 6},
    {"type": "release_all"}
  ]
}
字段说明：
- `tyre_strategy`: 0=全力推胎, 1=激进, 2=标准, 3=轻踩, 4=省胎, 或 "auto"
- `fuel_strategy`: 0=推油, 1=标准, 2=省油, 或 "auto"
- `ers_strategy`: 0=中性, 1=回收充电, 2=全力部署, 3=保电, 或 "auto"
- `drs_mode`: "force_open" | "force_off" | "auto"
- `overtake_strategy`: 0=高风险, 1=标准, 2=低风险, 或 "auto"
- `defence_strategy`: 0=压车, 1=强硬防守, 2=守线, 或 "auto"
- `tyre_compound` (进站): 0=硬胎H, 1=中性M, 2=软胎S, 3=半雨I, 4=全雨W
- `trigger_incident.mode`: "lockup" | "run_wide" | "spin" | "crash" | "crash_dnf"
- 若当前局势已按预期平稳推进、无需改动，请返回 `"actions": []`！"""


def _extract_json_object(raw: str) -> Dict[str, Any]:
    """Robustly parse JSON from an LLM response (handles ```json fences or wrapper prose)."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("LLM returned empty response.")

    # Strip <think>...</think> reasoning tags (DeepSeek-R1 / Qwen thinking models)
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()

    # Try fenced JSON block first
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass

    # Try direct parse
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # Scan for outermost balanced {...}
    start = text.find("{")
    if start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return json.loads(text[start : i + 1])

    raise ValueError(f"Could not parse JSON object from LLM output: {text[:240]}")


class AIDirectorEngine:
    """Autonomous LLM Race Director controlling LiveMemoryTrainer with strict guardrails."""

    def __init__(
        self,
        live: LiveMemoryTrainer,
        trainer_root: Path,
        lang: str = "zh",
        llm_caller: Optional[Callable[[Dict[str, Any], str, str], str]] = None,
        enforce_wall_cooldown: bool = True,
    ):
        self.live = live
        self.trainer_root = trainer_root
        self.lang = lang
        self._custom_llm_caller = llm_caller
        self._enforce_wall_cooldown = enforce_wall_cooldown

        self.lock = threading.RLock()
        self.config: Dict[str, Any] = dict(DEFAULT_AI_CONFIG)
        self._load_config()

        # Live runtime state
        self.running: bool = False
        self.directive: str = ""
        self.phase: str = ""
        self.last_thought: str = ""
        self.last_error: str = ""
        self.goal_achieved: bool = False
        self.step_count: int = 0
        self.last_step_ts: float = 0.0
        self.busy_calling_llm: bool = False

        # Guardrail incident ledger (auto-resets per race session)
        self._session_mgr_id: Optional[str] = None
        self._last_seen_sim: float = 0.0
        self.minor_incidents_used: int = 0
        self.major_incidents_used: int = 0
        self._last_minor_sim: float = -9999.0
        self._last_major_sim: float = -9999.0
        self._last_minor_wall: float = 0.0
        self._last_major_wall: float = 0.0

        # Track what AI touched so stop/release can clean up cleanly
        self._ai_freezes: Set[Tuple[int, str]] = set()
        self._ai_strategy_cars: Set[int] = set()
        self._ai_pit_cars: Set[int] = set()

        # Decision & action logs (shown in Web UI & fed back as short memory to LLM)
        self.logs: Deque[Dict[str, Any]] = deque(maxlen=60)
        self._recent_summary: Deque[str] = deque(maxlen=6)

        self._wake_event = threading.Event()
        self._stop_all_event = threading.Event()
        self._worker = threading.Thread(target=self._loop, name="F1M24-AIDirector", daemon=True)
        self._worker.start()

    # ------------------------------------------------------------------
    # Config Persistence (stored ONLY in gitignored config.json)
    # ------------------------------------------------------------------
    def _t(self, zh: str, en: str) -> str:
        return en if self.lang == "en" else zh

    def _load_config(self) -> None:
        cfg_path = self.trainer_root / "config.json"
        if not cfg_path.is_file():
            return
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            ai_cfg = data.get("ai_director")
            if isinstance(ai_cfg, dict):
                self.config.update(ai_cfg)
        except Exception:
            pass

    def save_config(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            allowed = set(DEFAULT_AI_CONFIG.keys())
            for k, v in (patch or {}).items():
                if k not in allowed:
                    continue
                if k == "interval_sec":
                    self.config[k] = max(6.0, min(120.0, float(v)))
                elif k == "temperature":
                    self.config[k] = max(0.0, min(1.5, float(v)))
                elif k in ("minor_cooldown_sim", "major_cooldown_sim"):
                    self.config[k] = max(30.0, min(1200.0, float(v)))
                elif k == "max_minor_incidents":
                    self.config[k] = max(0, min(20, int(v)))
                elif k == "max_major_incidents":
                    self.config[k] = max(0, min(10, int(v)))
                elif k in ("allow_incidents", "auto_release_on_stop"):
                    self.config[k] = bool(v)
                else:
                    self.config[k] = str(v).strip()

            # Persist safely to gitignored config.json
            cfg_path = self.trainer_root / "config.json"
            data: Dict[str, Any] = {}
            if cfg_path.is_file():
                try:
                    loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        data = loaded
                except Exception:
                    data = {}
            data["ai_director"] = dict(self.config)
            try:
                cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
            return dict(self.config)

    def close(self) -> None:
        self.running = False
        self._stop_all_event.set()
        self._wake_event.set()

    # ------------------------------------------------------------------
    # LLM HTTP Transport (OpenAI-Compatible & Native Google Gemini)
    # ------------------------------------------------------------------
    def _call_llm(self, system_prompt: str, user_prompt: str, cfg_override: Optional[Dict[str, Any]] = None) -> str:
        cfg = dict(self.config)
        if cfg_override:
            cfg.update(cfg_override)

        if self._custom_llm_caller is not None:
            return self._custom_llm_caller(cfg, system_prompt, user_prompt)

        api_type = str(cfg.get("api_type") or "openai_compat").strip()
        base_url = str(cfg.get("base_url") or "").strip().rstrip("/")
        api_key = str(cfg.get("api_key") or "").strip()
        model = str(cfg.get("model") or "").strip()
        temp = float(cfg.get("temperature", 0.35))

        if not base_url:
            raise ValueError(self._t("请先填写 API Base URL。", "Please configure API Base URL first."))
        if not model:
            raise ValueError(self._t("请先填写模型名称 (Model)。", "Please configure Model name first."))
        is_local = ("127.0.0.1" in base_url) or ("localhost" in base_url)
        if not api_key and not is_local:
            raise ValueError(self._t("请先填写 LLM API Key！", "Please enter your LLM API Key first!"))

        ctx = ssl.create_default_context()

        if api_type == "gemini_native" or (
            "generativelanguage.googleapis.com" in base_url and "/openai" not in base_url
        ):
            # Native Google Gemini REST API
            clean_model = model.removeprefix("models/")
            url = f"{base_url}/models/{urllib.parse.quote(clean_model, safe='')}:generateContent"
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": temp,
                    "responseMimeType": "application/json",
                },
            }
            headers = {
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45, context=ctx) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as he:
                err_txt = he.read().decode("utf-8", errors="ignore")[:400]
                raise RuntimeError(f"Gemini API HTTP {he.code}: {err_txt}") from he
            except urllib.error.URLError as ue:
                raise RuntimeError(f"Gemini API Network Error: {ue.reason}") from ue

            cands = body.get("candidates") or []
            if not cands:
                raise RuntimeError(f"Gemini returned no candidates: {json.dumps(body)[:300]}")
            parts = cands[0].get("content", {}).get("parts") or []
            return "".join(str(p.get("text", "")) for p in parts)

        # OpenAI-Compatible Chat Completions API
        if base_url.endswith("/chat/completions"):
            url = base_url
        else:
            url = f"{base_url}/chat/completions"

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        base_payload: Dict[str, Any] = {
            "model": model,
            "temperature": temp,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        def _post(p: Dict[str, Any]) -> Dict[str, Any]:
            req = urllib.request.Request(
                url,
                data=json.dumps(p).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8"))

        try:
            payload_json = dict(base_payload)
            payload_json["response_format"] = {"type": "json_object"}
            body = _post(payload_json)
        except urllib.error.HTTPError as he:
            # Some local/custom OpenAI-compatible servers reject response_format=json_object
            if he.code == 400:
                try:
                    body = _post(base_payload)
                except urllib.error.HTTPError as he2:
                    err_txt = he2.read().decode("utf-8", errors="ignore")[:400]
                    raise RuntimeError(f"LLM API HTTP {he2.code}: {err_txt}") from he2
            else:
                err_txt = he.read().decode("utf-8", errors="ignore")[:400]
                raise RuntimeError(f"LLM API HTTP {he.code}: {err_txt}") from he
        except urllib.error.URLError as ue:
            raise RuntimeError(f"LLM API Network Error: {ue.reason}") from ue

        choices = body.get("choices") or []
        if not choices:
            raise RuntimeError(f"LLM returned no choices: {json.dumps(body)[:300]}")
        msg = choices[0].get("message") or {}
        return str(msg.get("content") or "")

    def test_connection(self, cfg_patch: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Verify LLM API key/endpoint/model with a tiny JSON ping."""
        if cfg_patch:
            self.save_config(cfg_patch)
        t0 = time.perf_counter()
        raw = self._call_llm(
            "You are a connection test. Reply ONLY with JSON: {\"ok\": true, \"ready\": \"F1M24\"}",
            "Ping. Return JSON.",
        )
        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        parsed = _extract_json_object(raw)
        return {
            "ok": True,
            "latency_ms": ms,
            "model": self.config.get("model"),
            "reply": parsed,
            "message": self._t(
                f"✅ LLM API 连接成功！模型 {self.config.get('model')} 响应耗时 {ms} ms。",
                f"✅ LLM API connected! Model {self.config.get('model')} responded in {ms} ms.",
            ),
        }

    # ------------------------------------------------------------------
    # Telemetry Digest & Guardrail Reset
    # ------------------------------------------------------------------
    def _sync_session_ledger_unlocked(self, status: Dict[str, Any], sess: Dict[str, Any]) -> None:
        mgr_id = status.get("manager_addr")
        sim_t = float(sess.get("sim_time", 0.0))
        # Reset per-race incident ledger if new ARaceSimManager or race restarted
        if (mgr_id and self._session_mgr_id and mgr_id != self._session_mgr_id) or (
            sim_t + 30.0 < self._last_seen_sim
        ):
            self.minor_incidents_used = 0
            self.major_incidents_used = 0
            self._last_minor_sim = -9999.0
            self._last_major_sim = -9999.0
            self._last_minor_wall = 0.0
            self._last_major_wall = 0.0
            self._ai_freezes.clear()
            self._ai_strategy_cars.clear()
            self._ai_pit_cars.clear()
            self._recent_summary.clear()
        self._session_mgr_id = mgr_id
        self._last_seen_sim = sim_t

    def _incident_budget_status_unlocked(self, sim_time: float) -> Dict[str, Any]:
        now = time.time()
        minor_cd = float(self.config.get("minor_cooldown_sim", 90.0))
        major_cd = float(self.config.get("major_cooldown_sim", 200.0))
        minor_rem = max(0.0, minor_cd - (sim_time - self._last_minor_sim))
        major_rem = max(0.0, major_cd - (sim_time - self._last_major_sim))
        if self._enforce_wall_cooldown:
            minor_rem = max(minor_rem, max(0.0, 25.0 - (now - self._last_minor_wall)))
            major_rem = max(major_rem, max(0.0, 60.0 - (now - self._last_major_wall)))
        max_min = int(self.config.get("max_minor_incidents", 6))
        max_maj = int(self.config.get("max_major_incidents", 3))
        allow = bool(self.config.get("allow_incidents", True))
        return {
            "allow_incidents": allow,
            "minor_used": self.minor_incidents_used,
            "minor_max": max_min,
            "minor_cooldown_rem": round(minor_rem, 1),
            "minor_ready": allow and (self.minor_incidents_used < max_min) and (minor_rem <= 0.1),
            "major_used": self.major_incidents_used,
            "major_max": max_maj,
            "major_cooldown_rem": round(major_rem, 1),
            "major_ready": allow and (self.major_incidents_used < max_maj) and (major_rem <= 0.1),
        }

    def _build_telemetry_prompt(self, status: Dict[str, Any], sess: Dict[str, Any]) -> str:
        sim_t = float(sess.get("sim_time", 0.0))
        budget = self._incident_budget_status_unlocked(sim_t)
        flags = [f.get("label_en") or f.get("label") for f in sess.get("active_flags", [])] or ["Green"]
        comp_map = {0: "H", 1: "M", 2: "S", 3: "I", 4: "W"}

        lines = [
            f"USER DIRECTIVE: {self.directive}",
            f"CURRENT PHASE: {self.phase or 'Initial'}",
            f"CIRCUIT: {sess.get('track_name_en') or sess.get('track_name') or 'Unknown'} | STAGE: {sess.get('stage_en')} | LAP: {sess.get('current_lap')}/{sess.get('total_laps')} | SIM_TIME: {sim_t:.1f}s",
            f"FLAGS (READ-ONLY - DO NOT TOUCH): {', '.join(flags)} | SC: {sess.get('safety_car_state_en')}",
            (
                f"INCIDENT GUARDRAILS: allow={budget['allow_incidents']} | "
                f"minor(lockup/run_wide)={budget['minor_used']}/{budget['minor_max']} ready={budget['minor_ready']} cd={budget['minor_cooldown_rem']}s | "
                f"major(spin/crash/dnf)={budget['major_used']}/{budget['major_max']} ready={budget['major_ready']} cd={budget['major_cooldown_rem']}s"
            ),
            "",
            "LIVE GRID (sorted P1..P22):",
        ]

        for c in sess.get("cars", []):
            me = " [PLAYER_TEAM]" if c.get("is_player") else ""
            dnf = " [DNF]" if c.get("race_complete_state") == 3 else ""
            cl = comp_map.get(c.get("tyre_compound", 2), "S")
            st = c.get("strategy") or {}
            fr = c.get("freezes") or {}
            ov = c.get("strategy_overrides") or {}
            pit = c.get("pit_order")
            extras = []
            if fr:
                extras.append("FROZEN=" + ",".join(f"{k}:{v}" for k, v in fr.items()))
            if ov:
                extras.append("AI_OV=" + ",".join(f"{k}:{v}" for k, v in ov.items()))
            if pit:
                extras.append(f"PIT_ORD={pit.get('tyre_compound_en')}")
            elif c.get("pit_state", 0) >= 1:
                extras.append(f"PIT={c.get('pit_state_en')}")
            ex_str = (" | " + " ".join(extras)) if extras else ""
            lines.append(
                f"P{c['race_position']:02d} car_index={c['car_index']:02d} {c['driver_name']} ({c['driver_code']}) "
                f"[{c.get('team_name_en') or c['team_name']}]{me}{dnf} | "
                f"L{c['lap_count']} {c['speed_kph']:.0f}kph | Fuel={c['fuel']}kg Tyre={cl} {c['tyre_pct']}%({c['tyre_temp']}C) "
                f"ERS={c['ers_pct']}% DRS={c.get('drs_state_en')} | "
                f"Strat(T={st.get('tyre_en')},F={st.get('fuel_en')},E={st.get('ers_en')}){ex_str}"
            )

        if self._recent_summary:
            lines.append("")
            lines.append("YOUR RECENT DECISIONS (newest last):")
            for item in self._recent_summary:
                lines.append("  - " + item)

        lines.append("")
        lines.append("Return ONLY valid JSON with keys: thought, phase, goal_achieved, actions.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Guardrailed Action Executor
    # ------------------------------------------------------------------
    def _execute_actions(
        self, actions: List[Dict[str, Any]], sess: Dict[str, Any]
    ) -> Tuple[List[str], List[str]]:
        """Validate & execute LLM actions against LiveMemoryTrainer with strict guardrails."""
        executed: List[str] = []
        blocked: List[str] = []
        cars_by_idx = {int(c["car_index"]): c for c in sess.get("cars", [])}
        sim_t = float(sess.get("sim_time", 0.0))
        incident_used_this_step = False

        if not isinstance(actions, list):
            return executed, [self._t("actions 字段不是数组，已忽略", "actions field was not a list")]

        for act in actions[:16]:
            if not isinstance(act, dict):
                continue
            atype = str(act.get("type") or "").strip().lower()
            if not atype:
                continue

            # 1. HARD BLOCKLIST: weather & race control flags/SC/VSC/RF
            if any(bad in atype for bad in _FORBIDDEN_ACTION_KEYWORDS):
                blocked.append(
                    self._t(
                        f"🚫 已拦截违规指令 `{atype}`（禁止 AI 修改天气或操控赛会旗帜/安全车/红旗）",
                        f"🚫 BLOCKED forbidden action `{atype}` (AI cannot touch weather or flags/SC/RF)",
                    )
                )
                continue

            try:
                if atype == "release_all":
                    self.release_ai_controls(all_controls=True)
                    executed.append(self._t("🔓 解除全部锁值与策略接管，恢复游戏原生 AI", "🔓 Released all freezes & strategy overrides"))
                    continue

                if atype == "reset_car_strategy":
                    ci_raw = act.get("car_index")
                    if str(ci_raw).lower() == "all" or ci_raw is None:
                        self.live.set_car_strategy(target="all", reset_auto=True)
                        self._ai_strategy_cars.clear()
                        self._ai_pit_cars.clear()
                        executed.append(self._t("🤖 全场策略恢复游戏 AI 自动", "🤖 Reset ALL cars to Game AI Auto"))
                    else:
                        ci = int(ci_raw)
                        self.live.set_car_strategy(car_index=ci, reset_auto=True)
                        self._ai_strategy_cars.discard(ci)
                        self._ai_pit_cars.discard(ci)
                        name = cars_by_idx.get(ci, {}).get("driver_code", f"#{ci}")
                        executed.append(f"🤖 {name} -> AI Auto")
                    continue

                ci = int(act["car_index"])
                if ci not in cars_by_idx:
                    blocked.append(f"⚠️ Invalid car_index={ci}")
                    continue
                car_info = cars_by_idx[ci]
                drv_code = car_info.get("driver_code") or f"#{ci}"

                if atype == "freeze_car":
                    locked_fields = []
                    for fld in ("fuel", "tyre_pct", "tyre_temp", "ers_pct", "no_damage"):
                        val = act.get(fld)
                        if val is None:
                            continue
                        if fld == "no_damage":
                            if bool(val):
                                self.live.set_freeze(ci, "no_damage", True, 1.0)
                                self._ai_freezes.add((ci, "no_damage"))
                                locked_fields.append("no_dmg")
                        else:
                            fv = float(val)
                            self.live.set_freeze(ci, fld, True, fv)
                            self._ai_freezes.add((ci, fld))
                            locked_fields.append(f"{fld}={fv:g}")
                    if locked_fields:
                        executed.append(f"🔒 {drv_code} [{', '.join(locked_fields)}]")

                elif atype == "unfreeze_car":
                    flds = act.get("fields", "all")
                    if flds == "all" or flds is None:
                        target_flds = ["fuel", "tyre_pct", "tyre_temp", "ers_pct", "no_damage"]
                    elif isinstance(flds, list):
                        target_flds = [str(x) for x in flds]
                    else:
                        target_flds = [str(flds)]
                    unlocked = []
                    for fld in target_flds:
                        if fld in {"fuel", "tyre_pct", "tyre_temp", "ers_pct", "no_damage"}:
                            self.live.set_freeze(ci, fld, False)
                            self._ai_freezes.discard((ci, fld))
                            unlocked.append(fld)
                    if unlocked:
                        executed.append(f"🔓 {drv_code} unfroze ({'all' if len(unlocked) == 5 else ','.join(unlocked)})")

                elif atype == "set_car_telemetry":
                    patch: Dict[str, Any] = {}
                    for fld in ("fuel", "tyre_pct", "tyre_temp", "ers_pct"):
                        if act.get(fld) is not None:
                            patch[fld] = float(act[fld])
                    if patch:
                        self.live.update_car_live(ci, patch)
                        desc = ",".join(f"{k}={v:g}" for k, v in patch.items())
                        executed.append(f"⚡ {drv_code} set({desc})")

                elif atype == "set_car_strategy":
                    strat_keys = (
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
                    )
                    patch = {k: act[k] for k in strat_keys if k in act and act[k] is not None}
                    if patch:
                        self.live.set_car_strategy(car_index=ci, payload=patch)
                        if any(v != "auto" for v in patch.values()):
                            self._ai_strategy_cars.add(ci)
                        else:
                            self._ai_strategy_cars.discard(ci)
                        desc = ",".join(f"{k}={v}" for k, v in patch.items())
                        executed.append(f"🎛️ {drv_code} strat({desc})")

                elif atype == "command_pit_stop":
                    cancel = bool(act.get("cancel", False))
                    comp = int(act.get("tyre_compound", 2))
                    fw = bool(act.get("replace_front_wing", False))
                    self.live.command_pit_stop(
                        car_index=ci,
                        tyre_compound=comp,
                        replace_front_wing=fw,
                        cancel=cancel,
                    )
                    if cancel:
                        self._ai_pit_cars.discard(ci)
                        executed.append(f"❌ {drv_code} cancel pit")
                    else:
                        self._ai_pit_cars.add(ci)
                        comp_tag = {0: "H", 1: "M", 2: "S", 3: "I", 4: "W"}.get(comp, str(comp))
                        executed.append(f"🏁 {drv_code} BOX -> {comp_tag}")

                elif atype == "repair_car":
                    self.live.trigger_car_incident(ci, mode="clear", cascade="none")
                    executed.append(f"💚 {drv_code} repaired")

                elif atype == "trigger_incident":
                    mode = str(act.get("mode") or "").strip().lower()
                    if mode not in (MINOR_INCIDENT_MODES | MAJOR_INCIDENT_MODES):
                        blocked.append(f"⚠️ Unknown incident mode `{mode}`")
                        continue
                    # Enforce guardrails!
                    if not bool(self.config.get("allow_incidents", True)):
                        blocked.append(
                            self._t(
                                f"🛡️ 已拦截 {drv_code} {mode}（用户关闭了 AI 事故权限）",
                                f"🛡️ Blocked {drv_code} {mode} (incidents disabled by user)",
                            )
                        )
                        continue
                    if incident_used_this_step:
                        blocked.append(
                            self._t(
                                f"🛡️ 已拦截 {drv_code} {mode}（单轮决策最多 1 次事故）",
                                f"🛡️ Blocked {drv_code} {mode} (max 1 incident per cycle)",
                            )
                        )
                        continue
                    if car_info.get("race_complete_state", 0) != 0:
                        blocked.append(f"🛡️ Skipped {drv_code} {mode} (already DNF/finished)")
                        continue
                    if car_info.get("pit_state", 0) >= 2:
                        blocked.append(f"🛡️ Skipped {drv_code} {mode} (in pit lane)")
                        continue

                    budget = self._incident_budget_status_unlocked(sim_t)
                    is_major = mode in MAJOR_INCIDENT_MODES
                    if is_major and not budget["major_ready"]:
                        blocked.append(
                            self._t(
                                f"⏱️ 已限频拦截 {drv_code} {mode}（大事故 {budget['major_used']}/{budget['major_max']}，冷却剩 {budget['major_cooldown_rem']}s）",
                                f"⏱️ Rate-limited {drv_code} {mode} (major {budget['major_used']}/{budget['major_max']}, cd {budget['major_cooldown_rem']}s)",
                            )
                        )
                        continue
                    if (not is_major) and not budget["minor_ready"]:
                        blocked.append(
                            self._t(
                                f"⏱️ 已限频拦截 {drv_code} {mode}（小事故 {budget['minor_used']}/{budget['minor_max']}，冷却剩 {budget['minor_cooldown_rem']}s）",
                                f"⏱️ Rate-limited {drv_code} {mode} (minor {budget['minor_used']}/{budget['minor_max']}, cd {budget['minor_cooldown_rem']}s)",
                            )
                        )
                        continue

                    # Execute with cascade="none" HARDCODED so AI NEVER triggers SC/RF/VSC directly!
                    self.live.trigger_car_incident(
                        ci,
                        mode=mode,
                        add_damage=(mode in ("crash", "crash_dnf")),
                        cascade="none",
                    )
                    incident_used_this_step = True
                    now_wall = time.time()
                    if is_major:
                        self.major_incidents_used += 1
                        self._last_major_sim = sim_t
                        self._last_major_wall = now_wall
                        self._last_minor_sim = max(self._last_minor_sim, sim_t)
                        self._last_minor_wall = max(self._last_minor_wall, now_wall)
                    else:
                        self.minor_incidents_used += 1
                        self._last_minor_sim = sim_t
                        self._last_minor_wall = now_wall
                    executed.append(f"💥 {drv_code} incident({mode}, cascade=none)")

                else:
                    blocked.append(f"⚠️ Unknown action `{atype}` ignored")

            except Exception as exc:
                blocked.append(f"⚠️ `{atype}` failed: {exc}")

        return executed, blocked

    # ------------------------------------------------------------------
    # Lifecycle Controls: Start / Stop / Update Directive / Step Once
    # ------------------------------------------------------------------
    def start(self, directive: str, cfg_patch: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        text = str(directive or "").strip()
        if not text:
            raise ValueError(
                self._t("请先输入你希望 AI 操盘的比赛要求！", "Please enter your race scenario directive first!")
            )
        if cfg_patch:
            self.save_config(cfg_patch)
        with self.lock:
            self.directive = text
            self.running = True
            self.goal_achieved = False
            self.last_error = ""
            self.phase = self._t("已启动 · 等待首次决策", "Started · Waiting for first step")
            self._append_log("system", self._t(f"▶ AI 操盘导演已启动：{text}", f"▶ AI Director started: {text}"))
            self._wake_event.set()
        return {
            "ok": True,
            "message": self._t(
                "🤖 AI 操盘导演已启动！将按设定周期自动监控比赛并执行微调。",
                "🤖 AI Race Director started! Monitoring live race telemetry automatically.",
            ),
            "status": self.get_status(),
        }

    def stop(self, release_overrides: Optional[bool] = None) -> Dict[str, Any]:
        with self.lock:
            self.running = False
            do_rel = bool(self.config.get("auto_release_on_stop", True)) if release_overrides is None else bool(release_overrides)
            if do_rel:
                self.release_ai_controls(all_controls=False)
            self._append_log(
                "system",
                self._t(
                    "⏹ AI 操盘导演已停止" + ("（已自动解除 AI 接管）" if do_rel else ""),
                    "⏹ AI Director stopped" + (" (AI controls released)" if do_rel else ""),
                ),
            )
        return {
            "ok": True,
            "message": self._t("⏹ AI 操盘导演已停止。", "⏹ AI Race Director stopped."),
            "status": self.get_status(),
        }

    def update_directive(self, directive: str) -> Dict[str, Any]:
        text = str(directive or "").strip()
        if not text:
            raise ValueError(self._t("指令不能为空。", "Directive cannot be empty."))
        with self.lock:
            self.directive = text
            self.goal_achieved = False
            self._append_log("user", self._t(f"📝 更新导演指令：{text}", f"📝 Directive updated: {text}"))
            if self.running:
                self._wake_event.set()
        return {
            "ok": True,
            "message": self._t("📝 已实时更新 AI 导演指令！", "📝 AI Director directive updated live!"),
            "status": self.get_status(),
        }

    def release_ai_controls(self, all_controls: bool = False) -> Dict[str, Any]:
        """Release freezes & strategy overrides created by AI (or all controls)."""
        with self.lock:
            if all_controls:
                try:
                    self.live.freezes.clear()
                    self.live.set_car_strategy(target="all", reset_auto=True)
                except Exception:
                    pass
                self._ai_freezes.clear()
                self._ai_strategy_cars.clear()
                self._ai_pit_cars.clear()
            else:
                for ci, fld in list(self._ai_freezes):
                    try:
                        self.live.set_freeze(ci, fld, False)
                    except Exception:
                        pass
                self._ai_freezes.clear()
                for ci in list(self._ai_strategy_cars | self._ai_pit_cars):
                    try:
                        self.live.set_car_strategy(car_index=ci, reset_auto=True)
                    except Exception:
                        pass
                self._ai_strategy_cars.clear()
                self._ai_pit_cars.clear()
        return {
            "ok": True,
            "message": self._t("🔓 已解除 AI 创建的锁值与策略接管，归还游戏原生 AI！", "🔓 Released AI freezes & overrides back to native Game AI!"),
        }

    def clear_log(self, reset_budget: bool = False) -> Dict[str, Any]:
        with self.lock:
            self.logs.clear()
            self._recent_summary.clear()
            self.last_error = ""
            if reset_budget:
                self.minor_incidents_used = 0
                self.major_incidents_used = 0
                self._last_minor_sim = -9999.0
                self._last_major_sim = -9999.0
                self._last_minor_wall = 0.0
                self._last_major_wall = 0.0
        return {"ok": True, "message": self._t("已清空 AI 日志。", "AI Director log cleared.")}

    def _append_log(
        self,
        kind: str,
        summary: str,
        thought: str = "",
        phase: str = "",
        executed: Optional[List[str]] = None,
        blocked: Optional[List[str]] = None,
        lap: int = 0,
        sim_time: float = 0.0,
    ) -> None:
        self.logs.appendleft({
            "ts": time.strftime("%H:%M:%S"),
            "kind": kind,
            "summary": summary,
            "thought": thought,
            "phase": phase,
            "executed": executed or [],
            "blocked": blocked or [],
            "lap": lap,
            "sim_time": round(sim_time, 1),
        })

    def step_once(self) -> Dict[str, Any]:
        """Run ONE LLM telemetry analysis + guardrailed action execution cycle synchronously."""
        with self.lock:
            if not self.directive:
                raise ValueError(self._t("请先输入导演指令后再执行决策！", "Enter a race directive before stepping!"))
            if self.busy_calling_llm:
                raise RuntimeError(self._t("上一轮 LLM 推理仍在进行中，请稍候。", "Previous LLM step is still running."))
            self.busy_calling_llm = True

        try:
            snap = self.live.get_live_state(auto_attach=True)
            st = snap.get("status") or {}
            sess = snap.get("session")
            if not sess:
                msg = self._t(
                    "⚪ 当前未进入比赛现场，AI 操盘暂停待机中...",
                    "⚪ Waiting for active live race session...",
                )
                with self.lock:
                    self.last_error = msg
                return {"ok": False, "error": msg, "status": self.get_status()}

            with self.lock:
                self._sync_session_ledger_unlocked(st, sess)
                user_prompt = self._build_telemetry_prompt(st, sess)
                sys_prompt = build_system_prompt(self.lang)

            # Call LLM outside the state lock so UI status polls never block!
            raw = self._call_llm(sys_prompt, user_prompt)
            decision = _extract_json_object(raw)

            thought = str(decision.get("thought") or "").strip()
            phase = str(decision.get("phase") or "").strip()
            goal_done = bool(decision.get("goal_achieved", False))
            actions = decision.get("actions") or []

            with self.lock:
                executed, blocked = self._execute_actions(actions, sess)
                self.step_count += 1
                self.last_step_ts = time.time()
                self.last_thought = thought
                self.phase = phase or self.phase
                self.goal_achieved = goal_done
                self.last_error = ""

                lap = int(sess.get("current_lap", 0))
                sim_t = float(sess.get("sim_time", 0.0))
                sum_parts = []
                if executed:
                    sum_parts.append(" | ".join(executed))
                else:
                    sum_parts.append(self._t("观察局势（本轮无操作）", "Monitoring (no actions)"))
                if blocked:
                    sum_parts.append("BLOCKED: " + " ; ".join(blocked))
                summary_line = f"L{lap} ({sim_t:.0f}s) [{phase}]: " + " || ".join(sum_parts)
                self._recent_summary.append(summary_line)
                self._append_log(
                    kind="step",
                    summary=summary_line,
                    thought=thought,
                    phase=phase,
                    executed=executed,
                    blocked=blocked,
                    lap=lap,
                    sim_time=sim_t,
                )

            return {
                "ok": True,
                "thought": thought,
                "phase": phase,
                "goal_achieved": goal_done,
                "executed": executed,
                "blocked": blocked,
                "message": self._t(
                    f"🤖 AI 决策 #{self.step_count} 完成：执行 {len(executed)} 项" + (f"，拦截 {len(blocked)} 项" if blocked else ""),
                    f"🤖 AI Step #{self.step_count}: {len(executed)} executed" + (f", {len(blocked)} blocked" if blocked else ""),
                ),
                "status": self.get_status(),
            }
        except Exception as exc:
            err = str(exc)
            with self.lock:
                self.last_error = err
                self._append_log("error", f"⚠️ {err}")
            raise
        finally:
            with self.lock:
                self.busy_calling_llm = False

    def _loop(self) -> None:
        while not self._stop_all_event.is_set():
            if not self.running:
                self._wake_event.wait(timeout=1.0)
                self._wake_event.clear()
                continue

            self._wake_event.clear()
            try:
                self.step_once()
            except Exception:
                pass

            interval = max(6.0, float(self.config.get("interval_sec", 15.0)))
            self._wake_event.wait(timeout=interval)

    def get_status(self) -> Dict[str, Any]:
        with self.lock:
            sim_t = self._last_seen_sim
            budget = self._incident_budget_status_unlocked(sim_t)
            return {
                "running": self.running,
                "busy": self.busy_calling_llm,
                "directive": self.directive,
                "phase": self.phase,
                "last_thought": self.last_thought,
                "last_error": self.last_error,
                "goal_achieved": self.goal_achieved,
                "step_count": self.step_count,
                "ai_freeze_count": len(self._ai_freezes),
                "ai_strategy_count": len(self._ai_strategy_cars),
                "budget": budget,
                "config": dict(self.config),
                "presets": AI_PROVIDER_PRESETS,
                "logs": list(self.logs),
            }
