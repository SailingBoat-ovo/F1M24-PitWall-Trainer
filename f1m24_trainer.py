"""F1 Manager 2024 Offline Trainer — Local HTTP API Server & Native App Launcher.

100% offline, zero external Python dependencies (uses Python stdlib only).
"""

from __future__ import annotations

import argparse
import atexit
import ctypes
import http.server
import json
import mimetypes
import os
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Dict, Optional

TRAINER_ROOT = Path(__file__).resolve().parent
WEB_DIR = TRAINER_ROOT / "web"

if str(TRAINER_ROOT) not in sys.path:
    sys.path.insert(0, str(TRAINER_ROOT))

from core.ai_director import AIDirectorEngine
from core.db_service import TrainerService
from core.i18n import LICENSE_NAME, REPO_URL, load_saved_lang, normalize_lang, save_lang
from core.live_memory import LiveMemoryTrainer
from core.save_io import (
    SaveDatabaseSession,
    atomic_write_bytes,
    create_backup,
    get_backup_dir,
    get_default_save_dir,
    list_backups,
    scan_save_files,
)


class AppState:
    def __init__(self, trainer_root: Path, lang: Optional[str] = None):
        self.trainer_root = trainer_root
        self.lang = normalize_lang(lang) if lang else load_saved_lang(trainer_root)
        self.lock = threading.RLock()
        self.session: Optional[SaveDatabaseSession] = None
        self.service: Optional[TrainerService] = None
        self.extra_paths: list[Path] = []
        self.cached_roster: Dict[int, Dict[str, Any]] = {}
        # LiveMemoryTrainer reads the REAL roster directly from game RAM (SessionSetupData),
        # completely independent of any .sav file (works in Moments / Race Replay / zero-save!).
        self.live = LiveMemoryTrainer(roster_provider=None)
        self.live.lang = self.lang
        self.ai = AIDirectorEngine(self.live, self.trainer_root, lang=self.lang)
        self.overlay: Any = None
        self.standalone_process: bool = False
        self.last_http_ts: float = time.time()

    def get_cached_roster(self) -> Dict[int, Dict[str, Any]]:
        return dict(self.cached_roster)

    def _refresh_cached_roster_unlocked(self) -> None:
        if self.service is None:
            return
        try:
            drivers = self.service.get_active_f1_drivers()
            self.cached_roster = {int(d["car_index"]): d for d in drivers}
        except Exception:
            pass

    def open_save(self, path: str | Path) -> Dict[str, Any]:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"存档文件不存在: {p}")
        with self.lock:
            if self.session is not None:
                self.session.close()
            self.session = SaveDatabaseSession(p, self.trainer_root)
            self.service = TrainerService(self.session)
            self._refresh_cached_roster_unlocked()
            if p.parent not in self.extra_paths:
                self.extra_paths.append(p.parent)
            return self.service.get_overview()

    def auto_open_latest(self) -> Optional[Dict[str, Any]]:
        saves = scan_save_files(self.extra_paths)
        if not saves:
            return None
        return self.open_save(saves[0]["path"])

    def require_service(self) -> TrainerService:
        if self.service is None or self.session is None:
            raise ValueError("尚未加载任何存档文件，请先选择并加载一个 .sav 存档。")
        return self.service

    def close(self) -> None:
        self.ai.close()
        self.live.close()
        with self.lock:
            if self.session is not None:
                self.session.close()
                self.session = None
                self.service = None


