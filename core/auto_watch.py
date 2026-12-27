"""Lightweight background game-watcher & Windows auto-start manager for F1 Manager 2024 Trainer.

100% Python stdlib (winreg + ctypes Win32 mutex/process check), zero external deps,
zero modification to any game or Steam files.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time
import urllib.request
import winreg
from pathlib import Path
from typing import Optional, Tuple

TRAINER_ROOT = Path(__file__).resolve().parent.parent
if str(TRAINER_ROOT) not in sys.path:
    sys.path.insert(0, str(TRAINER_ROOT))

from core.i18n import load_saved_lang
from core.live_memory import DEFAULT_TARGET_EXE, find_process_by_name, get_module_base

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_REG_NAME = "F1M24_TrainerAutoWatch"
MUTEX_NAME = "Local\\F1M24_OfflineTrainer_AutoWatch_v1"
STOP_EVENT_NAME = "Local\\F1M24_OfflineTrainer_AutoWatch_Stop_v1"

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = ctypes.c_void_p
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
kernel32.CreateEventW.restype = ctypes.c_void_p
kernel32.OpenEventW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
kernel32.OpenEventW.restype = ctypes.c_void_p
kernel32.SetEvent.argtypes = [ctypes.c_void_p]
kernel32.SetEvent.restype = wt.BOOL
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wt.DWORD]
kernel32.WaitForSingleObject.restype = wt.DWORD
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = wt.BOOL

ERROR_ALREADY_EXISTS = 183
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0


def _find_pythonw() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        return str(exe)
    cand = exe.with_name("pythonw.exe")
    if cand.is_file():
        return str(cand)
    return str(exe)


def is_autostart_enabled() -> bool:
    """Return True if the HKCU Run entry for F1M24_TrainerAutoWatch exists."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, RUN_REG_NAME)
            return bool(val)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def is_watcher_running() -> bool:
    """Return True if an auto_watch.py instance already holds the singleton mutex."""
    h = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not h:
        return False
    exists = (ctypes.get_last_error() == ERROR_ALREADY_EXISTS)
    kernel32.CloseHandle(h)
    return exists


def stop_running_watcher() -> bool:
    """Signal any running auto_watch.py daemon to exit gracefully."""
    ev = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, STOP_EVENT_NAME)
    if not ev:
        return False
    try:
        kernel32.SetEvent(ev)
        return True
    finally:
        kernel32.CloseHandle(ev)


def start_watcher_background(trainer_root: Path = TRAINER_ROOT) -> bool:
    """Launch auto_watch.py silently in background if not already running."""
    if is_watcher_running():
        return True
    pyw = _find_pythonw()
    script = trainer_root / "core" / "auto_watch.py"
    if not script.is_file():
        return False
    CREATE_NO_WINDOW = 0x08000000
    subprocess.Popen(
        [pyw, str(script)],
        cwd=str(trainer_root),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
    )
    return True


def enable_autostart(trainer_root: Path = TRAINER_ROOT, lang: str = "zh") -> Tuple[bool, str]:
    """Register HKCU Startup entry and immediately start the lightweight game watcher."""
    try:
        pyw = _find_pythonw()
        script = (trainer_root / "core" / "auto_watch.py").resolve()
        cmd = f'"{pyw}" "{script}"'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, RUN_REG_NAME, 0, winreg.REG_SZ, cmd)
        start_watcher_background(trainer_root)
        if lang == "en":
            return True, "Auto-Start With Game ENABLED! Overlay HUD will pop up automatically when F1 Manager 2024 launches."
        return True, "已开启【随游戏自动启动】！以后每次直接打开 F1 Manager 2024，右上角都会自动出现修改器浮窗，关游戏自动退出。"
    except Exception as exc:
        if lang == "en":
            return False, f"Failed to enable Auto-Start: {exc}"
        return False, f"开启随游戏自启失败：{exc}"


def disable_autostart(lang: str = "zh") -> Tuple[bool, str]:
    """Remove HKCU Startup entry and cleanly stop the background watcher."""
    try:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, RUN_REG_NAME)
        except FileNotFoundError:
            pass
        stop_running_watcher()
        if lang == "en":
            return True, "Auto-Start With Game DISABLED and background watcher stopped."
        return True, "已取消【随游戏自动启动】，并已停止后台监听进程。"
    except Exception as exc:
        if lang == "en":
            return False, f"Failed to disable Auto-Start: {exc}"
        return False, f"取消随游戏自启失败：{exc}"


def _is_trainer_running(port: int = 18024) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/live/status", timeout=0.6) as r:
            return r.status == 200
    except Exception:
        return False


def _is_real_game_running() -> Optional[int]:
    pid = find_process_by_name(DEFAULT_TARGET_EXE)
    if not pid:
        return None
    try:
        _base, mod_sz, _name = get_module_base(pid, DEFAULT_TARGET_EXE)
        # Ensure we wait for the real ~560 MB Win64 binary, not just the 364 KB launcher stub
        if mod_sz >= 0x1000000:
            return pid
    except PermissionError:
        # Process exists (probably elevated) -> still trigger trainer launch
        return pid
    except Exception:
        pass
    return None


def watch_loop(poll_sec: float = 2.5) -> None:
    """Singleton daemon loop: launches overlay HUD when F1Manager24.exe starts."""
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not mutex or ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        if mutex:
            kernel32.CloseHandle(mutex)
        return

    stop_ev = kernel32.CreateEventW(None, True, False, STOP_EVENT_NAME)
    pyw = _find_pythonw()
    trainer_script = TRAINER_ROOT / "f1m24_trainer.py"
    CREATE_NO_WINDOW = 0x08000000

    game_was_running = False
    try:
        while True:
            # Check stop event (wait poll_sec * 1000 ms)
            if stop_ev:
                res = kernel32.WaitForSingleObject(stop_ev, int(poll_sec * 1000))
                if res == WAIT_OBJECT_0:
                    break
            else:
                time.sleep(poll_sec)

            game_pid = _is_real_game_running()
            if game_pid and not game_was_running:
                game_was_running = True
                if not _is_trainer_running(18024):
                    try:
                        saved_lang = load_saved_lang(TRAINER_ROOT)
                        subprocess.Popen(
                            [pyw, str(trainer_script), "--auto-exit", "--collapsed", "--lang", saved_lang],
                            cwd=str(TRAINER_ROOT),
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=CREATE_NO_WINDOW,
                        )
                    except Exception:
                        pass
            elif not game_pid and game_was_running:
                game_was_running = False
    finally:
        if stop_ev:
            kernel32.CloseHandle(stop_ev)
        kernel32.CloseHandle(mutex)


def main() -> None:
    arg = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    if arg == "--enable":
        ok, msg = enable_autostart(TRAINER_ROOT)
        print(msg)
        sys.exit(0 if ok else 1)
    elif arg == "--disable":
        ok, msg = disable_autostart()
        print(msg)
        sys.exit(0 if ok else 1)
    elif arg == "--status":
        print(f"autostart_enabled={is_autostart_enabled()} watcher_running={is_watcher_running()}")
        sys.exit(0)
    else:
        watch_loop()


if __name__ == "__main__":
    main()
