"""Native HiDPI frameless translucent In-Game Overlay HUD for F1 Manager 2024.

100% pure Python stdlib (tkinter + Win32 ctypes) — zero DLL injection, zero DX11/DX12 hooks,
100% compatible with Denuvo Anti-Tamper when F1 Manager 2024 runs in Borderless Fullscreen
(FullscreenMode=1) or Windowed mode.

Global Hotkeys (active even while F1 Manager 2024 has focus):
  - F9 or Insert       : Expand / Collapse In-Game Overlay HUD
  - Ctrl + Shift + F1  : Trigger Live Red Flag
  - Ctrl + Shift + F2  : Deploy Live Safety Car
  - Ctrl + Shift + F3  : Toggle Player Team Full Freeze (Fuel + Tyres + ERS + No Damage)
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import queue
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import tkinter as tk
from tkinter import ttk

from .auto_watch import disable_autostart, enable_autostart, is_autostart_enabled
from .i18n import HUD_STRAT_CHOICES, HUD_STRINGS, normalize_lang
from .live_memory import LiveMemoryTrainer

# ---------------------------------------------------------------------------
# Win32 Window & Hotkey Constants (64-bit safe)
# ---------------------------------------------------------------------------
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wt.DWORD

user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    shcore = ctypes.WinDLL("shcore", use_last_error=True)
except Exception:
    shcore = None

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000

HWND_TOPMOST = ctypes.c_void_p(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

VK_INSERT = 0x2D
VK_F1 = 0x70
VK_F2 = 0x71
VK_F3 = 0x72
VK_F9 = 0x78
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

HOTKEY_TOGGLE_F9 = 101
HOTKEY_TOGGLE_INS = 102
HOTKEY_RED_FLAG = 103
HOTKEY_SAFETY_CAR = 104
HOTKEY_FREEZE_TOGGLE = 105


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wt.HWND),
        ("message", wt.UINT),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", wt.DWORD),
        ("pt", wt.POINT),
    ]


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND

user32.SetWindowPos.argtypes = [wt.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.SetWindowPos.restype = wt.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wt.HWND

user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wt.BOOL

user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL

user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL

user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD

user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL

user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL

user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL

user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
user32.PeekMessageW.restype = wt.BOOL

user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = wt.BOOL

user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
user32.PostThreadMessageW.restype = wt.BOOL

if ctypes.sizeof(ctypes.c_void_p) == 8:
    user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _get_wlong = user32.GetWindowLongPtrW
    _set_wlong = user32.SetWindowLongPtrW
else:
    user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowLongW.restype = ctypes.c_long
    _get_wlong = user32.GetWindowLongW
    _set_wlong = user32.SetWindowLongW


def enable_high_dpi() -> None:
    """Enable Per-Monitor V2 DPI awareness so overlay text is razor-sharp on 2K/4K monitors."""
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wt.BOOL
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        if shcore is not None:
            shcore.SetProcessDpiAwareness(2)
            return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def find_game_window(target_pid: Optional[int] = None) -> Optional[Tuple[int, Tuple[int, int, int, int]]]:
    """Locate the main visible F1 Manager 2024 window HWND and (left, top, right, bottom) rect."""
    best: Optional[Tuple[int, int, Tuple[int, int, int, int]]] = None  # (area, hwnd, rect)
    title_buf = ctypes.create_unicode_buffer(256)

    def _cb(hwnd: int, _lparam: int) -> bool:
        nonlocal best
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        matched = False
        if target_pid and pid.value == target_pid:
            matched = True
        elif not target_pid:
            user32.GetWindowTextW(hwnd, title_buf, 256)
            t = title_buf.value.lower()
            if "f1" in t and "manager" in t and "2024" in t and "修改器" not in t and "trainer" not in t:
                matched = True
        if not matched:
            return True

        rc = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return True
        w = rc.right - rc.left
        h = rc.bottom - rc.top
        if w < 640 or h < 400:
            return True
        area = w * h
        if best is None or area > best[0]:
            best = (area, int(hwnd), (int(rc.left), int(rc.top), int(rc.right), int(rc.bottom)))
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    if best is None:
        return None
    return (best[1], best[2])


# ---------------------------------------------------------------------------
# GameUserSettings.ini Borderless Fullscreen Helper
# ---------------------------------------------------------------------------
def get_game_ini_path() -> Path:
    local_app = os.environ.get("LOCALAPPDATA", "")
    return Path(local_app) / "F1Manager24" / "Saved" / "Config" / "Windows" / "GameUserSettings.ini"


def read_fullscreen_mode() -> Optional[int]:
    p = get_game_ini_path()
    if not p.is_file():
        return None
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"^\s*FullscreenMode\s*=\s*(\d+)", txt, flags=re.MULTILINE)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def set_borderless_fullscreen() -> Tuple[bool, str]:
    """Switch F1 Manager 2024 GameUserSettings.ini to Borderless Windowed Fullscreen (FullscreenMode=1)."""
    p = get_game_ini_path()
    if not p.is_file():
        return False, f"未找到配置文件：{p}"
    try:
        bak = p.with_suffix(".ini.trainer_bak")
        if not bak.exists():
            shutil.copy2(p, bak)
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for key in ("FullscreenMode", "LastConfirmedFullscreenMode", "PreferredFullscreenMode"):
            if re.search(rf"^\s*{key}\s*=", txt, flags=re.MULTILINE):
                txt = re.sub(rf"^(\s*{key}\s*=\s*)\d+", r"\g<1>1", txt, flags=re.MULTILINE)
            else:
                txt += f"\n{key}=1\n"
        p.write_text(txt, encoding="utf-8")
        return True, "已将配置改为「无边框全屏 (FullscreenMode=1)」！若游戏已开启，请在游戏设置→显示模式切换为「无边框窗口」或重启游戏生效。"
    except Exception as exc:
        return False, f"修改配置文件失败：{exc}"


# ---------------------------------------------------------------------------
# Global Hotkey Listener Thread (Zero-Polling Blocking GetMessageW!)
# ---------------------------------------------------------------------------
class GlobalHotkeyThread(threading.Thread):
    def __init__(self, out_queue: "queue.Queue[int]", wake_cb: Optional[Callable[[], None]] = None):
        super().__init__(name="F1M24-GlobalHotkeys", daemon=True)
        self.out_queue = out_queue
        self.wake_cb = wake_cb
        self._stop_evt = threading.Event()
        self.win32_tid: int = 0
        self.registered_ids: List[int] = []

    def stop(self) -> None:
        self._stop_evt.set()
        if self.win32_tid:
            try:
                user32.PostThreadMessageW(self.win32_tid, WM_QUIT, 0, 0)
            except Exception:
                pass

    def run(self) -> None:
        self.win32_tid = int(kernel32.GetCurrentThreadId())
        msg = MSG()
        # Force creation of thread Win32 message queue before stop() could post WM_QUIT
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        if self._stop_evt.is_set():
            return

        bindings = [
            (HOTKEY_TOGGLE_F9, MOD_NOREPEAT, VK_F9),
            (HOTKEY_TOGGLE_INS, MOD_NOREPEAT, VK_INSERT),
            (HOTKEY_RED_FLAG, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_F1),
            (HOTKEY_SAFETY_CAR, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_F2),
            (HOTKEY_FREEZE_TOGGLE, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_F3),
        ]
        for hk_id, mod, vk in bindings:
            try:
                if user32.RegisterHotKey(None, hk_id, mod, vk):
                    self.registered_ids.append(hk_id)
            except Exception:
                pass

        try:
            # Block at 0.00% CPU in kernel until a registered hotkey fires or WM_QUIT arrives!
            while not self._stop_evt.is_set():
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0 or msg.message == WM_QUIT:
                    break
                if msg.message == WM_HOTKEY:
                    self.out_queue.put(int(msg.wParam))
                    if self.wake_cb:
                        try:
                            self.wake_cb()
                        except Exception:
                            pass
        finally:
            for hk_id in self.registered_ids:
                try:
                    user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# Color Palette (F1 Pit-Wall Dark Telemetry HUD)
# ---------------------------------------------------------------------------
BG = "#0d1119"
BG_PANEL = "#141a26"
BG_CARD = "#192030"
BG_INPUT = "#0e131d"
BG_HOVER = "#232d42"
BORDER = "#2a354d"
TEXT = "#eef2f8"
MUTED = "#8d9bb5"
F1_RED = "#e10600"
RED = "#dc2626"
AMBER = "#d99b00"
ORANGE = "#ea580c"
GREEN = "#10b981"
BLUE = "#2563eb"
CYAN = "#0891b2"


class InGameOverlayHUD:
    """Frameless translucent topmost Pit-Wall HUD that floats seamlessly over F1 Manager 2024."""

    def __init__(
        self,
        live: LiveMemoryTrainer,
        open_web_cb: Optional[Callable[[], None]] = None,
        shutdown_cb: Optional[Callable[[], None]] = None,
        start_collapsed: bool = False,
        auto_exit: bool = False,
        lang: str = "zh",
        on_lang_change: Optional[Callable[[str], None]] = None,
        ai_director: Any = None,
    ):
        self.live = live
        self.ai_director = ai_director
        self.open_web_cb = open_web_cb
        self.shutdown_cb = shutdown_cb
        self.collapsed = start_collapsed
        self.auto_exit = auto_exit
        self.lang = normalize_lang(lang)
        self.on_lang_change = on_lang_change
        self._seen_game_running = False
        self._game_gone_since: Optional[float] = None
        self._docked_to_pid: Optional[int] = None
        self._prev_fg_was_game = False
        self._lbl_cache: Dict[int, Tuple[Any, ...]] = {}
        self._combo_cache: Dict[int, Tuple[str, ...]] = {}

        # Default to 1.0 (100% opaque, NO WS_EX_LAYERED!) so Windows 10/11 DWM + DX12
        # keeps Hardware Flip / Multiplane Overlay (MPO) & G-Sync at full native FPS!
        self.alpha = 1.0
        self.only_in_game = False
        self.user_dragged = False
        self.hidden_by_focus = False
        self.last_game_rect: Optional[Tuple[int, int, int, int]] = None
        self.last_live_data: Optional[Dict[str, Any]] = None
        self.selected_car_index: Optional[int] = None
        self._poll_busy = False
        self._closing = False
        self._drag_offset = (0, 0)
        self._car_rows_cache: List[Dict[str, Any]] = []
        self._car_map_by_label: Dict[str, int] = {}
        self._strat_car_map: Dict[str, int] = {}
        self._strat_selected_ci: Optional[int] = None
        self._pit_compound: int = 2  # Default Soft (S)

        self.cmd_queue: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
        self.hk_queue: "queue.Queue[int]" = queue.Queue()
        self.hk_thread = GlobalHotkeyThread(self.hk_queue, wake_cb=self._wake_tk_queue)

        self.root: Optional[tk.Tk] = None
        self.hwnd: int = 0
        self.scale: float = 1.0
        self.exp_w = 456
        self.exp_h = 740
        self.col_w = 196
        self.col_h = 36

    def _t(self, key: str, **kwargs: Any) -> str:
        tbl = HUD_STRINGS.get(self.lang, HUD_STRINGS["zh"])
        s = tbl.get(key, HUD_STRINGS["zh"].get(key, key))
        return s.format(**kwargs) if kwargs else s

    # ------------------------------------------------------------------
    # Thread-safe External Control (callable from HTTP server thread)
    # ------------------------------------------------------------------
    def _wake_tk_queue(self) -> None:
        if self.root and not self._closing:
            try:
                self.root.event_generate("<<TrainerQueueWake>>", when="tail")
            except Exception:
                pass

    def request_show(self) -> None:
        self.cmd_queue.put(("show_expand", None))
        self._wake_tk_queue()

    def request_toggle(self) -> None:
        self.cmd_queue.put(("toggle", None))
        self._wake_tk_queue()

    def request_lang(self, lang: str) -> None:
        self.cmd_queue.put(("set_lang", normalize_lang(lang)))
        self._wake_tk_queue()

    def request_close(self) -> None:
        self.cmd_queue.put(("close", None))
        self._wake_tk_queue()

    # ------------------------------------------------------------------
    # Main GUI Lifecycle (runs on main thread)
    # ------------------------------------------------------------------
    def run(self) -> None:
        enable_high_dpi()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("F1M24_OVERLAY_HUD")
        self.root.configure(bg=BG)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        if self.alpha < 0.99:
            self.root.attributes("-alpha", self.alpha)

        try:
            dpi = self.root.winfo_fpixels("1i")
            self.scale = max(1.0, min(1.75, dpi / 96.0))
        except Exception:
            self.scale = 1.0

        self.exp_w = int(450 * min(self.scale, 1.30))
        self.exp_h = int(735 * min(self.scale, 1.25))
        self.col_w = int(198 * min(self.scale, 1.30))
        self.col_h = int(36 * min(self.scale, 1.25))

        self._setup_ttk_styles()
        self._lbl_cache.clear()
        self._combo_cache.clear()
        self._build_ui()

        # Pack correct view first, then dock to game window top-right, then reveal cleanly (zero flash!)
        self._apply_collapsed_state(update_pos=False)
        self._dock_window(force=True)
        self.root.deiconify()
        self.root.update()

        wid = self.root.winfo_id()
        parent = user32.GetParent(wid)
        self.hwnd = int(parent if parent else wid)
        self._apply_win32_overlay_style()

        self.root.bind("<<TrainerQueueWake>>", lambda _e: self._drain_queues())

        # Start global hotkeys (zero-polling blocking GetMessageW)
        self.hk_thread.start()

        # Gentle low-frequency timers (zero DWM/CPU thrashing!)
        self.root.after(400, self._tick_queues)
        self.root.after(300, self._trigger_live_poll)
        self.root.after(3000, self._tick_topmost_and_dock)

        try:
            self.root.mainloop()
        finally:
            self.hk_thread.stop()

    def _apply_win32_overlay_style(self) -> None:
        if not self.hwnd:
            return
        try:
            ex = _get_wlong(self.hwnd, GWL_EXSTYLE)
            ex = (ex | WS_EX_TOOLWINDOW | WS_EX_TOPMOST) & (~WS_EX_APPWINDOW)
            # Strip WS_EX_LAYERED when opaque (>=99%) so DX12 MPO / Flip & G-Sync run at full native FPS!
            if self.alpha >= 0.99:
                ex = ex & (~WS_EX_LAYERED)
            _set_wlong(self.hwnd, GWL_EXSTYLE, ex)
            user32.SetWindowPos(
                self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
        except Exception:
            pass

    def _setup_ttk_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TCombobox", fieldbackground=BG_INPUT, background=BG_CARD, foreground=TEXT, bordercolor=BORDER, arrowcolor=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", BG_INPUT)], selectbackground=[("readonly", BLUE)], selectforeground=[("readonly", "#fff")])
        style.configure("Dark.Vertical.TScrollbar", background=BG_CARD, troughcolor=BG_INPUT, bordercolor=BG_INPUT, arrowcolor=MUTED)

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _btn(self, parent, text: str, cmd, bg: str = BG_CARD, fg: str = TEXT, font_size: int = 9, bold: bool = True, pady: int = 5, padx: int = 7) -> tk.Button:
        w = tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=BG_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Microsoft YaHei UI", font_size, "bold" if bold else "normal"),
            padx=padx,
            pady=pady,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        return w

    def _bind_drag(self, widget: tk.Widget) -> None:
        widget.bind("<ButtonPress-1>", self._on_drag_start)
        widget.bind("<B1-Motion>", self._on_drag_move)

    def _on_drag_start(self, event) -> None:
        if not self.root:
            return
        self._drag_offset = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _on_drag_move(self, event) -> None:
        if not self.root:
            return
        nx = event.x_root - self._drag_offset[0]
        ny = event.y_root - self._drag_offset[1]
        self.user_dragged = True
        self.root.geometry(f"+{nx}+{ny}")

    def _build_ui(self) -> None:
        assert self.root is not None
        # Outer 1px glowing border frame
        self.outer = tk.Frame(self.root, bg=BORDER, padx=1, pady=1)
        self.outer.pack(fill="both", expand=True)

        # ---- COLLAPSED FLOATING PILL ----
        self.pill_frame = tk.Frame(self.outer, bg=BG_PANEL)
        pill_stripe = tk.Frame(self.pill_frame, bg=F1_RED, width=4)
        pill_stripe.pack(side="left", fill="y")

        self.pill_dot = tk.Label(self.pill_frame, text="●", bg=BG_PANEL, fg=MUTED, font=("Segoe UI", 10, "bold"), padx=4)
        self.pill_dot.pack(side="left")
        self.pill_lbl = tk.Label(
            self.pill_frame,
            text=self._t("pill_title"),
            bg=BG_PANEL,
            fg=TEXT,
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
        )
        self.pill_lbl.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.pill_lbl.bind("<Double-Button-1>", lambda _e: self.toggle_collapse())
        self._bind_drag(self.pill_frame)
        self._bind_drag(self.pill_dot)
        self._bind_drag(self.pill_lbl)

        btn_exp = tk.Button(
            self.pill_frame, text=self._t("pill_expand"), command=self.toggle_collapse,
            bg=F1_RED, fg="#fff", relief="flat", bd=0, cursor="hand2",
            font=("Microsoft YaHei UI", 8, "bold"), padx=8, pady=2
        )
        btn_exp.pack(side="right", padx=4, pady=4)

        # ---- EXPANDED HUD CONTAINER ----
        self.main_frame = tk.Frame(self.outer, bg=BG)

        # Top F1 Red Accent Line
        tk.Frame(self.main_frame, bg=F1_RED, height=3).pack(fill="x")

        # Draggable Title Header
        hdr = tk.Frame(self.main_frame, bg=BG_PANEL, padx=8, pady=6)
        hdr.pack(fill="x")
        self._bind_drag(hdr)

        badge = tk.Label(hdr, text="F1M24", bg=F1_RED, fg="#fff", font=("Segoe UI", 8, "bold"), padx=5, pady=1)
        badge.pack(side="left")
        self._bind_drag(badge)

        self.hdr_status = tk.Label(
            hdr, text=self._t("hdr_wait_exe"), bg=BG_PANEL, fg=TEXT,
            font=("Microsoft YaHei UI", 9, "bold"), padx=6, anchor="w"
        )
        self.hdr_status.pack(side="left", fill="x", expand=True)
        self._bind_drag(self.hdr_status)

        self._btn(hdr, "EN" if self.lang == "zh" else "中", lambda: self._set_language("en" if self.lang == "zh" else "zh"), bg=BG_CARD, fg="#fde047", font_size=8, pady=2, padx=5).pack(side="left", padx=2)
        self._btn(hdr, "🌐", self._open_web, bg=BG_CARD, fg="#93c5fd", font_size=9, pady=2, padx=6).pack(side="left", padx=2)
        self._btn(hdr, "—", self.toggle_collapse, bg=BG_CARD, fg=TEXT, font_size=9, pady=2, padx=6).pack(side="left", padx=2)
        self._btn(hdr, "✕", self._quit_all, bg="#3a171c", fg="#fca5a5", font_size=9, pady=2, padx=6).pack(side="left", padx=(2, 0))

        # Display mode tip banner (only visible if FullscreenMode == 0)
        self.fs_banner = tk.Frame(self.main_frame, bg="#2c2208", padx=8, pady=5)
        tk.Label(
            self.fs_banner,
            text=self._t("fs_banner"),
            bg="#2c2208", fg="#fde047", font=("Microsoft YaHei UI", 8), anchor="w", wraplength=300, justify="left"
        ).pack(side="left", fill="x", expand=True)
        self._btn(self.fs_banner, self._t("fs_switch"), self._do_borderless, bg=AMBER, fg="#0b0e14", font_size=8, pady=2, padx=6).pack(side="right", padx=(4, 0))
        if read_fullscreen_mode() == 0:
            self.fs_banner.pack(fill="x")

        # Mini Live Info Strip
        strip = tk.Frame(self.main_frame, bg="#101520", padx=8, pady=4)
        strip.pack(fill="x")
        self.lbl_meta = tk.Label(strip, text=self._t("meta_default"), bg="#101520", fg=MUTED, font=("Microsoft YaHei UI", 8), anchor="w")
        self.lbl_meta.pack(side="left", fill="x", expand=True)
        self._btn(strip, self._t("btn_rescan"), self._do_attach_async, bg=BG_CARD, fg="#93c5fd", font_size=8, pady=1, padx=6).pack(side="right")

        # Sub-tab Bar
        tab_bar = tk.Frame(self.main_frame, bg=BG_PANEL, padx=6, pady=4)
        tab_bar.pack(fill="x")
        self.tab_buttons: Dict[str, tk.Button] = {}
        self.tab_frames: Dict[str, tk.Frame] = {}
        cur_tab = getattr(self, "active_tab", "race")

        tabs_def = [
            ("race", self._t("tab_race")),
            ("strategy", self._t("tab_strategy")),
            ("cars", self._t("tab_cars")),
            ("weather", self._t("tab_weather")),
            ("ai", self._t("tab_ai")),
            ("settings", self._t("tab_settings")),
        ]
        for key, label in tabs_def:
            b = tk.Button(
                tab_bar, text=label, command=lambda k=key: self._switch_tab(k),
                bg=BG_CARD, fg=MUTED, relief="flat", bd=0, cursor="hand2",
                font=("Microsoft YaHei UI", 8, "bold"), padx=3, pady=4
            )
            b.pack(side="left", fill="x", expand=True, padx=1)
            self.tab_buttons[key] = b

        # Tab Body Container
        self.body = tk.Frame(self.main_frame, bg=BG, padx=8, pady=6)
        self.body.pack(fill="both", expand=True)

        self._build_tab_race()
        self._build_tab_strategy()
        self._build_tab_cars()
        self._build_tab_weather()
        self._build_tab_ai()
        self._build_tab_settings()
        self._switch_tab(cur_tab)

        # Bottom Toast / Status Footer
        self.toast_bar = tk.Label(
            self.main_frame,
            text=self._t("toast_default"),
            bg="#121826", fg="#93c5fd", font=("Microsoft YaHei UI", 8),
            anchor="w", padx=8, pady=5
        )
        self.toast_bar.pack(fill="x", side="bottom")

    # ---- TAB 1: RACE CONTROL, CRASH & PRESETS ----
    def _build_tab_race(self) -> None:
        f = tk.Frame(self.body, bg=BG)
        self.tab_frames["race"] = f

        # Card 1: Race Control
        c1 = tk.Frame(f, bg=BG_CARD, padx=8, pady=7, highlightthickness=1, highlightbackground=BORDER)
        c1.pack(fill="x", pady=(0, 7))
        tk.Label(c1, text=self._t("rc_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 5))

        g1 = tk.Frame(c1, bg=BG_CARD)
        g1.pack(fill="x")
        g1.columnconfigure(0, weight=1)
        g1.columnconfigure(1, weight=1)
        self._btn(g1, self._t("btn_red_flag"), lambda: self._act_rc("red_flag"), bg=RED, fg="#fff").grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g1, self._t("btn_sc"), lambda: self._act_rc("safety_car"), bg=AMBER, fg="#0b0e14").grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        self._btn(g1, self._t("btn_vsc"), lambda: self._act_rc("vsc"), bg=ORANGE, fg="#fff").grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g1, self._t("btn_dyellow"), lambda: self._act_rc("double_yellow"), bg="#eab308", fg="#0b0e14").grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        self._btn(g1, self._t("btn_end_sc"), lambda: self._act_rc("end_safety_car"), bg=BG_HOVER, fg=TEXT).grid(row=2, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g1, self._t("btn_end_vsc"), lambda: self._act_rc("end_vsc"), bg=BG_HOVER, fg=TEXT).grid(row=2, column=1, sticky="ew", padx=2, pady=2)
        self._btn(g1, self._t("btn_green"), lambda: self._act_rc("green_flag"), bg=GREEN, fg="#06120d").grid(row=3, column=0, columnspan=2, sticky="ew", padx=2, pady=(3, 0))

        # Card 2: Targeted Crash / Spin / Lockup
        c2 = tk.Frame(f, bg=BG_CARD, padx=8, pady=7, highlightthickness=1, highlightbackground=BORDER)
        c2.pack(fill="x", pady=(0, 7))
        tk.Label(c2, text=self._t("inc_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))

        self.var_crash_car = tk.StringVar(value=self._t("wait_enter_race"))
        self.cb_crash_car = ttk.Combobox(c2, textvariable=self.var_crash_car, state="readonly", font=("Microsoft YaHei UI", 9))
        self.cb_crash_car.pack(fill="x", pady=(0, 5))

        opt_row = tk.Frame(c2, bg=BG_CARD)
        opt_row.pack(fill="x", pady=(0, 5))
        tk.Label(opt_row, text=self._t("lbl_cascade"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).pack(side="left")
        self._casc_labels = [self._t("casc_none"), self._t("casc_sc"), self._t("casc_rf"), self._t("casc_vsc")]
        self._casc_values = {
            self._casc_labels[0]: "none",
            self._casc_labels[1]: "safety_car",
            self._casc_labels[2]: "red_flag",
            self._casc_labels[3]: "vsc",
        }
        self.var_cascade = tk.StringVar(value=self._casc_labels[0])
        self.cb_cascade = ttk.Combobox(
            opt_row, textvariable=self.var_cascade, state="readonly", width=13,
            values=self._casc_labels,
            font=("Microsoft YaHei UI", 8)
        )
        self.cb_cascade.pack(side="left", padx=4)
        self.var_add_dmg = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opt_row, text=self._t("chk_dmg"), variable=self.var_add_dmg,
            bg=BG_CARD, fg=TEXT, selectcolor=BG_INPUT, activebackground=BG_CARD, activeforeground=TEXT,
            font=("Microsoft YaHei UI", 8)
        ).pack(side="right")

        g2 = tk.Frame(c2, bg=BG_CARD)
        g2.pack(fill="x")
        g2.columnconfigure(0, weight=1)
        g2.columnconfigure(1, weight=1)
        self._btn(g2, self._t("btn_crash_dnf"), lambda: self._act_incident("crash_dnf"), bg=RED, fg="#fff").grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g2, self._t("btn_spin"), lambda: self._act_incident("spin"), bg=ORANGE, fg="#fff").grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        self._btn(g2, self._t("btn_lockup"), lambda: self._act_incident("lockup"), bg=AMBER, fg="#0b0e14").grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g2, self._t("btn_run_wide"), lambda: self._act_incident("run_wide"), bg="#eab308", fg="#0b0e14").grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        self._btn(g2, self._t("btn_clear_inc"), lambda: self._act_incident("clear"), bg=GREEN, fg="#06120d").grid(row=2, column=0, columnspan=2, sticky="ew", padx=2, pady=(3, 0))

        # Card 3: One-Click Presets & Background Freeze
        c3 = tk.Frame(f, bg=BG_CARD, padx=8, pady=7, highlightthickness=1, highlightbackground=BORDER)
        c3.pack(fill="x")
        tk.Label(c3, text=self._t("preset_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 5))

        g3 = tk.Frame(c3, bg=BG_CARD)
        g3.pack(fill="x")
        g3.columnconfigure(0, weight=1)
        g3.columnconfigure(1, weight=1)
        self._btn(g3, self._t("btn_freeze_all"), lambda: self._act_batch("player_freeze_all"), bg=AMBER, fg="#0b0e14").grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g3, self._t("btn_clear_freeze"), lambda: self._act_batch("clear_all_freezes"), bg=GREEN, fg="#06120d").grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        self._btn(g3, self._t("btn_god_mode"), lambda: self._act_batch("player_god_mode"), bg=BLUE, fg="#fff").grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g3, self._t("btn_chaos"), lambda: self._act_batch("chaos_crash_sc"), bg=RED, fg="#fff").grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        self._btn(g3, self._t("btn_ai_fuel"), lambda: self._act_batch("ai_empty_fuel"), bg=BG_HOVER, fg="#fde047").grid(row=2, column=0, sticky="ew", padx=2, pady=2)
        self._btn(g3, self._t("btn_ai_tyres"), lambda: self._act_batch("ai_worn_tyres"), bg=BG_HOVER, fg="#fca5a5").grid(row=2, column=1, sticky="ew", padx=2, pady=2)

    # ---- TAB 2: ALL-TEAMS PIT STOP & STRATEGY COMMANDS ----
    def _build_tab_strategy(self) -> None:
        f = tk.Frame(self.body, bg=BG)
        self.tab_frames["strategy"] = f

        # Card 1: Target Car Selector + Reset Auto
        c0 = tk.Frame(f, bg=BG_CARD, padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER)
        c0.pack(fill="x", pady=(0, 6))
        hdr0 = tk.Frame(c0, bg=BG_CARD)
        hdr0.pack(fill="x", pady=(0, 4))
        tk.Label(hdr0, text=self._t("st_sel_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 8, "bold")).pack(side="left")
        self.lbl_ov_badge = tk.Label(hdr0, text=self._t("st_all_auto"), bg="#11241c", fg="#34d399", font=("Microsoft YaHei UI", 7, "bold"), padx=5, pady=1)
        self.lbl_ov_badge.pack(side="right")

        self.var_strat_car = tk.StringVar(value=self._t("wait_enter_race"))
        self.cb_strat_car = ttk.Combobox(c0, textvariable=self.var_strat_car, state="readonly", font=("Microsoft YaHei UI", 9))
        self.cb_strat_car.pack(fill="x", pady=(0, 4))
        self.cb_strat_car.bind("<<ComboboxSelected>>", self._on_strat_car_changed)

        self.lbl_strat_car_info = tk.Label(
            c0, text=self._t("st_default_info"),
            bg=BG_CARD, fg="#93c5fd", font=("Microsoft YaHei UI", 8), anchor="w"
        )
        self.lbl_strat_car_info.pack(fill="x", pady=(0, 4))

        rst_row = tk.Frame(c0, bg=BG_CARD)
        rst_row.pack(fill="x")
        self._btn(rst_row, self._t("btn_car_auto"), lambda: self._act_strat_reset(False), bg=BG_HOVER, fg="#34d399", font_size=8, pady=3).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._btn(rst_row, self._t("btn_all_auto"), lambda: self._act_strat_reset(True), bg="#14332a", fg="#6ee7b7", font_size=8, pady=3).pack(side="left", fill="x", expand=True, padx=(2, 0))

        # Card 2: Pit Stop + Tyre Compound Command
        c1 = tk.Frame(f, bg=BG_CARD, padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER)
        c1.pack(fill="x", pady=(0, 6))
        hdr1 = tk.Frame(c1, bg=BG_CARD)
        hdr1.pack(fill="x", pady=(0, 4))
        tk.Label(hdr1, text=self._t("st_pit_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 8, "bold")).pack(side="left")
        self.var_pit_fw = tk.BooleanVar(value=False)
        tk.Checkbutton(
            hdr1, text=self._t("chk_pit_fw"), variable=self.var_pit_fw,
            bg=BG_CARD, fg=TEXT, selectcolor=BG_INPUT, activebackground=BG_CARD, activeforeground=TEXT,
            font=("Microsoft YaHei UI", 8)
        ).pack(side="right")

        tyre_row = tk.Frame(c1, bg=BG_CARD)
        tyre_row.pack(fill="x", pady=(0, 5))
        self._pit_tyre_btns: Dict[int, tk.Button] = {}
        self._pit_tyre_meta = [
            (0, self._t("tyre_h"), "#e2e8f0", "#0b0e14"),
            (1, self._t("tyre_m"), "#f5c518", "#0b0e14"),
            (2, self._t("tyre_s"), "#e10600", "#ffffff"),
            (3, self._t("tyre_i"), "#16a34a", "#ffffff"),
            (4, self._t("tyre_w"), "#0284c7", "#ffffff"),
        ]
        for cid, txt, col, fg in self._pit_tyre_meta:
            b = tk.Button(
                tyre_row, text=txt, command=lambda c=cid: self._select_pit_compound(c),
                bg=BG_INPUT, fg=MUTED, relief="flat", bd=0, cursor="hand2",
                font=("Microsoft YaHei UI", 8, "bold"), padx=4, pady=4,
                highlightthickness=1, highlightbackground=BORDER
            )
            b.pack(side="left", fill="x", expand=True, padx=1)
            self._pit_tyre_btns[cid] = b
        self._select_pit_compound(self._pit_compound)

        p_row1 = tk.Frame(c1, bg=BG_CARD)
        p_row1.pack(fill="x", pady=(0, 3))
        self._btn(p_row1, self._t("btn_box_now"), lambda: self._act_pit(False, None), bg=F1_RED, fg="#fff", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._btn(p_row1, self._t("btn_cancel_pit"), lambda: self._act_pit(True, None), bg=BG_HOVER, fg=TEXT, font_size=8, pady=4).pack(side="left", padx=(2, 0))

        p_row2 = tk.Frame(c1, bg=BG_CARD)
        p_row2.pack(fill="x")
        self._btn(p_row2, self._t("btn_ai_box"), lambda: self._act_pit(False, "all_ai"), bg=ORANGE, fg="#fff", font_size=8, pady=3).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._btn(p_row2, self._t("btn_ai_cancel_pit"), lambda: self._act_pit(True, "all_ai"), bg=BG_HOVER, fg=MUTED, font_size=8, pady=3).pack(side="left", padx=(2, 0))

        # Card 3: Tyre / Fuel / ERS / DRS & Tactics Override
        c2 = tk.Frame(f, bg=BG_CARD, padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER)
        c2.pack(fill="both", expand=True)
        tk.Label(c2, text=self._t("st_strat_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 8, "bold"), anchor="w").pack(fill="x", pady=(0, 4))

        self._strat_choices = HUD_STRAT_CHOICES.get(self.lang, HUD_STRAT_CHOICES["zh"])
        self._strat_vars: Dict[str, tk.StringVar] = {}
        self._strat_label_to_val: Dict[str, Dict[str, str]] = {}
        self._strat_val_to_label: Dict[str, Dict[str, str]] = {}

        grid = tk.Frame(c2, bg=BG_CARD)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        fields_layout = [
            ("tyre_strategy", self._t("lbl_st_tyre")),
            ("fuel_strategy", self._t("lbl_st_fuel")),
            ("ers_strategy", self._t("lbl_st_ers")),
            ("drs_mode", self._t("lbl_st_drs")),
            ("ers_assist", self._t("lbl_st_assist")),
            ("overtake_strategy", self._t("lbl_st_ot")),
            ("defence_strategy", self._t("lbl_st_def")),
            ("avoid_dirty_air", self._t("lbl_st_air")),
            ("avoid_kerbs", self._t("lbl_st_kerbs")),
            ("allow_teammate_past", self._t("lbl_st_tm")),
        ]
        for idx, (fkey, flabel) in enumerate(fields_layout):
            r = idx // 2
            col = idx % 2
            cell = tk.Frame(grid, bg=BG_CARD)
            cell.grid(row=r, column=col, sticky="ew", padx=2, pady=2)
            tk.Label(cell, text=flabel, bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 7), anchor="w").pack(fill="x")
            opts = self._strat_choices[fkey]
            self._strat_label_to_val[fkey] = {lbl: val for val, lbl in opts}
            self._strat_val_to_label[fkey] = {val: lbl for val, lbl in opts}
            var = tk.StringVar(value=opts[0][1])
            self._strat_vars[fkey] = var
            cb = ttk.Combobox(cell, textvariable=var, state="readonly", values=[lbl for _v, lbl in opts], font=("Microsoft YaHei UI", 8))
            cb.pack(fill="x")

        act_row = tk.Frame(c2, bg=BG_CARD)
        act_row.pack(fill="x", pady=(6, 0))
        self._btn(act_row, self._t("btn_apply_car"), lambda: self._act_apply_strategy(None), bg=BLUE, fg="#fff", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._btn(act_row, self._t("btn_apply_ai"), lambda: self._act_apply_strategy("all_ai"), bg=AMBER, fg="#0b0e14", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=(2, 0))

    # ---- TAB 3: LIVE 20/22 CARS LIST + INLINE EDITOR ----
    def _build_tab_cars(self) -> None:
        f = tk.Frame(self.body, bg=BG)
        self.tab_frames["cars"] = f

        # Top quick filter bar
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x", pady=(0, 5))
        self.var_only_player = tk.BooleanVar(value=False)
        tk.Checkbutton(
            top, text=self._t("chk_only_player"), variable=self.var_only_player, command=self._render_cars_list,
            bg=BG, fg="#fde047", selectcolor=BG_INPUT, activebackground=BG, activeforeground="#fde047",
            font=("Microsoft YaHei UI", 8, "bold")
        ).pack(side="left")
        self._btn(top, self._t("btn_all_fresh"), lambda: self._act_batch("all_fresh_tyres"), bg=BG_CARD, fg=TEXT, font_size=8, pady=2, padx=6).pack(side="right")

        # Scrollable Cars List
        list_wrap = tk.Frame(f, bg=BG_CARD, highlightthickness=1, highlightbackground=BORDER)
        list_wrap.pack(fill="both", expand=True, pady=(0, 6))

        hdr = tk.Frame(list_wrap, bg="#111622", padx=6, pady=3)
        hdr.pack(fill="x")
        tk.Label(hdr, text=self._t("cars_hdr"), bg="#111622", fg=MUTED, font=("Consolas", 8, "bold"), anchor="w").pack(fill="x")

        self.cars_lb = tk.Listbox(
            list_wrap,
            bg=BG_INPUT,
            fg=TEXT,
            selectbackground=BLUE,
            selectforeground="#ffffff",
            font=("Consolas", 9),
            bd=0,
            highlightthickness=0,
            activestyle="none",
        )
        sb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.cars_lb.yview, style="Dark.Vertical.TScrollbar")
        self.cars_lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cars_lb.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        self.cars_lb.bind("<<ListboxSelect>>", self._on_car_selected)

        # Selected Car Fine Editor Card
        ed = tk.Frame(f, bg=BG_CARD, padx=8, pady=7, highlightthickness=1, highlightbackground=BORDER)
        ed.pack(fill="x")
        self.lbl_sel_car = tk.Label(ed, text=self._t("lbl_sel_car_hint"), bg=BG_CARD, fg="#93c5fd", font=("Microsoft YaHei UI", 8, "bold"), anchor="w")
        self.lbl_sel_car.pack(fill="x", pady=(0, 5))

        grid = tk.Frame(ed, bg=BG_CARD)
        grid.pack(fill="x")
        for col in range(4):
            grid.columnconfigure(col, weight=1)

        tk.Label(grid, text=self._t("lbl_fuel"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=0)
        tk.Label(grid, text=self._t("lbl_tyre_pct"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=1)
        tk.Label(grid, text=self._t("lbl_tyre_temp"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=2)
        tk.Label(grid, text=self._t("lbl_ers_pct"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=3)

        self.ent_fuel = tk.Entry(grid, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_tyre = tk.Entry(grid, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_temp = tk.Entry(grid, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_ers = tk.Entry(grid, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_fuel.grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        self.ent_tyre.grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        self.ent_temp.grid(row=1, column=2, sticky="ew", padx=2, pady=2)
        self.ent_ers.grid(row=1, column=3, sticky="ew", padx=2, pady=2)

        # Quick action buttons for selected car
        r1 = tk.Frame(ed, bg=BG_CARD)
        r1.pack(fill="x", pady=(4, 2))
        self._btn(r1, self._t("btn_apply_vals"), self._save_selected_car, bg=BLUE, fg="#fff", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=2)
        self._btn(r1, self._t("btn_freeze_car"), self._freeze_selected_car, bg=AMBER, fg="#0b0e14", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=2)
        self._btn(r1, self._t("btn_quick_crash"), lambda: self._quick_sel_inc("crash_dnf"), bg=RED, fg="#fff", font_size=8, pady=4).pack(side="left", padx=2)
        self._btn(r1, self._t("btn_quick_repair"), self._repair_selected_car, bg=GREEN, fg="#06120d", font_size=8, pady=4).pack(side="left", padx=2)

        # Live Qualifying Lap Editor row
        r2 = tk.Frame(ed, bg=BG_CARD)
        r2.pack(fill="x", pady=(4, 0))
        tk.Label(r2, text=self._t("lbl_quali_lap"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).pack(side="left")
        self.ent_lap = tk.Entry(r2, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, width=12, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_lap.pack(side="left", padx=4)
        self._btn(r2, self._t("btn_set_lap"), self._save_selected_lap, bg=CYAN, fg="#fff", font_size=8, pady=3).pack(side="left", fill="x", expand=True, padx=2)

    # ---- TAB 4: LIVE WEATHER ----
    def _build_tab_weather(self) -> None:
        f = tk.Frame(self.body, bg=BG)
        self.tab_frames["weather"] = f

        c = tk.Frame(f, bg=BG_CARD, padx=10, pady=10, highlightthickness=1, highlightbackground=BORDER)
        c.pack(fill="x")
        tk.Label(c, text=self._t("w_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.lbl_weather_now = tk.Label(c, text=self._t("w_now_default"), bg=BG_CARD, fg="#93c5fd", font=("Microsoft YaHei UI", 8), anchor="w")
        self.lbl_weather_now.pack(fill="x", pady=(0, 8))

        g = tk.Frame(c, bg=BG_CARD)
        g.pack(fill="x", pady=(0, 8))
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        self._btn(g, self._t("btn_w_sun"), lambda: self._act_weather_preset(1, 0.0, 0.0, 36.0, 25.0), bg="#ca8a04", fg="#0b0e14", pady=8).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        self._btn(g, self._t("btn_w_light"), lambda: self._act_weather_preset(8, 0.35, 1.8, 22.0, 18.0), bg=CYAN, fg="#fff", pady=8).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        self._btn(g, self._t("btn_w_mod"), lambda: self._act_weather_preset(16, 0.70, 3.8, 20.0, 16.0), bg=BLUE, fg="#fff", pady=8).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
        self._btn(g, self._t("btn_w_heavy"), lambda: self._act_weather_preset(32, 1.0, 6.0, 17.0, 14.0), bg="#4338ca", fg="#fff", pady=8).grid(row=1, column=1, sticky="ew", padx=3, pady=3)

        # Custom Weather Sliders / Inputs
        tk.Label(c, text=self._t("w_custom_lbl"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8, "bold"), anchor="w").pack(fill="x", pady=(4, 4))
        wg = tk.Frame(c, bg=BG_CARD)
        wg.pack(fill="x")
        for col in range(4):
            wg.columnconfigure(col, weight=1)
        tk.Label(wg, text=self._t("lbl_w_rain"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=0)
        tk.Label(wg, text=self._t("lbl_w_water"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=1)
        tk.Label(wg, text=self._t("lbl_w_trk"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=2)
        tk.Label(wg, text=self._t("lbl_w_air"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).grid(row=0, column=3)

        self.ent_w_rain = tk.Entry(wg, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_w_water = tk.Entry(wg, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_w_trk = tk.Entry(wg, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_w_air = tk.Entry(wg, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, bd=0, justify="center", font=("Consolas", 9), highlightthickness=1, highlightbackground=BORDER)
        self.ent_w_rain.insert(0, "0.0")
        self.ent_w_water.insert(0, "0.0")
        self.ent_w_trk.insert(0, "34")
        self.ent_w_air.insert(0, "24")
        self.ent_w_rain.grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        self.ent_w_water.grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        self.ent_w_trk.grid(row=1, column=2, sticky="ew", padx=2, pady=2)
        self.ent_w_air.grid(row=1, column=3, sticky="ew", padx=2, pady=2)

        self._btn(c, self._t("btn_w_apply"), self._act_weather_custom, bg=GREEN, fg="#06120d", pady=6).pack(fill="x", pady=(8, 0))

    # ---- TAB 5: AUTONOMOUS AI RACE DIRECTOR ----
    def _build_tab_ai(self) -> None:
        f = tk.Frame(self.body, bg=BG)
        self.tab_frames["ai"] = f

        c0 = tk.Frame(f, bg=BG_CARD, padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER)
        c0.pack(fill="x", pady=(0, 6))
        hdr = tk.Frame(c0, bg=BG_CARD)
        hdr.pack(fill="x")
        tk.Label(hdr, text=self._t("ai_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold")).pack(side="left")
        self.lbl_ai_state = tk.Label(hdr, text=self._t("ai_idle"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8, "bold"))
        self.lbl_ai_state.pack(side="right")

        tk.Label(c0, text=self._t("ai_guard_note"), bg=BG_CARD, fg="#fde047", font=("Microsoft YaHei UI", 7), anchor="w").pack(fill="x", pady=(3, 1))
        self.lbl_ai_budget = tk.Label(c0, text="", bg=BG_CARD, fg="#93c5fd", font=("Consolas", 8), anchor="w")
        self.lbl_ai_budget.pack(fill="x")

        c1 = tk.Frame(f, bg=BG_CARD, padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER)
        c1.pack(fill="x", pady=(0, 6))
        tk.Label(c1, text=self._t("ai_dir_lbl"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8), anchor="w").pack(fill="x", pady=(0, 3))
        self.txt_ai_dir = tk.Text(
            c1, height=4, bg=BG_INPUT, fg=TEXT, insertbackground=TEXT, wrap="word",
            bd=0, font=("Microsoft YaHei UI", 8), highlightthickness=1, highlightbackground=BORDER
        )
        self.txt_ai_dir.pack(fill="x", pady=(0, 4))
        if self.ai_director and getattr(self.ai_director, "directive", ""):
            self.txt_ai_dir.insert("1.0", self.ai_director.directive)

        ex_row = tk.Frame(c1, bg=BG_CARD)
        ex_row.pack(fill="x", pady=(0, 5))
        self._btn(ex_row, self._t("ai_ex1_btn"), lambda: self._fill_ai_directive(self._t("ai_ex1_txt")), bg=BG_HOVER, fg="#93c5fd", font_size=7, pady=2).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._btn(ex_row, self._t("ai_ex2_btn"), lambda: self._fill_ai_directive(self._t("ai_ex2_txt")), bg=BG_HOVER, fg="#fde047", font_size=7, pady=2).pack(side="left", fill="x", expand=True, padx=(2, 0))

        b_row1 = tk.Frame(c1, bg=BG_CARD)
        b_row1.pack(fill="x", pady=(0, 3))
        self._btn(b_row1, self._t("ai_btn_start"), self._act_ai_start, bg=GREEN, fg="#06120d", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._btn(b_row1, self._t("ai_btn_stop"), self._act_ai_stop, bg=RED, fg="#fff", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=2)
        self._btn(b_row1, self._t("ai_btn_step"), self._act_ai_step, bg=BLUE, fg="#fff", font_size=8, pady=4).pack(side="left", fill="x", expand=True, padx=(2, 0))

        b_row2 = tk.Frame(c1, bg=BG_CARD)
        b_row2.pack(fill="x")
        self._btn(b_row2, self._t("ai_btn_upd"), self._act_ai_update_dir, bg=AMBER, fg="#0b0e14", font_size=8, pady=3).pack(side="left", fill="x", expand=True, padx=(0, 2))
        self._btn(b_row2, self._t("ai_btn_rel"), self._act_ai_release, bg=BG_HOVER, fg=TEXT, font_size=8, pady=3).pack(side="left", fill="x", expand=True, padx=(2, 0))

        c2 = tk.Frame(f, bg=BG_CARD, padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER)
        c2.pack(fill="both", expand=True)
        tk.Label(c2, text=self._t("ai_log_hdr"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 8, "bold"), anchor="w").pack(fill="x", pady=(0, 3))
        self.lbl_ai_thought = tk.Label(
            c2, text=self._t("ai_no_thought"), bg=BG_INPUT, fg="#cbd5e1",
            font=("Microsoft YaHei UI", 8), anchor="nw", justify="left", wraplength=395, padx=6, pady=6
        )
        self.lbl_ai_thought.pack(fill="both", expand=True, pady=(0, 5))
        self._btn(c2, self._t("ai_btn_cfg"), self._open_web, bg=BG_HOVER, fg="#93c5fd", font_size=8, pady=4).pack(fill="x")

    def _fill_ai_directive(self, txt: str) -> None:
        self.txt_ai_dir.delete("1.0", "end")
        self.txt_ai_dir.insert("1.0", txt)

    def _act_ai_start(self) -> None:
        if not self.ai_director:
            return
        d = self.txt_ai_dir.get("1.0", "end").strip()
        self._run_action(lambda: self.ai_director.start(d))

    def _act_ai_stop(self) -> None:
        if not self.ai_director:
            return
        self._run_action(lambda: self.ai_director.stop())

    def _act_ai_step(self) -> None:
        if not self.ai_director:
            return
        d = self.txt_ai_dir.get("1.0", "end").strip()
        if d:
            self.ai_director.directive = d
        self._toast(self._t("ai_busy"), "#93c5fd")
        self._run_action(lambda: self.ai_director.step_once())

    def _act_ai_update_dir(self) -> None:
        if not self.ai_director:
            return
        d = self.txt_ai_dir.get("1.0", "end").strip()
        self._run_action(lambda: self.ai_director.update_directive(d))

    def _act_ai_release(self) -> None:
        if not self.ai_director:
            return
        self._run_action(lambda: self.ai_director.release_ai_controls(all_controls=False))

    def _refresh_ai_panel(self) -> None:
        if not self.ai_director or not hasattr(self, "lbl_ai_state"):
            return
        try:
            st = self.ai_director.get_status()
            if st.get("busy"):
                self._set_lbl(self.lbl_ai_state, text=self._t("ai_busy"), fg="#fde047")
            elif st.get("running"):
                self._set_lbl(self.lbl_ai_state, text=self._t("ai_running", n=st.get("step_count", 0)), fg="#34d399")
            else:
                self._set_lbl(self.lbl_ai_state, text=self._t("ai_idle"), fg=MUTED)
            b = st.get("budget") or {}
            self._set_lbl(
                self.lbl_ai_budget,
                text=self._t(
                    "ai_budget_fmt",
                    mj=b.get("major_used", 0), mj_max=b.get("major_max", 3), mj_cd=int(b.get("major_cooldown_rem", 0)),
                    mn=b.get("minor_used", 0), mn_max=b.get("minor_max", 6), mn_cd=int(b.get("minor_cooldown_rem", 0)),
                ),
            )
            lines = []
            if st.get("phase"):
                lines.append(f"[{st['phase']}]")
            if st.get("last_thought"):
                lines.append(st["last_thought"])
            logs = st.get("logs") or []
            if logs and logs[0].get("executed"):
                lines.append("→ " + " | ".join(logs[0]["executed"][:4]))
            if st.get("last_error"):
                lines.append(f"⚠️ {st['last_error']}")
            self._set_lbl(self.lbl_ai_thought, text="\n".join(lines) if lines else self._t("ai_no_thought"))
        except Exception:
            pass

    # ---- TAB 6: OVERLAY SETTINGS & HOTKEYS ----
    def _build_tab_settings(self) -> None:
        f = tk.Frame(self.body, bg=BG)
        self.tab_frames["settings"] = f

        c = tk.Frame(f, bg=BG_CARD, padx=10, pady=9, highlightthickness=1, highlightbackground=BORDER)
        c.pack(fill="x", pady=(0, 7))
        tk.Label(c, text=self._t("set_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 5))

        # Language switcher row
        lang_row = tk.Frame(c, bg=BG_CARD)
        lang_row.pack(fill="x", pady=(0, 5))
        tk.Label(lang_row, text=self._t("lbl_lang"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).pack(side="left")
        self._btn(lang_row, "简体中文", lambda: self._set_language("zh"), bg=F1_RED if self.lang == "zh" else BG_HOVER, fg="#fff", font_size=8, pady=2, padx=8).pack(side="right", padx=(3, 0))
        self._btn(lang_row, "English", lambda: self._set_language("en"), bg=F1_RED if self.lang == "en" else BG_HOVER, fg="#fff", font_size=8, pady=2, padx=8).pack(side="right")

        # Opacity slider
        op_row = tk.Frame(c, bg=BG_CARD)
        op_row.pack(fill="x", pady=(0, 5))
        tk.Label(op_row, text=self._t("lbl_alpha"), bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8)).pack(side="left")
        self.scale_alpha = tk.Scale(
            op_row, from_=55, to=100, orient="horizontal", command=self._on_alpha_change,
            bg=BG_CARD, fg=TEXT, troughcolor=BG_INPUT, highlightthickness=0, bd=0, length=200
        )
        self.scale_alpha.set(int(self.alpha * 100))
        self.scale_alpha.pack(side="right", fill="x", expand=True, padx=(8, 0))

        self.var_only_game = tk.BooleanVar(value=self.only_in_game)
        tk.Checkbutton(
            c, text=self._t("chk_only_game"),
            variable=self.var_only_game, command=self._on_only_game_toggle,
            bg=BG_CARD, fg=TEXT, selectcolor=BG_INPUT, activebackground=BG_CARD, activeforeground=TEXT,
            font=("Microsoft YaHei UI", 8), anchor="w"
        ).pack(fill="x", pady=(0, 3))

        self.var_autostart = tk.BooleanVar(value=is_autostart_enabled())
        tk.Checkbutton(
            c, text=self._t("chk_autostart"),
            variable=self.var_autostart, command=self._on_autostart_toggle,
            bg=BG_CARD, fg="#34d399", selectcolor=BG_INPUT, activebackground=BG_CARD, activeforeground="#34d399",
            font=("Microsoft YaHei UI", 8, "bold"), anchor="w"
        ).pack(fill="x", pady=(0, 5))

        b_row = tk.Frame(c, bg=BG_CARD)
        b_row.pack(fill="x", pady=(2, 4))
        self._btn(b_row, self._t("btn_redock"), self._redock_to_game, bg=BG_HOVER, fg=TEXT, font_size=8).pack(side="left", fill="x", expand=True, padx=2)
        self._btn(b_row, self._t("btn_borderless"), self._do_borderless, bg=AMBER, fg="#0b0e14", font_size=8).pack(side="left", fill="x", expand=True, padx=2)

        self._btn(c, self._t("btn_open_web"), self._open_web, bg=BLUE, fg="#fff", font_size=8, pady=5).pack(fill="x", pady=(3, 4))
        self._btn(c, self._t("btn_quit"), self._quit_all, bg="#5c1a22", fg="#fecaca", font_size=8, pady=4).pack(fill="x")

        # Hotkeys Cheat-Sheet Card
        hk = tk.Frame(f, bg=BG_CARD, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        hk.pack(fill="x")
        tk.Label(hk, text=self._t("hk_title"), bg=BG_CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        lines = [
            ("F9 / Insert", self._t("hk_toggle")),
            ("Ctrl + Shift + F1", self._t("hk_rf")),
            ("Ctrl + Shift + F2", self._t("hk_sc")),
            ("Ctrl + Shift + F3", self._t("hk_freeze")),
        ]
        for k, desc in lines:
            row = tk.Frame(hk, bg=BG_CARD)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=k, bg=BG_INPUT, fg="#fde047", font=("Consolas", 8, "bold"), padx=6, pady=2).pack(side="left")
            tk.Label(row, text=desc, bg=BG_CARD, fg=MUTED, font=("Microsoft YaHei UI", 8), padx=8).pack(side="left")
        tk.Label(hk, text=self._t("lbl_gpl"), bg=BG_CARD, fg="#64748b", font=("Consolas", 7), anchor="w").pack(fill="x", pady=(4, 0))

    # ------------------------------------------------------------------
    # State Transitions, Docking & Polling
    # ------------------------------------------------------------------
    def _set_lbl(self, widget: tk.Widget, text: Optional[str] = None, fg: Optional[str] = None, bg: Optional[str] = None) -> None:
        """Diff-checked label configure: avoids Tcl/Tk GDI repaint when nothing changed!"""
        wid = id(widget)
        sig = (text, fg, bg)
        if self._lbl_cache.get(wid) == sig:
            return
        self._lbl_cache[wid] = sig
        kw: Dict[str, Any] = {}
        if text is not None:
            kw["text"] = text
        if fg is not None:
            kw["fg"] = fg
        if bg is not None:
            kw["bg"] = bg
        if kw:
            widget.configure(**kw)

    def _set_combo_values(self, cb: ttk.Combobox, values: List[str]) -> None:
        wid = id(cb)
        tup = tuple(values)
        if self._combo_cache.get(wid) == tup:
            return
        self._combo_cache[wid] = tup
        cb["values"] = values

    def _switch_tab(self, key: str) -> None:
        self.active_tab = key
        for k, frame in self.tab_frames.items():
            if k == key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        for k, btn in self.tab_buttons.items():
            if k == key:
                btn.configure(bg=F1_RED, fg="#ffffff")
            else:
                btn.configure(bg=BG_CARD, fg=MUTED)
        if self.last_live_data and not self.collapsed:
            self._on_live_data(self.last_live_data)

    def _toast(self, msg: str, color: str = "#34d399") -> None:
        if self.root and not self._closing:
            self.toast_bar.configure(text=msg, fg=color)

    def toggle_collapse(self) -> None:
        self.collapsed = not self.collapsed
        if self.hidden_by_focus and self.root:
            self.hidden_by_focus = False
            self.root.deiconify()
        self._apply_collapsed_state()
        if not self.user_dragged:
            self._dock_window(force=True)
        if not self.collapsed and self.last_live_data:
            self._on_live_data(self.last_live_data)

    def _apply_collapsed_state(self, update_pos: bool = True) -> None:
        if not self.root:
            return
        if self.collapsed:
            self.main_frame.pack_forget()
            self.pill_frame.pack(fill="both", expand=True)
            w, h = self.col_w, self.col_h
        else:
            self.pill_frame.pack_forget()
            self.main_frame.pack(fill="both", expand=True)
            w, h = self.exp_w, self.exp_h
        if update_pos:
            x = self.root.winfo_x()
            y = self.root.winfo_y()
            self.root.geometry(f"{w}x{h}+{x}+{y}")
            self._apply_win32_overlay_style()

    def _dock_window(self, force: bool = False) -> None:
        if not self.root or (self.user_dragged and not force):
            return
        w = self.col_w if self.collapsed else self.exp_w
        h = self.col_h if self.collapsed else self.exp_h

        gw = find_game_window(self.live.pid)
        if gw:
            _ghwnd, (gl, gt, gr, gb) = gw
            self.last_game_rect = (gl, gt, gr, gb)
            x = max(gl + 8, gr - w - 16)
            y = max(gt + 8, gt + 16)
        else:
            sw = self.root.winfo_screenwidth()
            x = max(8, sw - w - 18)
            y = 18
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _set_language(self, new_lang: str, notify_cb: bool = True) -> None:
        norm = normalize_lang(new_lang)
        if norm == self.lang:
            return
        self.lang = norm
        if notify_cb and self.on_lang_change:
            try:
                self.on_lang_change(norm)
            except Exception:
                pass
        if not self.root or self._closing:
            return
        prev_tab = self.active_tab
        try:
            self.outer.destroy()
        except Exception:
            pass
        self._lbl_cache.clear()
        self._combo_cache.clear()
        self._build_ui()
        self._switch_tab(prev_tab)
        self._apply_collapsed_state(update_pos=False)
        if self.last_live_data:
            self._on_live_data(self.last_live_data)
        self._toast(self._t("toast_lang_switched"), "#34d399")

    def _redock_to_game(self) -> None:
        self.user_dragged = False
        self._dock_window(force=True)
        self._toast(self._t("toast_redock"))

    def _on_alpha_change(self, val: str) -> None:
        try:
            self.alpha = max(0.55, min(1.0, float(val) / 100.0))
            if self.root:
                if self.alpha >= 0.99:
                    self.root.attributes("-alpha", 1.0)
                    self._apply_win32_overlay_style()
                else:
                    self.root.attributes("-alpha", self.alpha)
        except Exception:
            pass

    def _on_only_game_toggle(self) -> None:
        self.only_in_game = bool(self.var_only_game.get())
        if not self.only_in_game and self.hidden_by_focus and self.root:
            self.hidden_by_focus = False
            self.root.deiconify()

    def _on_autostart_toggle(self) -> None:
        want = bool(self.var_autostart.get())
        if want:
            ok, msg = enable_autostart()
        else:
            ok, msg = disable_autostart()
        if not ok:
            self.var_autostart.set(is_autostart_enabled())
        self._toast(msg, "#34d399" if ok else "#fca5a5")

    def _tick_topmost_and_dock(self) -> None:
        """Lightweight O(1) focus monitor (NO EnumWindows desktop scan, NO redundant SetWindowPos!)."""
        if self._closing or not self.root:
            return
        try:
            gpid = self.live.pid
            fg_hwnd = int(user32.GetForegroundWindow() or 0)
            fg_pid = wt.DWORD(0)
            if fg_hwnd:
                user32.GetWindowThreadProcessId(fg_hwnd, ctypes.byref(fg_pid))
            fg_is_game = bool(gpid and fg_pid.value == gpid)
            fg_is_self = bool(self.hwnd and fg_hwnd == self.hwnd)

            # Dock once when game PID first attaches
            if gpid and self._docked_to_pid != gpid and not self.user_dragged:
                self._docked_to_pid = gpid
                self._dock_window(force=False)

            if self.only_in_game and gpid:
                should_show = fg_is_game or fg_is_self
                if should_show and self.hidden_by_focus:
                    self.hidden_by_focus = False
                    self.root.deiconify()
                elif not should_show and not self.hidden_by_focus:
                    self.hidden_by_focus = True
                    self.root.withdraw()
            elif self.hidden_by_focus:
                self.hidden_by_focus = False
                self.root.deiconify()

            # Re-assert HWND_TOPMOST ONLY on the edge when game transitions into foreground!
            if fg_is_game and not self._prev_fg_was_game and not self.hidden_by_focus and self.hwnd:
                user32.SetWindowPos(
                    self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
                )
            self._prev_fg_was_game = fg_is_game
        except Exception:
            pass
        self.root.after(3000, self._tick_topmost_and_dock)

    def _drain_queues(self) -> None:
        if self._closing or not self.root:
            return
        while True:
            try:
                cmd, _arg = self.cmd_queue.get_nowait()
            except queue.Empty:
                break
            if cmd == "show_expand":
                self.collapsed = False
                self.hidden_by_focus = False
                self.root.deiconify()
                self._apply_collapsed_state()
                self._dock_window(force=not self.user_dragged)
                if self.last_live_data:
                    self._on_live_data(self.last_live_data)
            elif cmd == "toggle":
                self.toggle_collapse()
            elif cmd == "set_lang":
                self._set_language(str(_arg), notify_cb=False)
            elif cmd == "close":
                self._quit_all()
                return

        while True:
            try:
                hk = self.hk_queue.get_nowait()
            except queue.Empty:
                break
            if hk in (HOTKEY_TOGGLE_F9, HOTKEY_TOGGLE_INS):
                self.toggle_collapse()
            elif hk == HOTKEY_RED_FLAG:
                self._act_rc("red_flag")
            elif hk == HOTKEY_SAFETY_CAR:
                self._act_rc("safety_car")
            elif hk == HOTKEY_FREEZE_TOGGLE:
                if len(self.live.freezes) > 0:
                    self._act_batch("clear_all_freezes")
                else:
                    self._act_batch("player_freeze_all")

    def _tick_queues(self) -> None:
        if self._closing or not self.root:
            return
        self._drain_queues()
        self.root.after(400, self._tick_queues)

    def _trigger_live_poll(self) -> None:
        if self._closing or not self.root:
            return
        if not self._poll_busy and not self.hidden_by_focus:
            self._poll_busy = True

            def _worker():
                try:
                    data = self.live.get_live_state(auto_attach=True)
                except Exception:
                    data = None
                if self.root and not self._closing:
                    self.root.after(0, lambda d=data: self._on_live_data(d))

            threading.Thread(target=_worker, daemon=True).start()
        in_sess = bool(self.last_live_data and (self.last_live_data.get("status") or {}).get("in_session"))
        next_ms = 2500 if (self.collapsed or not in_sess) else 1500
        self.root.after(next_ms, self._trigger_live_poll)

    def _on_live_data(self, data: Optional[Dict[str, Any]]) -> None:
        self._poll_busy = False
        if not data or self._closing:
            return
        self.last_live_data = data
        st = data.get("status") or {}
        sess = data.get("session")

        # Auto-exit cleanly when launched alongside the game (--auto-exit) and game closes
        if self.auto_exit:
            if st.get("attached"):
                self._seen_game_running = True
                self._game_gone_since = None
            elif self._seen_game_running:
                if self._game_gone_since is None:
                    self._game_gone_since = time.time()
                elif time.time() - self._game_gone_since >= 4.0:
                    self._quit_all()
                    return

        if st.get("attached") and st.get("in_session") and sess:
            is_en = (self.lang == "en")
            lap_txt = f" L{sess['current_lap']}/{sess['total_laps']}" if sess["total_laps"] > 0 else ""
            raw_trk = (sess.get("track_name_en") if is_en else sess.get("track_name")) or ""
            trk_short = raw_trk.split("·")[-1].strip()
            trk_prefix = f"{trk_short}·" if trk_short else ""
            stage_lbl = sess["stage_en"] if is_en else sess["stage_zh"]

            # Update tiny collapsed pill first (diff-checked -> zero repaint if unchanged!)
            self._set_lbl(self.pill_dot, fg="#10b981")
            self._set_lbl(self.pill_lbl, text=f"F1M24 {trk_prefix}{sess['stage_en']}{lap_txt} [F9]")

            # When collapsed into corner pill, skip 100% of hidden widget updates!
            if self.collapsed:
                return

            self._set_lbl(self.hdr_status, text=f"🟢 {trk_prefix}{stage_lbl}{lap_txt} · PID {st['pid']}", fg="#34d399")
            if is_en:
                flags_str = ", ".join(f.get("label_en", f["label"]) for f in sess["active_flags"][:2]) or self._t("green_flag_short")
                sc_str = sess.get("safety_car_state_en", "None")
            else:
                flags_str = ", ".join(f["label"].split(" ")[0] for f in sess["active_flags"][:2]) or self._t("green_flag_short")
                sc_str = sess["safety_car_state_zh"]
            ov_cnt = st.get("override_count", 0)
            pit_cnt = st.get("pit_order_count", 0)
            ov_txt = f" | 🎛️{ov_cnt}" if ov_cnt else ""
            pit_txt = f" | 🏁{pit_cnt}" if pit_cnt else ""
            self._set_lbl(
                self.lbl_meta,
                text=self._t("meta_line", t=sess["sim_time"], sc=sc_str, flags=flags_str, frz=st.get("freeze_count", 0), ov=ov_txt, pit=pit_txt),
            )

            cars = sess.get("cars") or []
            self._car_rows_cache = cars
            comp_letters = {0: "H", 1: "M", 2: "S", 3: "I", 4: "W"}

            # Only refresh widgets belonging to the CURRENTLY VISIBLE tab!
            if self.active_tab == "race":
                labels = []
                new_map: Dict[str, int] = {}
                for c in cars:
                    star = "★" if c["is_player"] else ""
                    dnf = " [DNF]" if c["race_complete_state"] == 3 else ""
                    lbl = f"P{c['race_position']:02d} {c['driver_name']} ({c['driver_code']}){star}{dnf}"
                    labels.append(lbl)
                    new_map[lbl] = c["car_index"]
                self._car_map_by_label = new_map
                self._set_combo_values(self.cb_crash_car, labels)
                if self.var_crash_car.get() not in new_map and labels:
                    self.var_crash_car.set(labels[0])

            elif self.active_tab == "strategy":
                strat_labels = []
                strat_map: Dict[str, int] = {}
                for c in cars:
                    star = "★" if c["is_player"] else ""
                    dnf = " [DNF]" if c["race_complete_state"] == 3 else ""
                    cl = comp_letters.get(c.get("tyre_compound", 2), "S")
                    marks = []
                    if c.get("pit_order") or c.get("pit_state", 0) == 1:
                        marks.append(self._t("tag_pit"))
                    if c.get("strategy_overrides"):
                        marks.append(f"{self._t('tag_ov')}{len(c['strategy_overrides'])}")
                    m_txt = f" [{','.join(marks)}]" if marks else ""
                    slbl = f"P{c['race_position']:02d} [{cl}] {c['driver_name']} ({c['team_short']}){star}{dnf}{m_txt}"
                    strat_labels.append(slbl)
                    strat_map[slbl] = c["car_index"]

                self._strat_car_map = strat_map
                self._set_combo_values(self.cb_strat_car, strat_labels)
                matched_slbl = None
                if self._strat_selected_ci is not None:
                    for sl, ci in strat_map.items():
                        if ci == self._strat_selected_ci:
                            matched_slbl = sl
                            break
                if matched_slbl:
                    if self.var_strat_car.get() != matched_slbl:
                        self.var_strat_car.set(matched_slbl)
                elif strat_labels:
                    self.var_strat_car.set(strat_labels[0])
                    self._strat_selected_ci = strat_map[strat_labels[0]]
                    self._sync_strat_controls_for_car(self._strat_selected_ci)

                if ov_cnt or pit_cnt:
                    self._set_lbl(self.lbl_ov_badge, text=self._t("st_ov_badge", ov=ov_cnt, pit=pit_cnt), bg="#3a2808", fg="#fde047")
                else:
                    self._set_lbl(self.lbl_ov_badge, text=self._t("st_all_auto"), bg="#11241c", fg="#34d399")
                self._refresh_strat_car_info()

            elif self.active_tab == "cars":
                self._render_cars_list()

            elif self.active_tab == "weather":
                w = sess.get("weather")
                if w:
                    w_lbl = w.get("weather_en", w["weather_zh"]) if is_en else w["weather_zh"]
                    self._set_lbl(
                        self.lbl_weather_now,
                        text=self._t("w_now", w=w_lbl, rain=w["rain"], water=w["water_on_track"], trk=w["track_temp"]),
                    )

            elif self.active_tab == "ai":
                self._refresh_ai_panel()

        elif st.get("attached"):
            self._set_lbl(self.pill_dot, fg="#f5b400")
            self._set_lbl(self.pill_lbl, text=self._t("pill_wait_race"))
            if not self.collapsed:
                self._set_lbl(self.hdr_status, text=self._t("hdr_attached_wait", pid=st["pid"]), fg="#fde047")
                self._set_lbl(self.lbl_meta, text=self._t("meta_menu"))
                if self.active_tab == "ai":
                    self._refresh_ai_panel()
        else:
            self._set_lbl(self.pill_dot, fg="#64748b")
            self._set_lbl(self.pill_lbl, text=self._t("pill_wait_game"))
            if not self.collapsed:
                self._set_lbl(self.hdr_status, text=self._t("hdr_no_exe"), fg=MUTED)
                err = st.get("last_error") or self._t("meta_wait_hint")
                self._set_lbl(self.lbl_meta, text=err[:56])
                if self.active_tab == "ai":
                    self._refresh_ai_panel()

    def _render_cars_list(self) -> None:
        only_p = bool(self.var_only_player.get())
        rows = [c for c in self._car_rows_cache if (not only_p or c["is_player"])]
        top_frac = self.cars_lb.yview()[0]
        self.cars_lb.delete(0, "end")
        sel_idx = None
        comp_letters = {0: "H", 1: "M", 2: "S", 3: "I", 4: "W"}
        for idx, c in enumerate(rows):
            star = "★" if c["is_player"] else " "
            cl = comp_letters.get(c.get("tyre_compound", 2), "S")
            lock_mark = "🔒" if c.get("freezes") else ("🎛" if c.get("has_override") else "")
            dnf = "DNF" if c["race_complete_state"] == 3 else f"{c['fuel']:4.1f}"
            lap_s = c["best_lap_str"] if c["best_lap_ms"] > 0 else "--:--"
            line = f"P{c['race_position']:02d}{star}{c['driver_code']:3s} {c['driver_name'][:8]:8s} {dnf:>4s} {cl}{c['tyre_pct']:3.0f}% {c['ers_pct']:3.0f}% {lap_s}{lock_mark}"
            self.cars_lb.insert("end", line)
            if c["is_player"]:
                self.cars_lb.itemconfig(idx, fg="#fde047")
            elif c["race_complete_state"] == 3:
                self.cars_lb.itemconfig(idx, fg="#f87171")
            if self.selected_car_index == c["car_index"]:
                sel_idx = idx
        self._visible_car_rows = rows
        if sel_idx is not None:
            self.cars_lb.selection_set(sel_idx)
        self.cars_lb.yview_moveto(top_frac)

    def _on_car_selected(self, _event=None) -> None:
        sel = self.cars_lb.curselection()
        if not sel:
            return
        idx = sel[0]
        rows = getattr(self, "_visible_car_rows", [])
        if idx >= len(rows):
            return
        c = rows[idx]
        self.selected_car_index = c["car_index"]
        self.lbl_sel_car.configure(text=self._t("lbl_sel_car", pos=c["race_position"], name=c["driver_name"], team=c["team_short"]))
        for ent, val in (
            (self.ent_fuel, f"{c['fuel']:.1f}"),
            (self.ent_tyre, f"{c['tyre_pct']:.0f}"),
            (self.ent_temp, f"{c['tyre_temp']:.0f}"),
            (self.ent_ers, f"{c['ers_pct']:.0f}"),
            (self.ent_lap, c["best_lap_str"] if c["best_lap_ms"] > 0 else ""),
        ):
            ent.delete(0, "end")
            ent.insert(0, val)

    # ------------------------------------------------------------------
    # Direct Real-Time Actions (In-Process — Zero HTTP Latency!)
    # ------------------------------------------------------------------
    def _run_action(self, fn: Callable[[], Dict[str, Any]]) -> None:
        def _w():
            try:
                res = fn()
                msg = res.get("message", "操作成功！")
                ok = True
            except Exception as exc:
                msg = f"❌ {exc}"
                ok = False
            if self.root and not self._closing:
                self.root.after(0, lambda: self._toast(msg, "#34d399" if ok else "#fca5a5"))
                self.root.after(120, self._trigger_live_poll)

        threading.Thread(target=_w, daemon=True).start()

    def _do_attach_async(self) -> None:
        self._toast(self._t("toast_scanning"), "#fde047")

        def _w():
            st = self.live.attach(scan_now=True)
            if st["in_session"]:
                msg = self._t("toast_locked", addr=st["manager_addr"], ms=st["last_scan_ms"])
                col = "#34d399"
            elif st["attached"]:
                msg = self._t("toast_wait_track", pid=st["pid"])
                col = "#fde047"
            else:
                msg = f"⚠️ {st['last_error'] or self._t('hdr_no_exe')}"
                col = "#fca5a5"
            if self.root and not self._closing:
                self.root.after(0, lambda: self._toast(msg, col))
                self.root.after(50, self._trigger_live_poll)

        threading.Thread(target=_w, daemon=True).start()

    def _act_rc(self, action: str) -> None:
        self._run_action(lambda: self.live.trigger_race_control(action))

    def _act_incident(self, mode: str) -> None:
        lbl = self.var_crash_car.get()
        if lbl not in self._car_map_by_label:
            self._toast(self._t("toast_pick_car"), "#fca5a5")
            return
        ci = self._car_map_by_label[lbl]
        casc = "none" if mode == "clear" else self._casc_values.get(self.var_cascade.get(), "none")
        dmg = bool(self.var_add_dmg.get())
        self._run_action(lambda: self.live.trigger_car_incident(ci, mode=mode, add_damage=dmg, cascade=casc))

    def _act_batch(self, preset: str) -> None:
        self._run_action(lambda: self.live.apply_live_batch(preset))

    # ---- Strategy & Pit Tab Actions ----
    def _select_pit_compound(self, comp_id: int) -> None:
        self._pit_compound = int(comp_id)
        for cid, txt, col, fg in self._pit_tyre_meta:
            btn = self._pit_tyre_btns[cid]
            if cid == self._pit_compound:
                btn.configure(bg=col, fg=fg, highlightbackground="#ffffff")
            else:
                btn.configure(bg=BG_INPUT, fg=MUTED, highlightbackground=BORDER)

    def _on_strat_car_changed(self, _event=None) -> None:
        lbl = self.var_strat_car.get()
        if lbl not in self._strat_car_map:
            return
        ci = self._strat_car_map[lbl]
        self._strat_selected_ci = ci
        self._sync_strat_controls_for_car(ci)
        self._refresh_strat_car_info()

    def _sync_strat_controls_for_car(self, car_index: int) -> None:
        car = next((c for c in self._car_rows_cache if c["car_index"] == car_index), None)
        ov = (car.get("strategy_overrides") or {}) if car else {}
        for fkey, var in self._strat_vars.items():
            val_map = self._strat_val_to_label[fkey]
            if fkey in ov:
                v_str = str(ov[fkey])
                var.set(val_map.get(v_str, val_map["auto"]))
            else:
                var.set(val_map["auto"])

    def _refresh_strat_car_info(self) -> None:
        if self._strat_selected_ci is None:
            return
        car = next((c for c in self._car_rows_cache if c["car_index"] == self._strat_selected_ci), None)
        if not car:
            return
        is_en = (self.lang == "en")
        s = car.get("strategy") or {}
        ov = car.get("strategy_overrides") or {}
        av = car.get("tyre_avail") or {}
        base_names = {
            0: self._t("tyre_h"),
            1: self._t("tyre_m"),
            2: self._t("tyre_s"),
            3: self._t("tyre_i"),
            4: self._t("tyre_w"),
        }
        for cid, btn in self._pit_tyre_btns.items():
            n = av.get(str(cid))
            btn.configure(text=f"{base_names[cid]}({n})" if n is not None else base_names[cid])
        ov_str = self._t("st_ov_n", n=len(ov)) if ov else self._t("st_ai_auto")
        pit_str = car.get("pit_state_en", "Track") if is_en else car.get("pit_state_zh", "赛道行驶")
        if car.get("pit_order"):
            oc = car["pit_order"].get("tyre_compound_en" if is_en else "tyre_compound_zh", "")
            pit_str = self._t("st_box_to", comp=oc)
        if is_en:
            self.lbl_strat_car_info.configure(
                text=f"{car.get('tyre_compound_en', 'Soft')} {car.get('tyre_pct', 0):.0f}% | {pit_str} | T:{s.get('tyre_en','-')} F:{s.get('fuel_en','-')} ERS:{s.get('ers_en','-')} DRS:{car.get('drs_state_en','-')} | {ov_str}"
            )
        else:
            self.lbl_strat_car_info.configure(
                text=f"{car.get('tyre_compound_zh', '软胎')} {car.get('tyre_pct', 0):.0f}% | {pit_str} | 胎:{s.get('tyre_zh','-')} 油:{s.get('fuel_zh','-')} ERS:{s.get('ers_zh','-')} DRS:{car.get('drs_state_zh','-')} | {ov_str}"
            )

    def _act_pit(self, cancel: bool, target: Optional[str]) -> None:
        if target is None:
            if self._strat_selected_ci is None:
                self._toast(self._t("toast_pick_car"), "#fca5a5")
                return
            ci = self._strat_selected_ci
            comp = self._pit_compound
            fw = bool(self.var_pit_fw.get())
            self._run_action(lambda: self.live.command_pit_stop(car_index=ci, tyre_compound=comp, replace_front_wing=fw, cancel=cancel))
        else:
            comp = self._pit_compound
            fw = bool(self.var_pit_fw.get())
            self._run_action(lambda: self.live.command_pit_stop(tyre_compound=comp, replace_front_wing=fw, cancel=cancel, target=target))

    def _act_apply_strategy(self, target: Optional[str]) -> None:
        if target is None and self._strat_selected_ci is None:
            self._toast(self._t("toast_pick_car"), "#fca5a5")
            return
        payload: Dict[str, Any] = {}
        for fkey, var in self._strat_vars.items():
            val = self._strat_label_to_val[fkey].get(var.get(), "auto")
            if target is not None and val == "auto":
                continue
            payload[fkey] = "auto" if val == "auto" else (val if fkey == "drs_mode" else int(val))
        if target is not None and not payload:
            self._toast(self._t("toast_pick_strat"), "#fde047")
            return
        ci = None if target is not None else self._strat_selected_ci
        self._run_action(lambda: self.live.set_car_strategy(car_index=ci, payload=payload, target=target))

    def _act_strat_reset(self, reset_all: bool) -> None:
        if reset_all:
            for fkey, var in self._strat_vars.items():
                var.set(self._strat_val_to_label[fkey]["auto"])
            self._run_action(lambda: self.live.set_car_strategy(target="all", reset_auto=True))
        else:
            if self._strat_selected_ci is None:
                self._toast(self._t("toast_pick_car"), "#fca5a5")
                return
            ci = self._strat_selected_ci
            for fkey, var in self._strat_vars.items():
                var.set(self._strat_val_to_label[fkey]["auto"])
            self._run_action(lambda: self.live.set_car_strategy(car_index=ci, reset_auto=True))

    def _require_sel_car(self) -> Optional[int]:
        if self.selected_car_index is None:
            self._toast(self._t("toast_pick_row"), "#fca5a5")
            return None
        return self.selected_car_index

    def _save_selected_car(self) -> None:
        ci = self._require_sel_car()
        if ci is None:
            return
        try:
            payload = {
                "fuel": float(self.ent_fuel.get()),
                "tyre_pct": float(self.ent_tyre.get()),
                "tyre_temp": float(self.ent_temp.get()),
                "ers_pct": float(self.ent_ers.get()),
            }
        except ValueError:
            self._toast(self._t("toast_bad_num"), "#fca5a5")
            return
        self._run_action(lambda: self.live.update_car_live(ci, payload))

    def _freeze_selected_car(self) -> None:
        ci = self._require_sel_car()
        if ci is None:
            return
        try:
            f = float(self.ent_fuel.get() or 100)
            t = float(self.ent_tyre.get() or 100)
            e = float(self.ent_ers.get() or 100)
        except ValueError:
            f, t, e = 100.0, 100.0, 100.0

        def _do():
            self.live.set_freeze(ci, "fuel", True, f)
            self.live.set_freeze(ci, "tyre_pct", True, t)
            self.live.set_freeze(ci, "tyre_temp", True, 95.0)
            self.live.set_freeze(ci, "ers_pct", True, e)
            self.live.set_freeze(ci, "no_damage", True, 1.0)
            return {"ok": True, "message": f"🔒 已开启 Car #{ci} 无限锁定 (油 {f}kg / 胎 {t}% / ERS {e}%)！"}

        self._run_action(_do)

    def _quick_sel_inc(self, mode: str) -> None:
        ci = self._require_sel_car()
        if ci is None:
            return
        self._run_action(lambda: self.live.trigger_car_incident(ci, mode=mode, add_damage=True))

    def _repair_selected_car(self) -> None:
        ci = self._require_sel_car()
        if ci is None:
            return

        def _do():
            self.live.trigger_car_incident(ci, mode="clear")
            return self.live.update_car_live(ci, {"fuel": 100.0, "tyre_pct": 100.0, "tyre_temp": 95.0, "ers_pct": 100.0})

        self._run_action(_do)

    def _save_selected_lap(self) -> None:
        ci = self._require_sel_car()
        if ci is None:
            return
        lap_txt = self.ent_lap.get().strip()
        self._run_action(lambda: self.live.update_live_qualifying_lap(ci, lap_txt))

    def _act_weather_preset(self, ws: int, rain: float, water: float, trk: float, air: float) -> None:
        for ent, val in ((self.ent_w_rain, f"{rain:.2f}"), (self.ent_w_water, f"{water:.1f}"), (self.ent_w_trk, f"{trk:.0f}"), (self.ent_w_air, f"{air:.0f}")):
            ent.delete(0, "end")
            ent.insert(0, val)
        self._run_action(lambda: self.live.update_live_weather(ws, rain, water, trk, air))

    def _act_weather_custom(self) -> None:
        try:
            rain = float(self.ent_w_rain.get())
            water = float(self.ent_w_water.get())
            trk = float(self.ent_w_trk.get())
            air = float(self.ent_w_air.get())
        except ValueError:
            self._toast("⚠️ 天气参数请输入有效数字！", "#fca5a5")
            return
        ws = 32 if rain >= 0.85 else (16 if rain >= 0.5 else (8 if rain > 0.05 else 1))
        self._run_action(lambda: self.live.update_live_weather(ws, rain, water, trk, air))

    def _do_borderless(self) -> None:
        ok, msg = set_borderless_fullscreen()
        self._toast(msg, "#34d399" if ok else "#fca5a5")
        if ok:
            self.fs_banner.pack_forget()

    def _open_web(self) -> None:
        if self.open_web_cb:
            self.open_web_cb()
            self._toast(self._t("toast_open_web"), "#93c5fd")

    def _quit_all(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.hk_thread.stop()
        if self.shutdown_cb:
            try:
                self.shutdown_cb()
            except Exception:
                pass
        if self.root:
            try:
                self.root.destroy()
            except Exception:
                pass