def make_handler(state: AppState, server_ref: Optional[list] = None):
    class TrainerRequestHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            # Suppress noisy per-request logs unless DEBUG env var is set
            if os.environ.get("F1M24_DEBUG"):
                super().log_message(fmt, *args)

        def _safe_write(self, data: bytes) -> None:
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
                pass

        def _send_json(self, data: Any, status: int = 200) -> None:
            try:
                text = json.dumps(data, ensure_ascii=False, allow_nan=False)
            except ValueError:
                text = json.dumps(data, ensure_ascii=False)
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self._safe_write(body)

        def _send_file(self, file_path: Path) -> None:
            if not file_path.is_file():
                self.send_error(404, "Not Found")
                return
            mime, _ = mimetypes.guess_type(str(file_path))
            if file_path.suffix == ".js":
                mime = "application/javascript; charset=utf-8"
            elif file_path.suffix == ".css":
                mime = "text/css; charset=utf-8"
            elif file_path.suffix == ".html":
                mime = "text/html; charset=utf-8"
            data = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self._safe_write(data)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            state.last_http_ts = time.time()
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            try:
                if path == "/" or path == "/index.html":
                    self._send_file(WEB_DIR / "index.html")
                    return
                if path.startswith("/static/"):
                    rel = path[len("/static/"):]
                    target = (WEB_DIR / rel).resolve()
                    if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
                        self.send_error(403, "Forbidden")
                        return
                    self._send_file(target)
                    return

                # Live Win32 memory endpoints (use state.live's own lock — never block save UI)
                if path == "/api/lang":
                    self._send_json({
                        "ok": True,
                        "lang": state.lang,
                        "repo_url": REPO_URL,
                        "license": LICENSE_NAME,
                    })
                    return
                if path == "/api/live/status":
                    self._send_json({"ok": True, "status": state.live.get_status()})
                    return
                if path == "/api/live/state":
                    auto_att = qs.get("auto", ["1"])[0] != "0"
                    self._send_json({"ok": True, "data": state.live.get_live_state(auto_attach=auto_att)})
                    return
                if path == "/api/ai/status":
                    self._send_json({"ok": True, "status": state.ai.get_status()})
                    return

                with state.lock:
                    if path == "/api/saves":
                        self._send_json({
                            "ok": True,
                            "default_dir": str(get_default_save_dir()),
                            "saves": scan_save_files(state.extra_paths),
                            "active_path": str(state.session.save_path) if state.session else None,
                        })
                    elif path == "/api/status":
                        if state.service is None:
                            self._send_json({"ok": True, "loaded": False, "overview": None})
                        else:
                            self._send_json({"ok": True, "loaded": True, "overview": state.service.get_overview()})
                    elif path == "/api/race":
                        svc = state.require_service()
                        self._send_json({"ok": True, "data": svc.get_race_state()})
                    elif path == "/api/qualifying/meta":
                        svc = state.require_service()
                        self._send_json({"ok": True, "data": svc.get_qualifying_meta()})
                    elif path == "/api/qualifying/results":
                        svc = state.require_service()
                        race_id = int(qs.get("race_id", ["0"])[0])
                        stage = int(qs.get("stage", ["3"])[0])
                        sprint = int(qs.get("sprint_shootout", ["0"])[0])
                        self._send_json({"ok": True, "data": svc.get_qualifying_results(race_id, stage, sprint)})
                    elif path == "/api/career":
                        svc = state.require_service()
                        self._send_json({"ok": True, "data": svc.get_career_data()})
                    elif path == "/api/backups":
                        self._send_json({
                            "ok": True,
                            "backup_dir": str(get_backup_dir(state.trainer_root)),
                            "backups": list_backups(state.trainer_root),
                        })
                    elif path == "/api/sql/tables":
                        svc = state.require_service()
                        self._send_json({"ok": True, "tables": svc.list_tables()})
                    else:
                        self._send_json({"ok": False, "error": f"Unknown endpoint: {path}"}, status=404)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=400)

        def do_POST(self) -> None:
            state.last_http_ts = time.time()
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            try:
                body = self._read_json_body()

                if path == "/api/lang":
                    new_lang = save_lang(state.trainer_root, body.get("lang", "zh"))
                    state.lang = new_lang
                    state.live.lang = new_lang
                    state.ai.lang = new_lang
                    if state.overlay is not None:
                        try:
                            state.overlay.request_lang(new_lang)
                        except Exception:
                            pass
                    self._send_json({"ok": True, "lang": new_lang})
                    return

                if path == "/api/shutdown":
                    msg = (
                        "Shutting down trainer backend safely..."
                        if state.lang == "en"
                        else "正在安全关闭修改器后台服务..."
                    )
                    self._send_json({"ok": True, "message": msg})
                    if state.overlay is not None:
                        try:
                            state.overlay.request_close()
                        except Exception:
                            pass
                    if server_ref and server_ref[0] is not None:
                        srv = server_ref[0]
                        threading.Thread(target=srv.shutdown, daemon=True).start()
                    if state.standalone_process:
                        # Hard exit failsafe so pythonw.exe NEVER lingers in background!
                        def _hard_exit():
                            time.sleep(0.8)
                            try:
                                state.close()
                            except Exception:
                                pass
                            os._exit(0)
                        threading.Thread(target=_hard_exit, daemon=True).start()
                    return

                if path == "/api/overlay/show":
                    if state.overlay is not None:
                        state.overlay.request_show()
                        msg = (
                            "🪟 In-Game Overlay HUD shown on top (Press F9 / Insert to toggle)!"
                            if state.lang == "en"
                            else "🪟 已弹出并置顶游戏内悬浮修改器 (按 F9 / Insert 可随时收起展开)！"
                        )
                        self._send_json({"ok": True, "message": msg})
                    else:
                        err = (
                            "Running in Web-Only mode. Launch via F1M24_Trainer.bat and choose Overlay HUD mode!"
                            if state.lang == "en"
                            else "当前为纯网页模式，请双击「F1M24_Trainer.bat」选择游戏内浮窗模式！"
                        )
                        self._send_json({"ok": False, "error": err}, status=400)
                    return

                if path == "/api/overlay/borderless":
                    from core.overlay_hud import set_borderless_fullscreen
                    ok, msg = set_borderless_fullscreen()
                    self._send_json({"ok": ok, "message": msg} if ok else {"ok": False, "error": msg}, status=200 if ok else 400)
                    return

                if path == "/api/autostart":
                    from core.auto_watch import disable_autostart, enable_autostart, is_autostart_enabled
                    enabled = bool(body.get("enabled", True))
                    ok, msg = enable_autostart(state.trainer_root) if enabled else disable_autostart()
                    self._send_json(
                        {"ok": ok, "enabled": is_autostart_enabled(), "message": msg}
                        if ok
                        else {"ok": False, "error": msg},
                        status=200 if ok else 400,
                    )
                    return

                # Live Win32 real-time memory endpoints
                if path == "/api/live/attach":
                    pid = body.get("pid")
                    st = state.live.attach(
                        pid=int(pid) if pid is not None else None,
                        scan_now=bool(body.get("scan", True)),
                    )
                    self._send_json({"ok": True, "status": st})
                    return
                if path == "/api/live/race_control":
                    res = state.live.trigger_race_control(
                        action=str(body["action"]),
                        red_flag_skip_sec=body.get("red_flag_skip_sec"),
                    )
                    self._send_json(res)
                    return
                if path == "/api/live/incident":
                    res = state.live.trigger_car_incident(
                        car_index=int(body["car_index"]),
                        mode=str(body.get("mode", "crash_dnf")),
                        add_damage=bool(body.get("add_damage", True)),
                        cascade=str(body.get("cascade", "none")),
                    )
                    self._send_json(res)
                    return
                if path == "/api/live/car":
                    res = state.live.update_car_live(int(body["car_index"]), body)
                    self._send_json(res)
                    return
                if path == "/api/live/freeze":
                    res = state.live.set_freeze(
                        car_index=int(body["car_index"]),
                        field=str(body["field"]),
                        enabled=bool(body.get("enabled", True)),
                        value=body.get("value"),
                    )
                    self._send_json(res)
                    return
                if path == "/api/live/batch":
                    res = state.live.apply_live_batch(str(body["preset"]))
                    self._send_json(res)
                    return
                if path == "/api/live/qualifying_lap":
                    res = state.live.update_live_qualifying_lap(
                        car_index=int(body["car_index"]),
                        lap_time_input=body["lap_time"],
                    )
                    self._send_json(res)
                    return
                if path == "/api/live/weather":
                    res = state.live.update_live_weather(
                        weather_state=int(body["weather_state"]),
                        rain=float(body.get("rain", 0.0)),
                        water_on_track=float(body.get("water_on_track", 0.0)),
                        track_temp=float(body.get("track_temp", 32.0)),
                        ambient_temp=float(body.get("ambient_temp", 24.0)),
                        duration_sec=int(body.get("duration_sec", 3600)),
                    )
                    self._send_json(res)
                    return
                if path == "/api/live/pit":
                    res = state.live.command_pit_stop(
                        car_index=int(body["car_index"]) if body.get("car_index") is not None else None,
                        tyre_compound=int(body.get("tyre_compound", 2)),
                        replace_front_wing=bool(body.get("replace_front_wing", False)),
                        cancel=bool(body.get("cancel", False)),
                        target=body.get("target"),
                    )
                    self._send_json(res)
                    return
                if path == "/api/live/strategy":
                    res = state.live.set_car_strategy(
                        car_index=int(body["car_index"]) if body.get("car_index") is not None else None,
                        payload=body,
                        target=body.get("target"),
                        reset_auto=bool(body.get("reset_auto", False)),
                    )
                    self._send_json(res)
                    return

                # Autonomous LLM AI Race Director endpoints
                if path == "/api/ai/config":
                    cfg = state.ai.save_config(body)
                    msg = (
                        "💾 AI Race Director configuration saved!"
                        if state.lang == "en"
                        else "💾 AI 操盘导演配置已保存至本地 config.json！"
                    )
                    self._send_json({"ok": True, "config": cfg, "message": msg})
                    return
                if path == "/api/ai/test":
                    res = state.ai.test_connection(body if body else None)
                    self._send_json(res)
                    return
                if path == "/api/ai/start":
                    res = state.ai.start(
                        directive=str(body.get("directive", "")),
                        cfg_patch=body.get("config"),
                    )
                    self._send_json(res)
                    return
                if path == "/api/ai/stop":
                    rel = body.get("release_overrides")
                    res = state.ai.stop(release_overrides=bool(rel) if rel is not None else None)
                    self._send_json(res)
                    return
                if path == "/api/ai/directive":
                    res = state.ai.update_directive(str(body.get("directive", "")))
                    self._send_json(res)
                    return
                if path == "/api/ai/step":
                    if body.get("directive"):
                        state.ai.directive = str(body["directive"]).strip()
                    if isinstance(body.get("config"), dict):
                        state.ai.save_config(body["config"])
                    res = state.ai.step_once()
                    self._send_json(res, status=200 if res.get("ok") else 400)
                    return
                if path == "/api/ai/release":
                    res = state.ai.release_ai_controls(all_controls=bool(body.get("all", False)))
                    self._send_json(res)
                    return
                if path == "/api/ai/clear_log":
                    res = state.ai.clear_log(reset_budget=bool(body.get("reset_budget", False)))
                    self._send_json(res)
                    return

                with state.lock:
                    if path == "/api/open":
                        ov = state.open_save(body["path"])
                        self._send_json({"ok": True, "overview": ov, "message": f"已加载存档：{ov['save_name']}"})

                    elif path == "/api/browse_save":
                        # Open native Windows file picker dialog via tkinter
                        import tkinter as tk
                        from tkinter import filedialog
                        root = tk.Tk()
                        root.withdraw()
                        root.attributes("-topmost", True)
                        init_dir = str(get_default_save_dir()) if get_default_save_dir().exists() else os.getcwd()
                        chosen = filedialog.askopenfilename(
                            title="选择 F1 Manager 2024 存档文件 (.sav)",
                            initialdir=init_dir,
                            filetypes=[("F1 Manager 存档", "*.sav"), ("所有文件", "*.*")],
                        )
                        root.destroy()
                        if chosen:
                            ov = state.open_save(chosen)
                            self._send_json({"ok": True, "selected": chosen, "overview": ov})
                        else:
                            self._send_json({"ok": True, "selected": None})

                    elif path == "/api/reload":
                        if state.session is None:
                            raise ValueError("尚未加载任何存档。")
                        state.session.load()
                        state._refresh_cached_roster_unlocked()
                        ov = state.require_service().get_overview()
                        self._send_json({"ok": True, "overview": ov, "message": "已从磁盘重新读取最新存档！"})

                    elif path == "/api/commit":
                        if state.session is None:
                            raise ValueError("尚未加载任何存档。")
                        backup = bool(body.get("backup", True))
                        tag = str(body.get("tag", ""))
                        res = state.session.commit_to_save(backup=backup, tag=tag)
                        ov = state.require_service().get_overview()
                        self._send_json({
                            "ok": True,
                            "result": res,
                            "overview": ov,
                            "message": "所有修改已成功写入存档（并自动创建了备份）！现在可以直接在游戏中载入该存档。",
                        })

                    elif path == "/api/race/control":
                        svc = state.require_service()
                        res = svc.trigger_race_control(
                            action=body["action"],
                            car_index=body.get("car_index"),
                            sc_immediate=bool(body.get("sc_immediate", False)),
                            duration_sec=float(body.get("duration_sec", 120.0)),
                            red_flag_skip_sec=float(body.get("red_flag_skip_sec", 600.0)),
                        )
                        self._send_json(res)

                    elif path == "/api/race/incident":
                        svc = state.require_service()
                        res = svc.force_driver_incident(
                            car_index=int(body["car_index"]),
                            incident_type=int(body.get("incident_type", 5)),
                            add_damage=bool(body.get("add_damage", False)),
                            immediate_dnf=bool(body.get("immediate_dnf", False)),
                            trigger_sc_or_rf=str(body.get("trigger_sc_or_rf", "none")),
                        )
                        self._send_json(res)

                    elif path == "/api/race/fault":
                        svc = state.require_service()
                        res = svc.inject_mechanical_fault(
                            car_index=int(body["car_index"]),
                            fault_type=int(body["fault_type"]),
                        )
                        self._send_json(res)

                    elif path == "/api/race/clear_car":
                        svc = state.require_service()
                        res = svc.clear_car_issues(car_index=int(body["car_index"]))
                        self._send_json(res)

                    elif path == "/api/race/car":
                        svc = state.require_service()
                        res = svc.update_car_telemetry(int(body["car_index"]), body)
                        self._send_json(res)

                    elif path == "/api/race/batch":
                        svc = state.require_service()
                        res = svc.apply_race_batch_preset(str(body["preset"]))
                        self._send_json(res)

                    elif path == "/api/race/weather":
                        svc = state.require_service()
                        res = svc.update_live_weather(
                            weather_state=int(body["weather_state"]),
                            rain=float(body.get("rain", 0.0)),
                            water_on_track=float(body.get("water_on_track", 0.0)),
                            track_temp=float(body.get("track_temp", 32.0)),
                            ambient_temp=float(body.get("ambient_temp", 24.0)),
                        )
                        self._send_json(res)

                    elif path == "/api/race/presession":
                        svc = state.require_service()
                        res = svc.update_presession_config(
                            config_team_id=int(body["config_team_id"]),
                            config_loadout_id=int(body["config_loadout_id"]),
                            fuel_load=body.get("fuel_load"),
                            confidence_pct=body.get("confidence_pct"),
                            tyre_type=body.get("tyre_type"),
                        )
                        self._send_json(res)

                    elif path == "/api/qualifying/results":
                        svc = state.require_service()
                        res = svc.save_qualifying_results(
                            race_id=int(body["race_id"]),
                            stage=int(body["stage"]),
                            sprint_shootout=int(body.get("sprint_shootout", 0)),
                            entries=body["entries"],
                        )
                        self._send_json(res)

                    elif path == "/api/qualifying/pole":
                        svc = state.require_service()
                        res = svc.promote_driver_to_pole(
                            race_id=int(body["race_id"]),
                            driver_id=int(body["driver_id"]),
                            sprint_shootout=int(body.get("sprint_shootout", 0)),
                        )
                        self._send_json(res)

                    elif path == "/api/qualifying/mid_lap":
                        svc = state.require_service()
                        res = svc.update_mid_session_best_lap(
                            car_index=int(body["car_index"]),
                            lap_time_str=str(body["lap_time_str"]),
                        )
                        self._send_json(res)

                    elif path == "/api/qualifying/penalty/add":
                        svc = state.require_service()
                        res = svc.add_grid_penalty(
                            team_id=int(body["team_id"]),
                            car_id=int(body["car_id"]),
                            reason=int(body["reason"]),
                            pit_lane_start=bool(body.get("pit_lane_start", False)),
                            serve_in_sprint=bool(body.get("serve_in_sprint", False)),
                        )
                        self._send_json(res)

                    elif path == "/api/qualifying/penalty/delete":
                        svc = state.require_service()
                        pid = body.get("penalty_id")
                        res = svc.delete_grid_penalty(int(pid) if pid is not None else None)
                        self._send_json(res)

                    elif path == "/api/career/balance":
                        svc = state.require_service()
                        res = svc.update_team_balance(int(body["team_id"]), int(body["balance"]))
                        self._send_json(res)

                    elif path == "/api/career/driver_stats":
                        svc = state.require_service()
                        res = svc.update_driver_stats(
                            staff_id=int(body["staff_id"]),
                            stats=body["stats"],
                            unspent_xp=body.get("unspent_xp"),
                            mentality=body.get("mentality"),
                            mentality_opinion=body.get("mentality_opinion"),
                            improvability=body.get("improvability"),
                            aggression=body.get("aggression"),
                            marketability=body.get("marketability"),
                            has_super_license=body.get("has_super_license"),
                        )
                        self._send_json(res)

                    elif path == "/api/career/driver_copy":
                        svc = state.require_service()
                        res = svc.copy_driver_abilities(
                            source_staff_id=int(body["source_staff_id"]),
                            target_staff_id=int(body["target_staff_id"]),
                            copy_stats=bool(body.get("copy_stats", True)),
                            copy_growth=bool(body.get("copy_growth", True)),
                            copy_mentality=bool(body.get("copy_mentality", False)),
                            delta=int(body.get("delta", 0)),
                        )
                        self._send_json(res)

                    elif path == "/api/career/driver_preset":
                        svc = state.require_service()
                        res = svc.apply_driver_preset(
                            staff_id=int(body["staff_id"]),
                            preset=str(body["preset"]),
                        )
                        self._send_json(res)

                    elif path == "/api/career/repair_parts":
                        svc = state.require_service()
                        tid = body.get("team_id")
                        res = svc.repair_team_parts(
                            team_id=int(tid) if tid is not None else None,
                            condition_pct=float(body.get("condition_pct", 100.0)),
                        )
                        self._send_json(res)

                    elif path == "/api/career/race_weather":
                        svc = state.require_service()
                        res = svc.update_race_weather_and_sc(
                            race_id=int(body["race_id"]),
                            track_id=int(body["track_id"]),
                            weather_practice=int(body["weather_practice"]),
                            weather_quali=int(body["weather_quali"]),
                            weather_race=int(body["weather_race"]),
                            temp_race=float(body.get("temp_race", 25.0)),
                            sc_chance_pct=float(body.get("sc_chance_pct", 50.0)),
                        )
                        self._send_json(res)

                    elif path == "/api/backups/restore":
                        if state.session is None:
                            raise ValueError("请先加载一个目标存档位置，再执行备份还原。")
                        bpath = Path(body["backup_path"]).resolve()
                        bdir = get_backup_dir(state.trainer_root).resolve()
                        if bdir not in bpath.parents or not bpath.is_file():
                            raise ValueError("备份文件路径无效。")
                        # Safety backup of current file before overwriting
                        if state.session.save_path.exists():
                            create_backup(state.session.save_path, state.trainer_root, tag="before_restore")
                        atomic_write_bytes(state.session.save_path, bpath.read_bytes())
                        state.session.load()
                        ov = state.require_service().get_overview()
                        self._send_json({"ok": True, "overview": ov, "message": f"已将备份 {bpath.name} 还原至 {state.session.save_path.name}！"})

                    elif path == "/api/sql/exec":
                        svc = state.require_service()
                        res = svc.execute_sql(str(body.get("sql", "")), max_rows=int(body.get("max_rows", 200)))
                        self._send_json({"ok": True, "result": res})

                    else:
                        self._send_json({"ok": False, "error": f"Unknown endpoint: {path}"}, status=404)
            except Exception as exc:
                if os.environ.get("F1M24_DEBUG"):
                    traceback.print_exc()
                self._send_json({"ok": False, "error": str(exc)}, status=400)

    return TrainerRequestHandler


class ReusableTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    # CRITICAL ON WINDOWS: SO_REUSEADDR on Windows allows MULTIPLE pythonw.exe processes
    # to stack onto the exact same port 18024! Must be False + SO_EXCLUSIVEADDRUSE!
    allow_reuse_address = (os.name != "nt")

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except OSError:
                pass
        super().server_bind()


def find_free_port(preferred: int = 18024) -> int:
    for port in range(preferred, preferred + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                except OSError:
                    pass
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def launch_app_window(url: str) -> None:
    """Open the trainer UI as a clean standalone app window using Edge/Chrome --app mode."""
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    ]
    for exe in candidates:
        if exe.is_file():
            try:
                subprocess.Popen(
                    [str(exe), f"--app={url}", "--window-size=1440,920"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except OSError:
                pass
    webbrowser.open(url)


def _kill_pid_if_python(pid: int) -> bool:
    """Safely terminate a stale python/pythonw trainer PID on Windows."""
    if pid <= 0 or pid == os.getpid():
        return False
    if os.name != "nt":
        return False
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        PROCESS_TERMINATE = 0x0001
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = k32.OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            buf = ctypes.create_unicode_buffer(512)
            sz = ctypes.c_uint32(512)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
                exe_lower = buf.value.lower()
                if "python" not in Path(exe_lower).name:
                    return False
            k32.TerminateProcess(h, 0)
            return True
        finally:
            k32.CloseHandle(h)
    except Exception:
        return False


def shutdown_existing_instance(port: int, trainer_root: Path = TRAINER_ROOT) -> None:
    """Stop ALL previously running trainer instances (via HTTP shutdown + PID lockfile) so zero zombies accumulate!"""
    import urllib.request

    # 1. Drain any stacked listeners on the port via /api/shutdown
    if port > 0:
        for _ in range(4):
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/shutdown",
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=0.5):
                    pass
                time.sleep(0.25)
            except Exception:
                break

    # 2. Check trainer.pid in case an older pythonw.exe hung without answering HTTP
    pid_file = trainer_root / "trainer.pid"
    if port == 18024 and pid_file.is_file():
        try:
            old_pid = int(pid_file.read_text(encoding="utf-8").strip())
            if old_pid != os.getpid():
                _kill_pid_if_python(old_pid)
                time.sleep(0.15)
        except Exception:
            pass


def create_server(
    port: int = 18024,
    trainer_root: Path = TRAINER_ROOT,
    auto_load: bool = True,
    lang: Optional[str] = None,
) -> tuple[ReusableTCPServer, AppState]:
    state = AppState(trainer_root, lang=lang)
    if auto_load:
        try:
            state.auto_open_latest()
        except Exception:
            pass
    if port > 0:
        shutdown_existing_instance(port, trainer_root)
    actual_port = port if port == 0 else find_free_port(port)
    server_ref: list[Any] = [None]
    server = ReusableTCPServer(("127.0.0.1", actual_port), make_handler(state, server_ref))
    server_ref[0] = server
    return server, state


def main() -> None:
    # Under pythonw.exe (windowless launch), sys.stdout / sys.stderr are None -> log to trainer.log
    if sys.stdout is None or sys.stderr is None:
        try:
            log_file = open(TRAINER_ROOT / "trainer.log", "a", encoding="utf-8", buffering=1)
            if sys.stdout is None:
                sys.stdout = log_file
            if sys.stderr is None:
                sys.stderr = log_file
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="F1 Manager 2024 实时 & 离线修改器")
    parser.add_argument("--port", type=int, default=18024, help="本地监听端口 (默认 18024)")
    parser.add_argument("--no-browser", action="store_true", help="无头模式：仅启动 HTTP 服务，不弹出浮窗或浏览器")
    parser.add_argument("--web-only", action="store_true", help="仅打开网页完整版，不启动游戏内浮窗")
    parser.add_argument("--with-web", action="store_true", help="启动游戏内浮窗的同时也打开网页完整版")
    parser.add_argument("--collapsed", action="store_true", help="浮窗启动时默认收起为角落小浮标")
    parser.add_argument("--auto-exit", action="store_true", help="游戏退出后自动关闭浮窗与后台服务")
    parser.add_argument("--lang", type=str, default="", help="界面语言 / UI language: zh | en")
    parser.add_argument("--save", type=str, default="", help="启动时自动打开指定 .sav 文件")
    args = parser.parse_args()

    chosen_lang = save_lang(TRAINER_ROOT, args.lang) if args.lang else load_saved_lang(TRAINER_ROOT)
    server, state = create_server(port=args.port, auto_load=(not args.save), lang=chosen_lang)
    state.standalone_process = True

    # Write singleton PID lockfile and remove on exit
    pid_file = TRAINER_ROOT / "trainer.pid"
    try:
        pid_file.write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        pass

    def _cleanup_pid_file() -> None:
        try:
            if pid_file.is_file() and pid_file.read_text(encoding="utf-8").strip() == str(os.getpid()):
                pid_file.unlink()
        except Exception:
            pass

    atexit.register(_cleanup_pid_file)

    if args.save:
        state.open_save(args.save)

    bound_port = server.server_address[1]
    url = f"http://127.0.0.1:{bound_port}/?lang={state.lang}"
    print("=" * 60)
    print("  F1 Manager 2024 Pit-Wall Trainer (In-Game Overlay + Web)")
    print(f"  Local URL: {url}  |  Lang: {state.lang.upper()}  |  PID: {os.getpid()}")
    print(f"  Open Source (GPL-3.0): {REPO_URL}")
    print("=" * 60)

    use_overlay = (not args.no_browser) and (not args.web_only)

    if use_overlay:
        from core.overlay_hud import InGameOverlayHUD

        srv_thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.5},
            name="F1M24-HttpServer",
            daemon=True,
        )
        srv_thread.start()

        if args.with_web:
            threading.Timer(0.4, lambda: launch_app_window(f"http://127.0.0.1:{bound_port}/?lang={state.lang}")).start()

        def _shutdown_server():
            threading.Thread(target=server.shutdown, daemon=True).start()

        def _open_web():
            launch_app_window(f"http://127.0.0.1:{bound_port}/?lang={state.lang}")

        def _on_lang_change(new_l: str):
            state.lang = save_lang(TRAINER_ROOT, new_l)
            state.live.lang = state.lang
            state.ai.lang = state.lang

        hud = InGameOverlayHUD(
            live=state.live,
            open_web_cb=_open_web,
            shutdown_cb=_shutdown_server,
            start_collapsed=args.collapsed,
            auto_exit=args.auto_exit,
            lang=state.lang,
            on_lang_change=_on_lang_change,
            ai_director=state.ai,
        )
        state.overlay = hud
        try:
            hud.run()
        except KeyboardInterrupt:
            pass
        finally:
            _cleanup_pid_file()
            t_kill = threading.Timer(1.5, lambda: os._exit(0))
            t_kill.daemon = True
            t_kill.start()
            server.shutdown()
            server.server_close()
            state.close()
    else:
        if not args.no_browser:
            threading.Timer(0.4, launch_app_window, args=(url,)).start()
            # In --web-only mode, auto-exit cleanly if all browser tabs have been closed
            # (no HTTP requests for > 75s AND AI Director is not actively running)
            def _web_idle_watchdog() -> None:
                time.sleep(45.0)  # initial browser startup grace period
                while True:
                    time.sleep(10.0)
                    idle_sec = time.time() - state.last_http_ts
                    if idle_sec > 75.0 and not state.ai.running:
                        _cleanup_pid_file()
                        threading.Thread(target=server.shutdown, daemon=True).start()
                        return

            threading.Thread(target=_web_idle_watchdog, name="F1M24-WebWatchdog", daemon=True).start()

        try:
            server.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            print("\n正在关闭修改器...")
        finally:
            _cleanup_pid_file()
            server.server_close()
            state.close()


if __name__ == "__main__":
    main()
