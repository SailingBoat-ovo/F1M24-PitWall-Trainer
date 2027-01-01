"""F1 Manager 2024 Pit-Wall Trainer — Cinema-Grade TrueColor TUI Launcher.

Features:
  1. 24-bit ANSI TrueColor splash animation:
     A Formula 1 racing car streaking across a pit-straight track while a radiant
     Gemini 4-pointed sparkle arcs across the starry twilight sky above.
  2. Bilingual language selector (Simplified Chinese / English).
  3. Open-source repository link & GNU GPL-3.0 license notice.
  4. Mandatory legal disclaimer (Formula 1 / FIA & Frontier Developments plc)
     requiring explicit user confirmation before continuing.
  5. Edition selector: In-Game Overlay HUD, Web Pit-Wall Full Edition, Dual Mode,
     or Toggle Auto-Start With Game.

100% Python stdlib, zero external dependencies.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

TRAINER_ROOT = Path(__file__).resolve().parent
if str(TRAINER_ROOT) not in sys.path:
    sys.path.insert(0, str(TRAINER_ROOT))

from core.i18n import (
    APP_VERSION,
    LICENSE_NAME,
    LICENSE_URL,
    REPO_URL,
    load_saved_lang,
    normalize_lang,
    save_lang,
)

# ---------------------------------------------------------------------------
# ANSI TrueColor Helpers & Win32 Console Setup
# ---------------------------------------------------------------------------
RST = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
HOME = "\x1b[H"
CLEAR_SCREEN = "\x1b[2J\x1b[H"


def fg(r: int, g: int, b: int) -> str:
    return f"\x1b[38;2;{max(0, min(255, r))};{max(0, min(255, g))};{max(0, min(255, b))}m"


def bg(r: int, g: int, b: int) -> str:
    return f"\x1b[48;2;{max(0, min(255, r))};{max(0, min(255, g))};{max(0, min(255, b))}m"


def lerp_rgb(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def gemini_gradient(t: float) -> Tuple[int, int, int]:
    """Smooth Google-Gemini signature 4-stop RGB gradient."""
    stops = [
        (66, 133, 244),   # Sapphire Blue  #4285F4
        (155, 114, 203),  # Amethyst       #9B72CB
        (217, 101, 112),  # Coral Rose     #D96570
        (249, 171, 0),    # Starlight Gold #F9AB00
    ]
    t = max(0.0, min(1.0, t))
    scaled = t * (len(stops) - 1)
    idx = min(len(stops) - 2, int(scaled))
    return lerp_rgb(stops[idx], stops[idx + 1], scaled - idx)


def setup_console() -> bool:
    """Configure UTF-8 + Win32 VT100 TrueColor mode; return True if ANSI is ready."""
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if os.name != "nt":
        return True

    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.SetConsoleOutputCP(65001)
        k32.SetConsoleCP(65001)
        k32.SetConsoleTitleW("F1 Manager 2024 Pit-Wall Trainer · Launcher")
        STD_OUTPUT_HANDLE = -11
        ENABLE_PROCESSED_OUTPUT = 0x0001
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        h = k32.GetStdHandle(STD_OUTPUT_HANDLE)
        if h and h != -1:
            mode = ctypes.c_uint32()
            if k32.GetConsoleMode(h, ctypes.byref(mode)):
                k32.SetConsoleMode(
                    h, mode.value | ENABLE_PROCESSED_OUTPUT | ENABLE_VIRTUAL_TERMINAL_PROCESSING
                )
        return True
    except Exception:
        return False


def _key_pressed() -> bool:
    if os.name != "nt":
        return False
    try:
        import msvcrt

        if msvcrt.kbhit():
            while msvcrt.kbhit():
                msvcrt.getwch()
            return True
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# Cinema-Grade TrueColor Splash Animation: F1 Car + Gemini Sparkle in the Sky
# ---------------------------------------------------------------------------
CANVAS_W = 86
CANVAS_H = 22

# Deterministic starfield: (x, y, phase, glyph)
STARS: List[Tuple[int, int, float, str]] = [
    (5, 1, 0.2, "·"), (12, 2, 1.4, "✧"), (19, 1, 2.5, "·"), (27, 3, 0.8, "•"),
    (35, 1, 3.1, "·"), (44, 2, 1.9, "✧"), (53, 1, 0.5, "·"), (62, 3, 2.7, "•"),
    (71, 1, 1.1, "✧"), (79, 2, 3.6, "·"), (9, 4, 2.1, "·"), (23, 5, 0.4, "·"),
    (38, 4, 2.9, "✧"), (50, 5, 1.6, "·"), (66, 4, 0.9, "•"), (77, 5, 2.3, "✧"),
    (15, 7, 3.4, "·"), (31, 6, 1.2, "·"), (48, 7, 2.8, "·"), (60, 6, 0.7, "·"),
    (74, 7, 1.8, "·"), (4, 6, 2.4, "•"), (82, 4, 0.3, "·"),
]

# Sleek 3-row Formula 1 Racing Car silhouette (facing right ->)
F1_CAR_SPRITE = [
    # (row_offset, string, per-char color tag: W=wing, R=body, H=halo/cockpit, Y=DRS, T=tyre, S=nose)
    (0, "  ╔═╗      ▄███▄         ", "  WWW      HHRHH         "),
    (1, " ═╣█╠════▄██████████▄▄▄▄ ", " WWRWRRRRRRRRRRRRRRRSSSS "),
    (2, "  ╚═╝ (O)═══════════(O)▀ ", "  WWW TTTYYYYYYYYYYYTTTW "),
]

CAR_PALETTE: Dict[str, Tuple[int, int, int]] = {
    "R": (235, 20, 26),    # F1 Crimson Red
    "W": (226, 232, 240),  # Silver Carbon Wing
    "H": (255, 255, 255),  # Bright White Halo & Driver Helmet
    "Y": (250, 204, 21),   # Racing Gold Underfloor / Accents
    "T": (148, 163, 184),  # Pirelli Tyre Rim
    "S": (255, 65, 54),    # Nosecone Highlight
}


def _sky_bg_for_row(y: int) -> Tuple[int, int, int]:
    """Vertical twilight gradient from deep space navy to pit-straight glow."""
    if y <= 11:
        t = y / 11.0
        return lerp_rgb((7, 11, 26), (26, 20, 44), t)
    if y == 12:
        return (44, 18, 34)  # Horizon crimson glow
    if y == 13:
        return (28, 32, 44)  # Pit wall barrier
    if y in (14, 19):
        return (22, 26, 36)  # Kerb apron
    if 15 <= y <= 18:
        return (26, 30, 39)  # Tarmac asphalt
    return (11, 15, 25)      # Footer band


def render_splash_frame(frame_idx: int, total_frames: int) -> str:
    """Render one 86x22 24-bit TrueColor frame of F1 Car + Gemini Sparkle."""
    p = frame_idx / max(1, total_frames - 1)  # 0.0 -> 1.0
    # Smooth ease-out curve for cinematic acceleration
    p_ease = 1.0 - (1.0 - p) ** 2.1

    # Framebuffers: character, fg RGB, bg RGB, bold flag
    chars: List[List[str]] = [[" "] * CANVAS_W for _ in range(CANVAS_H)]
    fgs: List[List[Tuple[int, int, int]]] = [
        [(200, 210, 230)] * CANVAS_W for _ in range(CANVAS_H)
    ]
    bgs: List[List[Tuple[int, int, int]]] = [
        [_sky_bg_for_row(y)] * CANVAS_W for y in range(CANVAS_H)
    ]
    bolds: List[List[bool]] = [[False] * CANVAS_W for _ in range(CANVAS_H)]

    def put(x: int, y: int, ch: str, color: Tuple[int, int, int], bold: bool = False,
            bg_col: Optional[Tuple[int, int, int]] = None) -> None:
        if 0 <= x < CANVAS_W and 0 <= y < CANVAS_H:
            chars[y][x] = ch
            fgs[y][x] = color
            bolds[y][x] = bold
            if bg_col is not None:
                bgs[y][x] = bg_col

    # 1. Twinkling stars in upper twilight sky
    for sx, sy, phase, glyph in STARS:
        twinkle = 0.45 + 0.55 * math.sin(frame_idx * 0.25 + phase)
        col = lerp_rgb((55, 70, 110), (225, 240, 255), twinkle)
        put(sx, sy, glyph, col, bold=(twinkle > 0.85))

    # 2. Distant circuit floodlights & skyline silhouette along row 11-12
    skyline = "   ▄  ▄█▄   ▄█  ▄▄   ▄██▄    ▄   ▄█▄  ▄▄█▄   ▄   ▄██▄   ▄█  ▄▄   ▄█▄  ▄   ▄██▄  ▄   "
    for x in range(min(CANVAS_W, len(skyline))):
        if skyline[x] != " ":
            put(x, 12, skyline[x], (62, 42, 74))

    # 3. Gemini 4-pointed sparkle arcing smoothly across the night sky!
    # Trajectory: left (-4, 7.4) -> peak (42, 1.8) -> upper-right (77, 2.4)
    def gemini_pos(t: float) -> Tuple[float, float]:
        gx = -4.0 + 81.0 * t
        gy = 7.4 - 5.4 * math.sin(t * math.pi * 0.72)
        return gx, gy

    # Draw shimmering prismatic stardust ribbon behind the Gemini emblem
    trail_steps = 46
    for s in range(trail_steps, 0, -1):
        t_prev = p_ease - s * 0.011
        if t_prev < 0.0:
            continue
        tx_f, ty_f = gemini_pos(t_prev)
        tx, ty = int(round(tx_f)), int(round(ty_f))
        fade = 1.0 - (s / trail_steps)
        base_col = gemini_gradient((s / trail_steps) * 0.95)
        col = lerp_rgb(_sky_bg_for_row(max(0, min(11, ty))), base_col, fade ** 0.75)

        if s <= 6:
            glyph = "✦" if (s + frame_idx) % 2 == 0 else "━"
        elif s <= 16:
            glyph = "═" if s % 3 else "✧"
        elif s <= 28:
            glyph = "~" if s % 2 == 0 else "·"
        else:
            glyph = "·"
        put(tx, ty, glyph, col, bold=(s <= 10))

        # Secondary sparkle scatter above & below the comet ribbon
        if s % 4 == 0 and s <= 32:
            dy = -1 if ((s // 4) % 2 == 0) else 1
            sc_col = lerp_rgb(_sky_bg_for_row(max(0, min(11, ty + dy))), gemini_gradient(fade), fade * 0.7)
            put(tx, ty + dy, "✧" if s <= 14 else "·", sc_col)

    # Draw radiant 4-pointed Gemini star head (✦ with glowing cross-rays)
    gx_f, gy_f = gemini_pos(p_ease)
    gx, gy = int(round(gx_f)), int(round(gy_f))
    pulse = 0.75 + 0.25 * math.sin(frame_idx * 0.65)
    core_col = (255, 255, 255)
    inner_col = lerp_rgb((138, 180, 248), (255, 255, 255), pulse)
    ray_blue = (66, 133, 244)
    ray_purp = (182, 132, 245)
    ray_rose = (242, 118, 135)
    ray_gold = (252, 200, 72)

    put(gx, gy - 2, "│", ray_blue)
    put(gx, gy - 1, "▲", inner_col, bold=True)
    put(gx - 3, gy, "─", ray_rose)
    put(gx - 2, gy, "═", ray_purp, bold=True)
    put(gx - 1, gy, "◄", inner_col, bold=True)
    put(gx, gy, "✦", core_col, bold=True)
    put(gx + 1, gy, "►", inner_col, bold=True)
    put(gx + 2, gy, "═", ray_gold, bold=True)
    put(gx + 3, gy, "─", ray_gold)
    put(gx, gy + 1, "▼", inner_col, bold=True)
    put(gx, gy + 2, "│", ray_purp)
    put(gx - 1, gy - 1, "·", ray_blue)
    put(gx + 1, gy - 1, "·", ray_gold)
    put(gx - 1, gy + 1, "·", ray_rose)
    put(gx + 1, gy + 1, "·", ray_purp)

    # Subtle glowing "GEMINI" tag floating beside the star as it nears the crest
    if p > 0.35:
        alpha = min(1.0, (p - 0.35) / 0.25)
        g_lbl = "✦ GEMINI"
        lx = min(CANVAS_W - len(g_lbl) - 2, max(2, gx - 4))
        ly = min(9, gy + 3)
        for i, ch in enumerate(g_lbl):
            c = lerp_rgb(_sky_bg_for_row(ly), gemini_gradient(i / max(1, len(g_lbl) - 1)), alpha)
            put(lx + i, ly, ch, c, bold=True)

    # 4. Pit-Wall Barrier & Start Gantry Lights (row 13)
    for x in range(CANVAS_W):
        put(x, 13, "─", (72, 82, 104))
    # 5 F1 Start Lights: turn red 1..5 in early frames, then snap bright GREEN ("LIGHTS OUT!")
    lights_x = 34
    put(lights_x - 2, 13, "[", (140, 150, 175))
    put(lights_x + 17, 13, "]", (140, 150, 175))
    lit_count = min(5, int(p * 14) + 1)
    lights_out = p >= 0.36
    for i in range(5):
        lx = lights_x + i * 3 + 1
        if lights_out:
            put(lx, 13, "●", (34, 211, 138), bold=True)
        elif i < lit_count:
            put(lx, 13, "●", (239, 35, 42), bold=True)
        else:
            put(lx, 13, "○", (95, 98, 112))

    # 5. Scrolling Formula 1 Red & White Kerbs (rows 14 & 19)
    scroll = frame_idx * 2
    for x in range(CANVAS_W):
        block = ((x + scroll) // 4) % 2
        kcol = (225, 16, 22) if block == 0 else (241, 245, 249)
        put(x, 14, "▀", kcol, bold=True)
        put(x, 19, "▄", kcol, bold=True)

    # 6. Racing Track Surface (rows 15..18) with scrolling center dashes & checkered finish line
    for x in range(CANVAS_W):
        if ((x + scroll * 2) % 10) < 4:
            put(x, 17, "─", (76, 86, 108))
    # Checkered finish line near right edge (x = 76..77)
    for ry in range(15, 19):
        for dx in (0, 1):
            is_white = (ry + dx) % 2 == 0
            put(76 + dx, ry, "█", (245, 248, 252) if is_white else (24, 28, 38))

    # 7. Formula 1 Racing Car roaring across the track (left -> right)!
    # Starts at -26, accelerates across track to park cleanly at x = 48 in finale
    car_x = int(round(-24 + 73 * p_ease))
    car_y = 15

    # Blazing exhaust / slipstream streaks behind the F1 car
    streak_len = int(28 * (1.0 - 0.35 * p)) + 8
    for d in range(1, streak_len):
        sx = car_x - d + 2
        if sx < 0 or sx >= CANVAS_W:
            continue
        t = d / streak_len
        if d <= 5:
            col = lerp_rgb((255, 235, 120), (255, 110, 20), d / 5.0)
            put(sx, car_y + 1, "═" if d % 2 == 0 else "━", col, bold=True)
            if d <= 3:
                put(sx, car_y + 2, "»", (255, 165, 30), bold=True)
        else:
            col = lerp_rgb((235, 30, 35), (40, 44, 62), t)
            put(sx, car_y + 1, "─" if (d + frame_idx) % 2 == 0 else "-", col)
            if d % 3 == 0:
                put(sx, car_y, "·", lerp_rgb((250, 204, 21), (36, 40, 56), t))

    # Draw 3-row F1 car body (animate spinning wheel glyph between O / @)
    wheel_ch = "O" if (frame_idx % 2 == 0) else "@"
    for row_off, sprite_line, tag_line in F1_CAR_SPRITE:
        for i, ch in enumerate(sprite_line):
            if ch == " ":
                continue
            draw_ch = wheel_ch if ch == "O" else ch
            tag = tag_line[i] if i < len(tag_line) else "R"
            col = CAR_PALETTE.get(tag, (235, 20, 26))
            put(car_x + i, car_y + row_off, draw_ch, col, bold=(tag in ("R", "H", "S", "Y")))

    # 8. Neon Title Reveal in the Sky as the car passes mid-track!
    if p >= 0.42:
        rev = min(1.0, (p - 0.42) / 0.34)
        title_line = "F1 MANAGER 2024  ·  PIT-WALL TRAINER"
        sub_line = "LIVE WIN32 MEMORY  ×  IN-GAME HUD  ×  POWERED BY GEMINI ✦"
        tx0 = (CANVAS_W - len(title_line)) // 2 - 4
        sx0 = (CANVAS_W - len(sub_line)) // 2 - 2
        show_chars_t = int(len(title_line) * rev)
        show_chars_s = int(len(sub_line) * max(0.0, (rev - 0.15) / 0.85))
        for i in range(show_chars_t):
            c = lerp_rgb((255, 56, 56), (255, 238, 170), i / max(1, len(title_line) - 1))
            put(tx0 + i, 7, title_line[i], c, bold=True)
        for i in range(show_chars_s):
            c = gemini_gradient(i / max(1, len(sub_line) - 1))
            put(sx0 + i, 9, sub_line[i], c, bold=True)

    # 9. Footer strip (rows 20-21)
    prog_w = 32
    filled = int(round(prog_w * p))
    bar = "█" * filled + "░" * (prog_w - filled)
    footer_txt = f"  PIT-WALL TELEMETRY INIT  [{bar}]  {int(p * 100):3d}%  (Any key to skip)"
    for i, ch in enumerate(footer_txt[:CANVAS_W]):
        if 28 <= i < 28 + filled:
            col = gemini_gradient((i - 28) / max(1, prog_w - 1))
        elif 28 <= i < 28 + prog_w:
            col = (58, 68, 92)
        else:
            col = (148, 163, 184)
        put(i, 20, ch, col, bold=(28 <= i < 28 + filled))

    ver_txt = f"  v{APP_VERSION} · Pure Python Stdlib · Zero DLL Injection · GPL-3.0 Open Source"
    for i, ch in enumerate(ver_txt[:CANVAS_W]):
        put(i, 21, ch, (100, 116, 139))

    # Serialize framebuffer with minimal ANSI state transitions
    out: List[str] = []
    border_col = fg(56, 70, 102)
    out.append(f"{border_col}╔{'═' * CANVAS_W}╗{RST}")
    for y in range(CANVAS_H):
        row_parts = [f"{border_col}║{RST}"]
        last_state: Optional[Tuple[Tuple[int, int, int], Tuple[int, int, int], bool]] = None
        for x in range(CANVAS_W):
            st = (fgs[y][x], bgs[y][x], bolds[y][x])
            if st != last_state:
                r1, g1, b1 = st[0]
                r2, g2, b2 = st[1]
                row_parts.append(
                    f"\x1b[{'1;' if st[2] else '0;'}38;2;{r1};{g1};{b1};48;2;{r2};{g2};{b2}m"
                )
                last_state = st
            row_parts.append(chars[y][x])
        row_parts.append(f"{RST}{border_col}║{RST}")
        out.append("".join(row_parts))
    out.append(f"{border_col}╚{'═' * CANVAS_W}╝{RST}")
    return "\n".join(out)


def play_splash_animation(no_anim: bool = False) -> None:
    """Play the smooth 2.6s F1 + Gemini sky animation (or render final frame if skipped/non-TTY)."""
    is_tty = sys.stdout.isatty()
    total_frames = 60

    if no_anim or not is_tty:
        sys.stdout.write(render_splash_frame(total_frames - 1, total_frames) + "\n")
        sys.stdout.flush()
        return

    fps = 24.0
    frame_dt = 1.0 / fps
    sys.stdout.write(HIDE_CURSOR + CLEAR_SCREEN)
    sys.stdout.flush()
    try:
        for i in range(total_frames):
            t0 = time.perf_counter()
            sys.stdout.write(HOME + render_splash_frame(i, total_frames))
            sys.stdout.flush()
            if _key_pressed():
                # Jump cleanly to completed final frame
                sys.stdout.write(HOME + render_splash_frame(total_frames - 1, total_frames))
                sys.stdout.flush()
                break
            rem = frame_dt - (time.perf_counter() - t0)
            if rem > 0:
                time.sleep(rem)
        time.sleep(0.35)
        sys.stdout.write("\n")
        sys.stdout.flush()
    finally:
        sys.stdout.write(SHOW_CURSOR + RST)
        sys.stdout.flush()


# ---------------------------------------------------------------------------
# Bilingual Text Content (Language Select, Open-Source Info, Disclaimer, Menu)
# ---------------------------------------------------------------------------
TUI_TEXT: Dict[str, Dict[str, object]] = {
    "zh": {
        "os_title": "开源项目信息 · OPEN-SOURCE & LICENSE",
        "os_repo_lbl": "开源仓库地址 (GitHub)",
        "os_lic_lbl": "开源许可协议 (License)",
        "os_lic_desc": "本项目完全免费开源，遵循 GNU General Public License v3.0 (GPL-3.0) 协议发布。",
        "os_lic_note": "您可以自由使用、研究、修改和再分发源代码，但衍生作品必须继续以 GPL-3.0 协议开源并保留版权与免责声明。",
        "disc_title": "⚠️ 重要免责声明 · MANDATORY DISCLAIMER (请仔细阅读)",
        "disc_lines": [
            "1. 与 Formula 1® / FIA 无关联声明：",
            "   本软件为独立开源社区爱好工具，与 Formula One Licensing B.V.、Formula One World",
            "   Championship Limited、F1® / Formula 1® 品牌及国际汽车联合会 (FIA) 没有任何关联、",
            "   授权、赞助或合作关系。所有车队、车手与赛道商标均归其各自权利人所有。",
            "",
            "2. 与游戏开发商 Frontier Developments 无关联声明：",
            "   本软件与《F1® Manager 2024》开发商及发行商 Frontier Developments plc 没有任何",
            "   官方联系或背书。本项目不包含、亦不分发任何受版权保护的游戏文件、美术资源或加密破解；",
            "   用户须自行通过合法渠道（如 Steam / Epic）拥有正版游戏。",
            "",
            "3. 离线单机使用与数据安全风险：",
            "   本工具仅限单机离线个人娱乐、学习与技术研究使用，严禁用于任何商业牟利或违反法律法规",
            "   的用途。实时内存读写与存档修改存在导致游戏崩溃或存档异常的固有风险，使用前请做好",
            "   备份，一切使用后果由用户自行承担。",
            "",
            "4. GPL-3.0 无担保条款 (AS-IS)：",
            "   依据 GNU GPL-3.0 第 15–16 条，本软件按“现状”提供，不附带任何明示或默示担保。",
        ],
        "disc_prompt": "我已完整阅读并同意以上免责声明与 GPL-3.0 协议（请输入 Y / YES / 同意 继续，输入 N 退出）: ",
        "disc_need_confirm": "  [!] 必须显式输入 Y / YES / 同意 确认您已阅读免责声明，直接回车无法继续（输入 N 退出）。",
        "disc_declined": "您未同意免责声明，启动器已安全退出。",
        "menu_title": "🏎️  选择要启动的修改器版本 · LAUNCH EDITION",
        "opt_1": "[1] 🪟 游戏内悬浮修改器 (In-Game Overlay HUD)  ★ 推荐",
        "opt_1_sub": "       半透明置顶浮窗，按 F9/Insert 随时呼出收起，零存档支持生涯/精彩瞬间全模式",
        "opt_2": "[2] 🌐 网页完整版 (Web Pit-Wall Full Edition)",
        "opt_2_sub": "       浏览器全功能大屏（实时内存 + 全车队进站策略 + 离线排位/生涯/SQL 存档编辑）",
        "opt_3": "[3] 🚀 双开模式 (游戏内悬浮修改器 + 网页完整版同时开启)",
        "opt_3_sub": "       同时拥有游戏内快捷浮窗与浏览器完整后台面板",
        "opt_4": "[4] ⚡ 随游戏自动启动开关  [当前状态: {status}]",
        "opt_4_sub": "       开启后每次直接点 Steam 开游戏即自动弹出右上角浮窗，关游戏自动退出",
        "opt_5": "[5] 🌍 切换界面语言 (当前: 简体中文 -> English)",
        "opt_6": "[6] 🛑 彻底关闭所有后台修改器进程 (一键清理残留进程)",
        "opt_0": "[0] 🚪 退出启动器",
        "auto_on": "已开启 ON",
        "auto_off": "未开启 OFF",
        "menu_prompt": "请输入选项编号 [1/2/3/4/5/6/0] (默认 1): ",
        "invalid_choice": "  [!] 无效选项，请输入 1、2、3、4、5、6 或 0。",
        "stopped_all": "✅ 已彻底关闭所有后台修改器与自启监听进程！",
        "launching_hud": "🚀 正在启动【游戏内悬浮修改器 (Overlay HUD)】... 按 F9 / Insert 展开收起，窗口将自动关闭。",
        "launching_web": "🌐 正在启动【网页完整版 (Web Pit-Wall Edition)】... 浏览器即将自动打开！",
        "launching_both": "🚀 正在同时启动【游戏内悬浮修改器 + 网页完整版】...",
        "bye": "👋 已退出 F1M24 Pit-Wall Trainer 启动器，祝您比赛愉快！",
    },
    "en": {
        "os_title": "OPEN-SOURCE REPOSITORY & LICENSE",
        "os_repo_lbl": "GitHub Repository",
        "os_lic_lbl": "Open-Source License",
        "os_lic_desc": "This project is free & open-source software licensed under GNU GPL v3.0 (GPL-3.0).",
        "os_lic_note": "You may use, study, modify, and redistribute it under GPL-3.0, preserving copyright & disclaimers.",
        "disc_title": "⚠️  MANDATORY LEGAL DISCLAIMER (Please Read Carefully)",
        "disc_lines": [
            "1. No Affiliation with Formula 1® / FIA:",
            "   This project is an independent, unofficial, fan-made open-source tool. It is NOT",
            "   affiliated with, endorsed by, sponsored by, or connected to Formula One Licensing B.V.,",
            "   Formula One World Championship Limited, Formula 1® (F1®), or the FIA. All trademarks,",
            "   team names, driver names, and circuit names belong to their respective owners.",
            "",
            "2. No Affiliation with Frontier Developments plc:",
            "   This software is NOT affiliated with, authorized by, or endorsed by Frontier",
            "   Developments plc, developer and publisher of F1® Manager 2024. No copyrighted game",
            "   assets, binaries, or DRM bypasses are distributed. A legitimate copy of the game is required.",
            "",
            "3. Offline Single-Player Use & Data Safety:",
            "   Intended strictly for offline single-player personal entertainment and educational",
            "   research. Modifying live process memory or save files carries inherent risk of crashes",
            "   or save corruption. Always keep backups — you use this tool entirely at your own risk.",
            "",
            "4. GPL-3.0 No-Warranty Notice (AS-IS):",
            "   Per Sections 15–16 of the GNU General Public License v3.0, this software is provided",
            "   'AS IS', WITHOUT WARRANTY OF ANY KIND, express or implied.",
        ],
        "disc_prompt": "I have read and accept the Disclaimer & GPL-3.0 terms (type YES or Y to continue, N to exit): ",
        "disc_need_confirm": "  [!] You MUST explicitly type YES or Y to confirm reading the disclaimer (blank Enter is not accepted; type N to exit).",
        "disc_declined": "Disclaimer declined. Exiting launcher safely.",
        "menu_title": "🏎️  SELECT EDITION TO LAUNCH",
        "opt_1": "[1] 🪟 In-Game Overlay HUD  ★ Recommended",
        "opt_1_sub": "       Translucent always-on-top HUD (F9 / Insert), zero-save live RAM trainer for all modes",
        "opt_2": "[2] 🌐 Web Pit-Wall Full Edition",
        "opt_2_sub": "       Full browser dashboard (Live RAM + All-Teams Pit/Strategy + Qualifying/Career/SQL Save Editor)",
        "opt_3": "[3] 🚀 Dual Mode (In-Game Overlay HUD + Web Edition)",
        "opt_3_sub": "       Run both the compact In-Game HUD and full Web Pit-Wall UI together",
        "opt_4": "[4] ⚡ Toggle Auto-Start With Game  [Status: {status}]",
        "opt_4_sub": "       Automatically launches HUD whenever F1 Manager 2024 starts and exits when game closes",
        "opt_5": "[5] 🌍 Switch Language (Current: English -> 简体中文)",
        "opt_6": "[6] 🛑 Force Stop All Background Trainer Processes",
        "opt_0": "[0] 🚪 Exit Launcher",
        "auto_on": "ENABLED",
        "auto_off": "DISABLED",
        "menu_prompt": "Choose an option [1/2/3/4/5/6/0] (default 1): ",
        "invalid_choice": "  [!] Invalid option. Please enter 1, 2, 3, 4, 5, 6, or 0.",
        "stopped_all": "✅ Stopped all background trainer & watcher processes cleanly!",
        "launching_hud": "🚀 Launching In-Game Overlay HUD... Press F9 / Insert anytime. This console will close shortly.",
        "launching_web": "🌐 Launching Web Pit-Wall Full Edition... Opening in your browser!",
        "launching_both": "🚀 Launching both In-Game Overlay HUD + Web Full Edition...",
        "bye": "👋 Exited F1M24 Pit-Wall Trainer Launcher. Have a great race!",
    },
}


def print_rule(title: str, accent: Tuple[int, int, int] = (225, 6, 0)) -> None:
    r, g, b = accent
    bar = "━" * 84
    print(f"\n{fg(r, g, b)}{BOLD}┏{bar}┓{RST}")
    print(f"{fg(r, g, b)}{BOLD}┃  {fg(248, 250, 252)}{title}{RST}")
    print(f"{fg(r, g, b)}{BOLD}┗{bar}┛{RST}")


def choose_language(default_lang: str) -> str:
    """Prompt user to pick Simplified Chinese or English right after splash animation."""
    print_rule("🌐 请选择语言 / SELECT LANGUAGE", (66, 133, 244))
    d1 = " (默认 / Default)" if default_lang == "zh" else ""
    d2 = " (Default / 默认)" if default_lang == "en" else ""
    print(f"  {fg(250, 204, 21)}{BOLD}[1]{RST} 简体中文 (Simplified Chinese){fg(148, 163, 184)}{d1}{RST}")
    print(f"  {fg(96, 165, 250)}{BOLD}[2]{RST} English{fg(148, 163, 184)}{d2}{RST}")
    print()
    while True:
        try:
            raw = input(
                f"{fg(226, 232, 240)}{BOLD}  Select [1/2] (Enter = {'1' if default_lang == 'zh' else '2'}): {RST}"
            ).strip().lower()
        except EOFError:
            return default_lang
        if raw == "":
            lang = default_lang
            break
        if raw in ("1", "zh", "cn", "chinese", "中文"):
            lang = "zh"
            break
        if raw in ("2", "en", "eng", "english", "英语", "英文"):
            lang = "en"
            break
        print(f"  {fg(248, 113, 113)}Please enter 1 or 2 / 请输入 1 或 2。{RST}")
    save_lang(TRAINER_ROOT, lang)
    return lang


def show_opensource_and_confirm_disclaimer(lang: str) -> bool:
    """Display GitHub URL, GPL-3.0 license, and mandatory legal disclaimer; require explicit confirm."""
    t = TUI_TEXT[lang]

    # 1. Open-Source Repository & GPL-3.0 Info
    print_rule(str(t["os_title"]), (34, 197, 94))
    print(f"  {fg(148, 163, 184)}{t['os_repo_lbl']}:{RST}  {fg(96, 165, 250)}{BOLD}{REPO_URL}{RST}")
    print(f"  {fg(148, 163, 184)}{t['os_lic_lbl']}:{RST}  {fg(52, 211, 153)}{BOLD}{LICENSE_NAME}{RST}")
    print(f"  {fg(148, 163, 184)}License URL:{RST}            {fg(148, 163, 184)}{LICENSE_URL}{RST}")
    print(f"  {fg(226, 232, 240)}{t['os_lic_desc']}{RST}")
    print(f"  {fg(148, 163, 184)}{t['os_lic_note']}{RST}")

    # 2. Mandatory Legal Disclaimer (Formula 1 / FIA & Frontier Developments)
    print_rule(str(t["disc_title"]), (245, 158, 11))
    for line in t["disc_lines"]:  # type: ignore[union-attr]
        if line and line[0].isdigit():
            print(f"  {fg(253, 224, 71)}{BOLD}{line}{RST}")
        else:
            print(f"  {fg(226, 232, 240)}{line}{RST}")
    print()

    accept_tokens = {"y", "yes", "agree", "accept", "ok", "同意", "确认", "是"}
    decline_tokens = {"n", "no", "q", "quit", "exit", "decline", "不同意", "拒绝", "退出", "否"}

    while True:
        try:
            ans = input(f"{fg(253, 224, 71)}{BOLD}  {t['disc_prompt']}{RST}").strip().lower()
        except EOFError:
            return False
        if ans in accept_tokens:
            return True
        if ans in decline_tokens:
            print(f"\n  {fg(248, 113, 113)}{t['disc_declined']}{RST}\n")
            return False
        print(f"{fg(248, 113, 113)}{t['disc_need_confirm']}{RST}")


def _find_pythonw() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        return str(exe)
    cand = exe.with_name("pythonw.exe")
    if cand.is_file():
        return str(cand)
    return str(exe)


def launch_trainer(mode: str, lang: str, dry_run: bool = False) -> int:
    """Spawn f1m24_trainer.py detached in the chosen edition & language."""
    pyw = _find_pythonw()
    script = str(TRAINER_ROOT / "f1m24_trainer.py")
    cmd = [pyw, script, "--lang", lang]
    if mode == "web":
        cmd.append("--web-only")
    elif mode == "both":
        cmd.extend(["--with-web", "--auto-exit"])
    else:
        # Auto-exit 4s after F1Manager24.exe closes so pythonw.exe NEVER stays resident on desktop!
        cmd.append("--auto-exit")

    t = TUI_TEXT[lang]
    if mode == "hud":
        print(f"\n  {fg(52, 211, 153)}{BOLD}{t['launching_hud']}{RST}")
    elif mode == "web":
        print(f"\n  {fg(96, 165, 250)}{BOLD}{t['launching_web']}{RST}")
    else:
        print(f"\n  {fg(250, 204, 21)}{BOLD}{t['launching_both']}{RST}")

    if dry_run:
        print("DRY_RUN_CMD=" + json.dumps({"mode": mode, "lang": lang, "cmd": cmd}, ensure_ascii=False))
        return 0

    CREATE_NO_WINDOW = 0x08000000
    DETACHED_PROCESS = 0x00000008
    flags = (CREATE_NO_WINDOW | DETACHED_PROCESS) if os.name == "nt" else 0
    subprocess.Popen(
        cmd,
        cwd=str(TRAINER_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
    )
    time.sleep(1.1)
    return 0


def run_launch_menu(lang: str, dry_run: bool = False) -> int:
    """Interactive edition selector loop (HUD / Web / Both / Auto-Start / Switch Lang / Exit)."""
    from core.auto_watch import disable_autostart, enable_autostart, is_autostart_enabled

    while True:
        t = TUI_TEXT[lang]
        auto_on = is_autostart_enabled()
        status_str = str(t["auto_on"] if auto_on else t["auto_off"])
        st_col = fg(52, 211, 153) if auto_on else fg(148, 163, 184)

        print_rule(str(t["menu_title"]), (225, 6, 0))
        print(f"  {fg(248, 250, 252)}{BOLD}{t['opt_1']}{RST}")
        print(f"  {fg(148, 163, 184)}{t['opt_1_sub']}{RST}\n")
        print(f"  {fg(96, 165, 250)}{BOLD}{t['opt_2']}{RST}")
        print(f"  {fg(148, 163, 184)}{t['opt_2_sub']}{RST}\n")
        print(f"  {fg(250, 204, 21)}{BOLD}{t['opt_3']}{RST}")
        print(f"  {fg(148, 163, 184)}{t['opt_3_sub']}{RST}\n")
        print(f"  {st_col}{BOLD}{str(t['opt_4']).format(status=status_str)}{RST}")
        print(f"  {fg(148, 163, 184)}{t['opt_4_sub']}{RST}\n")
        print(f"  {fg(192, 132, 252)}{t['opt_5']}{RST}")
        print(f"  {fg(248, 113, 113)}{t['opt_6']}{RST}")
        print(f"  {fg(148, 163, 184)}{t['opt_0']}{RST}\n")

        try:
            choice = input(f"{fg(226, 232, 240)}{BOLD}  {t['menu_prompt']}{RST}").strip().lower()
        except EOFError:
            return 0

        if choice in ("", "1", "hud", "overlay"):
            return launch_trainer("hud", lang, dry_run=dry_run)
        if choice in ("2", "web"):
            return launch_trainer("web", lang, dry_run=dry_run)
        if choice in ("3", "both", "all"):
            return launch_trainer("both", lang, dry_run=dry_run)
        if choice == "4":
            if dry_run:
                print(f"  [DRY-RUN] toggle autostart (currently {auto_on})")
                continue
            if auto_on:
                ok, msg = disable_autostart(lang=lang)
            else:
                ok, msg = enable_autostart(TRAINER_ROOT, lang=lang)
            col = fg(52, 211, 153) if ok else fg(248, 113, 113)
            print(f"\n  {col}{BOLD}{msg}{RST}")
            continue
        if choice == "5":
            lang = save_lang(TRAINER_ROOT, "en" if lang == "zh" else "zh")
            continue
        if choice == "6":
            from f1m24_trainer import shutdown_existing_instance
            from core.auto_watch import stop_running_watcher
            shutdown_existing_instance(18024, TRAINER_ROOT)
            stop_running_watcher()
            print(f"\n  {fg(52, 211, 153)}{BOLD}{t['stopped_all']}{RST}")
            continue
        if choice in ("0", "q", "exit"):
            print(f"\n  {fg(148, 163, 184)}{t['bye']}{RST}\n")
            return 0
        print(f"{fg(248, 113, 113)}{t['invalid_choice']}{RST}")


def main() -> int:
    parser = argparse.ArgumentParser(description="F1 Manager 2024 Pit-Wall Trainer TUI Launcher")
    parser.add_argument("--no-anim", action="store_true", help="Skip splash animation and render final frame")
    parser.add_argument("--dry-run", action="store_true", help="Print launch command instead of spawning trainer")
    parser.add_argument("--lang", choices=["zh", "en"], default=None, help="Pre-selected default language")
    args = parser.parse_args()

    setup_console()
    play_splash_animation(no_anim=args.no_anim)

    default_lang = normalize_lang(args.lang) if args.lang else load_saved_lang(TRAINER_ROOT)
    lang = choose_language(default_lang)
    if not show_opensource_and_confirm_disclaimer(lang):
        return 0
    return run_launch_menu(lang, dry_run=args.dry_run)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.stdout.write(SHOW_CURSOR + RST + "\n")
        sys.exit(0)
