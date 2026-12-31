# F1 Manager 2024 Pit-Wall Trainer

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.9%2B%20Stdlib%20Only-3776AB.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6.svg)](#)
[![Language](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87%20%7C%20English-E10600.svg)](#)

**100% 离线 · 零第三方依赖 · 零 DLL 注入 · 中英双语** 的 **F1 Manager 2024** 实时 Win32 内存修改器、游戏内半透明悬浮窗（In-Game Overlay HUD）与离线 `.sav` 存档编辑器。

A **100% offline, zero-dependency (Python stdlib only), zero-DLL-injection, bilingual (ZH/EN)** real-time Win32 memory trainer, translucent **In-Game Overlay HUD**, and offline `.sav` save editor for **F1 Manager 2024** (`v1.11.0-CL-498643`, UE5.1).

- **GitHub Repository / 开源地址**: <https://github.com/SailingBoat-ovo/F1M24-PitWall-Trainer>
- **License / 开源协议**: [GNU General Public License v3.0 (GPL-3.0)](LICENSE)

---

## ✨ 核心特性 / Key Features

### ⚡ 1. 零存档实时内存修改（支持生涯 / 自建车队 / 精彩瞬间 / 赛事回放）
### ⚡ 1. Zero-Save Real-Time RAM Trainer (Career / Create A Team / Moments / Replay)
- **无需任何 `.sav` 存档**：直接从游戏实时内存 `ARaceSimManager -> SessionSetupData` 读取当前赛局真实赛道、车队、车手名单与轮胎库存，彻底兼容 **生涯、自建车队、精彩瞬间 (Moments)、赛事回放 (Race Replay)**。
- **Reads live RAM directly** — no `.sav` file dependency; driver names, custom teams, circuits, and tyre allocations are read straight from game memory (`SessionSetupData`).
- **实时赛会控制 (Live Race Control)**：一键触发 **红旗 (Red Flag)**、**实体安全车 (Safety Car)**、**虚拟安全车 (VSC)**、**双黄旗**、**安全车本圈撤回**、**结束 VSC**、**恢复绿旗**，下一帧立刻生效并触发官方语音广播。
- **实时事故引擎 (Live Incidents)**：让任意车手立刻 **严重撞车退赛 (Crash + DNF)**、**打滑失控 (Spin)**、**刹车锁死 (Lockup)**、**冲出赛道 (Run Wide)**，或一键 **修复全车损伤**；支持联动同步触发安全车 / 红旗 / VSC。
- **实时遥测与后台锁值 (Live Telemetry & 0.2s Value Freeze)**：实时修改或无限锁定任意车手的 **油量 (Fuel kg)**、**四轮独立轮胎百分比 (%)**、**胎温 (°C)**、**ERS 电量 (%)**、**6 部位气动/底盘损伤**，以及 **排位赛实时改最快圈速并重排榜单**。
- **实时赛道天气 (Live Track Weather)**：直接覆写 `FWeatherManager` 100 点天气曲线 + 预报块 + 当前天气状态，实时切换晴天/小雨/中雨/暴雨、积水深度 (mm) 与赛道温度，3D 雨效、抓地力与 AI 进站策略同步响应。

### 🔧 2. 全车队进站指挥 & 轮胎 / 燃油 / ERS / DRS 策略总控
### 🔧 2. All-Teams Pit Stop & Tyre / Fuel / ERS / DRS Strategy Command
- **默认 100% 原版游戏 AI 自动**：用户不操作的任何车手或策略字段，修改器 **零写入**，完全交由游戏原版 AI 自主决策。
- **Zero-touch native AI by default**: Untouched cars and fields receive zero writes.
- **指挥全部 20/22 辆赛车进站换胎**：通过游戏官方指令队列 (`ARaceSimManager + 0x770`) 指挥本队或任意对手车手（或一键全部对手）**本圈进站** 换上指定配方（硬胎 H / 中性胎 M / 软胎 S / 半雨胎 I / 全雨胎 W）并可选顺便更换前翼；赛车驶入维修区后自动交还游戏 AI。
- **单车 / 批量策略接管**：随时接管或恢复任意车手的 **轮胎推进 (Attack..Conserve)**、**燃油模式 (Push/Balanced/Conserve)**、**ERS 策略 (Deploy/Neutral/Harvest/TopUp)**、**DRS 尾翼控制（原版自动 / 强制常开 / 强制禁用）**、**ERS 攻防辅助**、**超车/防守/脏空气/避路肩/让队友**，一键恢复单车或全场游戏 AI 自动。

### 🤖 3. AI 赛场操盘导演（支持接入 LLM API）
### 🤖 3. Autonomous AI Race Director (LLM Puppetmaster Mode)
- **支持接入任意主流大模型 API**：原生支持 **Google Gemini**、**OpenAI**、**DeepSeek**、**OpenRouter**、**SiliconFlow**、**Ollama 本地免费模型** 与自定义 OpenAI 兼容接口（100% Python 标准库，零依赖；密钥仅保存在本地被 `.gitignore` 忽略的 `config.json`）。
- **自然语言剧情操盘**：只需直接描述你想要的比赛走势（例如「让 10 名外发车的拉塞尔先靠锁胎/ERS/轻油追到前排，到达前排后立刻松手与我车队公平比拼轮对轮」或「让 19 名发车的惠肯伯格逆袭夺冠」），AI 会按周期读取实时遥测并三阶渐进操盘（优先速度/策略/进站，必要时再低频制造失误）。
- **程序级硬护栏 (Hard Guardrails)**：系统提示词与底层执行器双重锁定——**绝不修改天气**、**绝不直接触发安全车 / VSC / 红旗 / 黄旗**、单轮最多 1 次事故、大/小事故独立 SimTime 冷却与全场次数上限，确保比赛真实自然。
- 支持在 **网页完整版** 与 **游戏内悬浮窗 (`🤖AI` 分页)** 双端实时启停、修改指令与查看 AI 推理日志。

### 🌟 4. 全车手能力修改 & 跨车手能力复制（支持 F1 / F2 / F3 / 青训 / 自由车手）
### 🌟 4. All-Drivers Ability Editor & Cross-Driver Cloning (F1 / F2 / F3 / Free Agents)
- **覆盖存档内全部 173+ 名车手**（支持实时搜索如 `Antonelli / Kimi / Verstappen`，按赛事筛选 F1 / F1青训 / F2 / F3 / 自由车手）。
- **一键复制其他车手能力**：可将任意源车手（如 Max Verstappen）的 9 项核心能力、成长潜力、激进度、商业价值与超级驾照一键复制给目标车手（如 2024 赛季的 Kimi Antonelli），并支持 `±` 整体微调偏移与「2026 主力新星 (~86)」「2026 争冠顶级 (~91)」等一键模板。

### 🪟 5. 游戏内半透明悬浮窗 + 网页完整版 + 离线 `.sav` 存档编辑器
### 🪟 5. In-Game Overlay HUD + Web Pit-Wall Full Edition + Offline `.sav` Editor
- **In-Game Overlay HUD (`core/overlay_hud.py`)**：无边框半透明置顶浮窗，按 **`F9`** 或 **`Insert`** 在游戏内随时展开/收起为迷你药丸，支持一键切游戏为无边框全屏、随游戏自动启动/退出（`core/auto_watch.py`）。
- **Web Pit-Wall Full Edition (`web/`)**：完整浏览器大屏面板，除全部实时功能外，还支持 **离线 `.sav` 存档编辑**（排位成绩/杆位/发车罚退、车队资金、9 项车手能力值、部件耐久修复、赛历天气与安全车概率、自动备份与还原、317 张表 SQLite 终端）。
- **中英双语即时切换 (Bilingual ZH / EN)**：TUI 启动器、游戏内悬浮窗、网页完整版与后端提示均支持 **简体中文 / English** 一键切换。

---

## 🚀 快速开始 / Quick Start

### 环境要求 / Requirements
- **OS**: Windows 10 / 11 (64-bit)
- **Python**: Python 3.9+（仅使用标准库，无需 `pip install` / Standard library only, no `pip install` needed）
- **Game**: 正版 **F1® Manager 2024** (Steam / Epic, PC `v1.11.0-CL-498643`)

### 启动步骤 / How to Launch
1. 双击根目录唯一的启动脚本 **`F1M24_Trainer.bat`**（如游戏以管理员权限运行，请右键以管理员身份运行）。
   Double-click **`F1M24_Trainer.bat`** (run as Administrator only if the game runs elevated).
2. 欣赏 **F1 赛车 × Gemini 星芒划过天空** TrueColor TUI 开场动画（按任意键可跳过）。
   Enjoy the TrueColor TUI splash animation (press any key to skip).
3. 选择界面语言（`[1] 简体中文` / `[2] English`）。
   Select your preferred language (`[1] 简体中文` / `[2] English`).
4. 阅读开源信息、**GNU GPL-3.0** 协议与 **免责声明**，显式输入 `Y` / `YES` / `同意` 确认后进入启动菜单。
   Review the open-source notice, **GPL-3.0**, and **Legal Disclaimer**, then type `YES` / `Y` to confirm.
5. 选择要启动的版本：
   - `[1]` **游戏内悬浮修改器 (In-Game Overlay HUD)** — 推荐
   - `[2]` **网页完整版 (Web Pit-Wall Full Edition)**
   - `[3]` **双开模式 (Overlay HUD + Web Edition)**
   - `[4]` **开启/关闭「随游戏自动启动」(Toggle Auto-Start With Game)**

### 游戏内快捷键 / In-Game Hotkeys
| 快捷键 / Hotkey | 功能 / Action |
| :--- | :--- |
| `F9` / `Insert` | 展开 / 收起游戏内悬浮修改器 / Expand or collapse In-Game Overlay HUD |
| 拖拽顶栏 / Drag top bar | 自由拖动浮窗位置 / Move Overlay HUD freely |

---

## 📁 项目结构 / Project Structure

```text
F1M24_OfflineTrainer/
├── F1M24_Trainer.bat       # 唯一统一启动脚本 (Pure ASCII CRLF)
├── launcher_tui.py         # TrueColor F1 × Gemini 开场动画 + 语言/协议/免责声明/版本启动器
├── f1m24_trainer.py        # 本地离线 HTTP API 服务 + Overlay/Web 入口
├── core/
│   ├── live_memory.py      # Win32 实时内存引擎 (零 DLL 注入 · 零存档 RAM 名单 · 进站/策略/天气/事故)
│   ├── ai_director.py      # LLM AI 赛场操盘导演引擎 (OpenAI/Gemini API · 禁改天气/赛会与低频事故硬护栏)
│   ├── overlay_hud.py      # Tkinter + Win32 半透明置顶游戏内悬浮修改器 (ZH/EN · 含 AI 控制分页)
│   ├── auto_watch.py       # 轻量随游戏自动启动守护进程
│   ├── i18n.py             # 中英双语字典与配置持久化
│   ├── enums.py            # 游戏枚举、赛道与车队元数据 (ZH/EN)
│   ├── save_io.py          # UE5 GVAS + Zlib .sav 无损解包/重打包与自动备份
│   └── db_service.py       # SQLite 离线生涯/排位存档业务服务
├── web/
│   ├── index.html          # 网页完整版 Pit-Wall 界面
│   ├── i18n.js             # 网页端中英双语引擎
│   ├── app.js              # 前端交互控制器
│   └── style.css           # F1 暗黑维修墙主题样式
├── LICENSE                 # GNU General Public License v3.0
└── README.md               # 本说明文档
```

---

## ⚠️ 免责声明 / Legal Disclaimer

1. **与 Formula 1® / FIA 无关联 / No Affiliation with Formula 1® or FIA**
   本项目为独立、非官方、开源社区爱好工具，与 **Formula One Licensing B.V.**、**Formula One World Championship Limited**、**Formula 1® (F1®)** 品牌及 **国际汽车联合会 (FIA)** 没有任何关联、授权、赞助或背书关系。所有 Formula 1 相关商标、车队名、车手名与赛道名均归其各自合法权利人所有。

   This project is an independent, unofficial, fan-made open-source tool and is **NOT** affiliated with, endorsed by, sponsored by, or connected to **Formula One Licensing B.V.**, **Formula One World Championship Limited**, **Formula 1® (F1®)**, or the **FIA**. All trademarks, team names, driver names, and circuit names belong to their respective owners.

2. **与 Frontier Developments plc 无关联 / No Affiliation with Frontier Developments plc**
   本项目与《**F1® Manager 2024**》开发商及发行商 **Frontier Developments plc** 没有任何官方关联或认可。本仓库 **不包含、亦不分发** 任何受版权保护的游戏文件、二进制、美术资源或加密破解；用户必须通过 Steam / Epic 等合法渠道拥有正版游戏。

   This software is **NOT** affiliated with, authorized by, or endorsed by **Frontier Developments plc**, developer and publisher of **F1® Manager 2024**. No copyrighted game assets, binaries, or DRM bypasses are distributed in this repository; users must own a legitimate copy of the game.

3. **仅限单机离线使用与风险自担 / Offline Single-Player Use & User Responsibility**
   本工具仅供单机离线个人娱乐、学习与技术研究，严禁用于商业用途或任何违法违规场景。修改实时进程内存或存档文件存在导致游戏崩溃或存档损坏的固有风险，使用前请做好存档备份，相关风险与后果由用户自行承担。

   Intended strictly for offline single-player personal use and educational research. Modifying live process memory or save files carries inherent risk of crashes or save corruption. Always maintain backups — you use this software entirely at your own risk.

4. **开源协议与无担保条款 / License & No Warranty (GPL-3.0)**
   本项目依据 **GNU General Public License v3.0 (GPL-3.0)** 开源发布。依据协议第 15–16 条，本软件按 **“现状 (AS-IS)”** 提供，不附带任何明示或默示担保。完整许可条款请参阅 [LICENSE](LICENSE)。

   Licensed under the **GNU General Public License v3.0 (GPL-3.0)**. Distributed **"AS IS"** without warranty of any kind, express or implied (see Sections 15–16 of [LICENSE](LICENSE)).
