"""Domain service layer for F1 Manager 2024 offline save & mid-session trainer."""

from __future__ import annotations

import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from .enums import (
    CAR_TRACK_LOCATION,
    DRIVER_STATS,
    EVENT_FLAGS,
    EVENT_FLAGS_ZH,
    MECHANICAL_FAULTS,
    PART_DAMAGE_LEVEL,
    PART_TYPES_ZH,
    PENALTY_TYPES_ZH,
    RACE_COMPLETE_STATE,
    RACE_CONTROL_RESPONSE,
    RACE_CONTROL_SEVERITY,
    RACING_INCIDENT,
    SAFETY_CAR_STATE,
    TEAM_META,
    TRACK_NAMES_ZH,
    WEATHER_STATES,
    WEEKEND_STAGE,
    WEEKEND_TYRE_TYPE,
)
from .save_io import SaveDatabaseSession


_STRING_LITERAL_RE = re.compile(r"\[STRING_LITERAL:Value=\|(.*?)\|\]")
_STAFF_NAME_RE = re.compile(r"\[StaffName_(?:Forename|Surname)_(?:Male_|Female_)?([^\]]+)\]")
_DRIVER_CODE_RE = re.compile(r"\[DriverCode_([^\]]+)\]")


def clean_loc_text(raw: Optional[str]) -> str:
    """Decode Frontier localization keys like [StaffName_Surname_Verstappen] or STRING_LITERAL."""
    if not raw:
        return ""
    s = str(raw).strip()
    m = _STRING_LITERAL_RE.search(s)
    if m:
        return m.group(1)
    m = _STAFF_NAME_RE.match(s)
    if m:
        token = re.sub(r"\d+$", "", m.group(1))
        # Special cases like OWard, OSullivan, deHeus, AndreaKimi
        token = token.replace("OWard", "O'Ward").replace("OSullivan", "O'Sullivan")
        # Split CamelCase except after apostrophe or lowercase prefix like "deHeus"
        token = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", token)
        return token
    m = _DRIVER_CODE_RE.match(s)
    if m:
        return m.group(1).upper()
    return s


def format_lap_time(seconds: Optional[float]) -> str:
    if seconds is None or seconds <= 0:
        return "--:--.---"
    mins = int(seconds // 60)
    rem = seconds - mins * 60
    return f"{mins}:{rem:06.3f}"


def parse_lap_time(val: Any) -> float:
    """Parse either float seconds (e.g. '90.512') or mm:ss.mmm (e.g. '1:30.512')."""
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s or s.startswith("--"):
        return 0.0
    if ":" in s:
        parts = s.split(":")
        return float(parts[0]) * 60.0 + float(parts[1])
    return float(s)


class TrainerService:
    """High-level read/write operations on an open SaveDatabaseSession."""

    def __init__(self, session: SaveDatabaseSession):
        self.session = session

    @property
    def conn(self) -> sqlite3.Connection:
        if self.session.conn is None:
            raise RuntimeError("数据库连接未就绪。")
        return self.session.conn

    def _mark_dirty(self) -> None:
        self.session.dirty = True

    def _table_exists(self, table: str) -> bool:
        r = self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        return r is not None

    # ------------------------------------------------------------------
    # Teams, Drivers & CarIndex Mapping
    # ------------------------------------------------------------------
    def get_f1_teams(self) -> List[Dict[str, Any]]:
        player = self.conn.execute("SELECT TeamID, CustomTeamEnabled FROM Player LIMIT 1").fetchone()
        player_team_id = int(player["TeamID"]) if player else 1
        custom_enabled = bool(player["CustomTeamEnabled"]) if player else False

        rows = self.conn.execute(
            "SELECT TeamID, TeamName, TeamNameLocKey, IsCustomTeam FROM Teams WHERE Formula = 1 ORDER BY TeamID"
        ).fetchall()
        teams = []
        for r in rows:
            tid = int(r["TeamID"])
            if tid == 32 and not custom_enabled:
                continue
            meta = TEAM_META.get(tid, {"label": r["TeamName"], "short": f"T{tid}", "color": "#888888"})
            display_name = meta["label"]
            if r["IsCustomTeam"]:
                custom_name = clean_loc_text(r["TeamNameLocKey"]) or r["TeamName"]
                display_name = f"{custom_name} (自定义)"
            teams.append({
                "team_id": tid,
                "name": display_name,
                "raw_name": r["TeamName"],
                "short": meta["short"],
                "color": meta["color"],
                "is_custom": bool(r["IsCustomTeam"]),
                "is_player": tid == player_team_id,
            })
        return teams

    def get_active_f1_drivers(self) -> List[Dict[str, Any]]:
        """Return active F1 race drivers (PosInTeam 1 & 2) with canonical CarIndex mapping."""
        teams = {t["team_id"]: t for t in self.get_f1_teams()}
        team_order = [t["team_id"] for t in self.get_f1_teams()]  # [1..10] or [1..10, 32]
        team_slot_map = {tid: idx for idx, tid in enumerate(team_order)}
        # Config TeamID: 1..10 -> 1..10, 32 -> 11
        config_tid_map = {tid: (11 if tid == 32 else tid) for tid in team_order}

        rows = self.conn.execute(
            """
            SELECT c.TeamID, c.PosInTeam, c.StaffID,
                   b.FirstName, b.LastName,
                   d.DriverCode, d.AssignedCarNumber, d.LastKnownDriverNumber
            FROM Staff_Contracts c
            JOIN Staff_DriverData d ON c.StaffID = d.StaffID
            JOIN Staff_BasicData b ON c.StaffID = b.StaffID
            JOIN Teams tm ON c.TeamID = tm.TeamID
            WHERE c.ContractType = 0 AND tm.Formula = 1 AND c.PosInTeam IN (1, 2)
            ORDER BY c.TeamID, c.PosInTeam
            """
        ).fetchall()

        drivers = []
        for r in rows:
            tid = int(r["TeamID"])
            if tid not in teams:
                continue
            pos = int(r["PosInTeam"])
            slot = team_slot_map[tid]
            car_index = slot * 2 + (pos - 1)
            fn = clean_loc_text(r["FirstName"])
            ln = clean_loc_text(r["LastName"])
            full_name = f"{fn} {ln}".strip()
            code = clean_loc_text(r["DriverCode"]) or (ln[:3].upper() if ln else f"D{r['StaffID']}")
            tinfo = teams[tid]
            drivers.append({
                "car_index": car_index,
                "config_team_id": config_tid_map[tid],
                "config_loadout_id": pos - 1,  # Save_CarConfig uses 0 and 1
                "parts_loadout_id": pos,       # Parts_CarLoadout uses 1 and 2
                "team_id": tid,
                "team_name": tinfo["name"],
                "team_short": tinfo["short"],
                "team_color": tinfo["color"],
                "is_player": tinfo["is_player"],
                "pos_in_team": pos,
                "staff_id": int(r["StaffID"]),
                "name": full_name,
                "code": code,
                "car_number": r["LastKnownDriverNumber"] or r["AssignedCarNumber"] or 0,
            })

        # Cross-verify CarIndex -> StaffID via Save_Strategist_LapHistory if present
        if self._table_exists("Save_Strategist_LapHistory"):
            hist = self.conn.execute(
                """
                SELECT CarIndex, Lap, RacePosition, DriverInFrontID, DriverBehindID
                FROM Save_Strategist_LapHistory
                WHERE Lap = (SELECT MAX(Lap) FROM Save_Strategist_LapHistory)
                ORDER BY RacePosition
                """
            ).fetchall()
            if len(hist) >= 2:
                # For pos i, the row at pos i+1 has DriverInFrontID == StaffID of car at pos i
                inferred: Dict[int, int] = {}
                for i in range(len(hist)):
                    ci = int(hist[i]["CarIndex"])
                    if i + 1 < len(hist) and hist[i + 1]["DriverInFrontID"]:
                        inferred[ci] = int(hist[i + 1]["DriverInFrontID"])
                    elif i > 0 and hist[i - 1]["DriverBehindID"]:
                        inferred[ci] = int(hist[i - 1]["DriverBehindID"])
                if inferred:
                    by_staff = {d["staff_id"]: d for d in drivers}
                    for ci, sid in inferred.items():
                        if sid in by_staff:
                            by_staff[sid]["car_index"] = ci

        drivers.sort(key=lambda d: d["car_index"])
        return drivers

    def _car_driver_map(self) -> Dict[int, Dict[str, Any]]:
        return {d["car_index"]: d for d in self.get_active_f1_drivers()}

    # ------------------------------------------------------------------
    # Overview / Dashboard Summary
    # ------------------------------------------------------------------
    def get_overview(self) -> Dict[str, Any]:
        pstate = self.conn.execute("SELECT Day, CurrentSeason FROM Player_State LIMIT 1").fetchone()
        player = self.conn.execute("SELECT FirstName, LastName, TeamID, CustomTeamEnabled FROM Player LIMIT 1").fetchone()
        teams = {t["team_id"]: t for t in self.get_f1_teams()}
        player_team_id = int(player["TeamID"]) if player else 1
        player_team = teams.get(player_team_id, {"name": f"Team {player_team_id}", "color": "#e10600"})

        bal_row = self.conn.execute(
            "SELECT Balance FROM Finance_TeamBalance WHERE TeamID = ?", (player_team_id,)
        ).fetchone()
        balance = int(bal_row["Balance"]) if bal_row else 0

        # Mid-session status
        wk = self.conn.execute("SELECT * FROM Save_Weekend LIMIT 1").fetchone()
        sim_cars_cnt = self.conn.execute("SELECT COUNT(*) FROM Save_RaceSimCars").fetchone()[0]
        sim_mgr = self.conn.execute("SELECT * FROM Save_RaceSimManager LIMIT 1").fetchone()

        weekend_info = None
        if wk:
            race_row = self.conn.execute(
                """
                SELECT r.RaceID, r.TrackID, t.Name AS TrackName, t.Laps
                FROM Races r JOIN Races_Tracks t ON r.TrackID = t.TrackID
                WHERE r.RaceID = ?
                """,
                (wk["RaceID"],),
            ).fetchone()
            stage_code = int(wk["WeekendStage"])
            stage_en, stage_zh = WEEKEND_STAGE.get(stage_code, (f"Stage{stage_code}", f"阶段 {stage_code}"))
            tname = race_row["TrackName"] if race_row else "Unknown"
            weekend_info = {
                "race_id": int(wk["RaceID"]),
                "track_name": TRACK_NAMES_ZH.get(tname, tname),
                "track_raw": tname,
                "stage_code": stage_code,
                "stage_en": stage_en,
                "stage_zh": stage_zh,
                "mid_session_save": bool(wk["MidSessionSave"]),
                "current_lap": int(wk["CurrentLap"]),
                "lap_count": int(wk["LapCount"]),
                "time_remaining": float(wk["TimeRemaining"]),
                "track_rubber": float(wk["TrackRubber"]),
            }

        # Next or latest race in current season
        cur_season = int(pstate["CurrentSeason"]) if pstate else 2024
        next_race = self.conn.execute(
            """
            SELECT r.RaceID, r.Day, r.State, t.Name AS TrackName
            FROM Races r JOIN Races_Tracks t ON r.TrackID = t.TrackID
            WHERE r.SeasonID = ? AND r.State IN (0, 1)
            ORDER BY r.Day ASC LIMIT 1
            """,
            (cur_season,),
        ).fetchone()

        return {
            "save_path": str(self.session.save_path),
            "save_name": self.session.save_path.name,
            "dirty": self.session.dirty,
            "external_update": self.session.has_external_update(),
            "season": cur_season,
            "day": int(pstate["Day"]) if pstate else 0,
            "player_name": f"{player['FirstName']} {player['LastName']}".strip() if player else "Principal",
            "player_team_id": player_team_id,
            "player_team_name": player_team["name"],
            "player_team_color": player_team["color"],
            "player_balance": balance,
            "custom_team_enabled": bool(player["CustomTeamEnabled"]) if player else False,
            "has_mid_session": sim_cars_cnt > 0,
            "sim_cars_count": int(sim_cars_cnt),
            "has_sim_manager": sim_mgr is not None,
            "weekend": weekend_info,
            "next_race": {
                "race_id": int(next_race["RaceID"]),
                "track_name": TRACK_NAMES_ZH.get(next_race["TrackName"], next_race["TrackName"]),
                "state": int(next_race["State"]),
            } if next_race else None,
        }

    # ------------------------------------------------------------------
    # Scale Detection Helpers (auto-adapt to exact units in save DB)
    # ------------------------------------------------------------------
    def _detect_tyre_condition_scale(self) -> float:
        """Return 100.0 if Save_RaceSimCars_Parts.Tyre1Condition uses 0..100, else 1.0 (0..1)."""
        r = self.conn.execute(
            "SELECT MAX(MAX(Tyre1Condition, Tyre2Condition), MAX(Tyre3Condition, Tyre4Condition)) AS m FROM Save_RaceSimCars_Parts"
        ).fetchone()
        if r and r["m"] is not None and float(r["m"]) > 1.5:
            return 100.0
        return 1.0

    def _detect_tyre_alloc_mode(self) -> Tuple[str, float]:
        """Detect whether Save_CarTyreAllocation.*Wear stores remaining ('remaining') or consumed ('wear'),
        and scale (1.0 or 100.0) by inspecting unused sets (LapsCompleted = 0)."""
        r = self.conn.execute(
            "SELECT AVG(FrontLeftWear) AS a, MAX(FrontLeftWear) AS m FROM Save_CarTyreAllocation WHERE LapsCompleted = 0"
        ).fetchone()
        if r and r["a"] is not None:
            avg_unused = float(r["a"])
            max_unused = float(r["m"])
            if avg_unused > 50.0:
                return "remaining", 100.0
            if avg_unused > 0.5:
                return "remaining", 1.0
            # Unused is ~0.0 -> accumulated wear (0 = fresh)
            r_all = self.conn.execute("SELECT MAX(FrontLeftWear) AS m FROM Save_CarTyreAllocation").fetchone()
            scale = 100.0 if (r_all and r_all["m"] is not None and float(r_all["m"]) > 1.5) else 1.0
            return "wear", scale
        return "remaining", 1.0

    def _detect_ers_scale(self) -> float:
        """Detect ErsBatteryCharge scale in Save_RaceSimCars_Misc (1.0, 100.0, or 4000000.0)."""
        r = self.conn.execute("SELECT MAX(ErsBatteryCharge) AS m FROM Save_RaceSimCars_Misc").fetchone()
        if r and r["m"] is not None:
            m = float(r["m"])
            if m > 1000.0:
                return 4000000.0
            if m > 1.5:
                return 100.0
        return 1.0

    # ------------------------------------------------------------------
    # Mid-Session Race State: Read
    # ------------------------------------------------------------------
    def get_race_state(self) -> Dict[str, Any]:
        drivers_map = self._car_driver_map()
        sim_mgr = self.conn.execute("SELECT * FROM Save_RaceSimManager LIMIT 1").fetchone()
        rc = self.conn.execute("SELECT * FROM Save_RaceControl LIMIT 1").fetchone()
        rc_incidents = [dict(r) for r in self.conn.execute("SELECT * FROM Save_RaceControl_Incidents ORDER BY CarID")]

        cars_rows = self.conn.execute("SELECT * FROM Save_RaceSimCars ORDER BY RacePosition ASC, CarIndex ASC").fetchall()
        parts_map = {int(r["CarIndex"]): dict(r) for r in self.conn.execute("SELECT * FROM Save_RaceSimCars_Parts")}
        inc_map = {int(r["CarIndex"]): dict(r) for r in self.conn.execute("SELECT * FROM Save_RaceSimCars_Incident")}
        misc_map = {int(r["CarIndex"]): dict(r) for r in self.conn.execute("SELECT * FROM Save_RaceSimCars_Misc")}
        strat_map = {int(r["CarIndex"]): dict(r) for r in self.conn.execute("SELECT * FROM Save_RaceSimCars_Strategy")}
        simple_map = {int(r["CarIndex"]): dict(r) for r in self.conn.execute("SELECT * FROM Save_SimpleSimCars")}

        faults_by_car: Dict[int, List[Dict[str, Any]]] = {}
        for r in self.conn.execute("SELECT * FROM Save_RaceSimCar_MechancialIssues"):
            ci = int(r["CarIndex"])
            ft = int(r["FaultType"])
            en, zh = MECHANICAL_FAULTS.get(ft, (r["FaultName"], r["FaultName"]))
            faults_by_car.setdefault(ci, []).append({
                "fault_type": ft,
                "fault_name": r["FaultName"] or en,
                "fault_zh": zh,
            })

        # Tyre allocation map for compound display
        tyre_alloc_map: Dict[Tuple[int, int], Dict[str, Any]] = {}
        for r in self.conn.execute("SELECT * FROM Save_CarTyreAllocation"):
            tyre_alloc_map[(int(r["CarID"]), int(r["TyreSetID"]))] = dict(r)

        tyre_scale = self._detect_tyre_condition_scale()
        ers_scale = self._detect_ers_scale()

        cars = []
        for cr in cars_rows:
            ci = int(cr["CarIndex"])
            drv = drivers_map.get(ci, {
                "name": f"Car #{ci}",
                "code": f"C{ci:02d}",
                "team_name": "Unknown",
                "team_short": "UNK",
                "team_color": "#888888",
                "is_player": False,
                "staff_id": -1,
                "team_id": -1,
                "car_number": ci,
            })
            p = parts_map.get(ci, {})
            inc = inc_map.get(ci, {})
            misc = misc_map.get(ci, {})
            strat = strat_map.get(ci, {})
            simp = simple_map.get(ci, {})

            t1 = float(p.get("Tyre1Condition", tyre_scale)) / tyre_scale * 100.0
            t2 = float(p.get("Tyre2Condition", tyre_scale)) / tyre_scale * 100.0
            t3 = float(p.get("Tyre3Condition", tyre_scale)) / tyre_scale * 100.0
            t4 = float(p.get("Tyre4Condition", tyre_scale)) / tyre_scale * 100.0
            tyre_pct = round(min(t1, t2, t3, t4), 1)
            tyre_temp = round(
                (
                    float(p.get("Tyre1SurfaceTemperature") or 90.0)
                    + float(p.get("Tyre2SurfaceTemperature") or 90.0)
                    + float(p.get("Tyre3SurfaceTemperature") or 90.0)
                    + float(p.get("Tyre4SurfaceTemperature") or 90.0)
                ) / 4.0,
                1,
            )

            ers_raw = float(misc.get("ErsBatteryCharge", 0.0))
            ers_pct = round(max(0.0, min(100.0, ers_raw / ers_scale * 100.0)), 1)

            active_tyre_id = int(cr["CurrentActiveTyreID"])
            alloc = tyre_alloc_map.get((ci, active_tyre_id)) or tyre_alloc_map.get((ci + 1, active_tyre_id))
            compound_code = int(alloc["WeekendTyreType"]) if alloc else 2
            comp_en, comp_zh, comp_color = WEEKEND_TYRE_TYPE.get(compound_code, ("Soft", "软胎 (S)", "#e10600"))

            wanted_inc = int(inc.get("WantedRacingIncident", 0))
            active_inc = int(inc.get("ActiveRacingIncident", 0))
            comp_state = int(cr["RaceCompleteState"])

            pen_total = sum(float(strat.get(f"TimePenalty{k}", 0.0) or 0.0) for k in (1, 2, 3, 4))

            cars.append({
                "car_index": ci,
                "driver_name": drv["name"],
                "driver_code": drv["code"],
                "car_number": drv["car_number"],
                "staff_id": drv["staff_id"],
                "team_id": drv["team_id"],
                "team_name": drv["team_name"],
                "team_short": drv["team_short"],
                "team_color": drv["team_color"],
                "is_player": drv["is_player"],
                "active": bool(cr["Active"]),
                "race_position": int(cr["RacePosition"]),
                "lap_count": int(cr["LapCount"]),
                "race_complete_state": comp_state,
                "race_complete_zh": RACE_COMPLETE_STATE.get(comp_state, ("", "未知"))[1],
                "fuel": round(float(cr["Fuel"]), 2),
                "engine_temp": round(float(cr["EngineTemperature"]), 1),
                "ers_pct": ers_pct,
                "tyre_pct": tyre_pct,
                "tyre_fl": round(t1, 1),
                "tyre_fr": round(t2, 1),
                "tyre_rl": round(t3, 1),
                "tyre_rr": round(t4, 1),
                "tyre_temp": tyre_temp,
                "tyre_set_id": active_tyre_id,
                "tyre_compound": comp_en,
                "tyre_compound_zh": comp_zh,
                "tyre_compound_color": comp_color,
                "damage": {
                    "body": int(p.get("BodyDamageLevel", 0)),
                    "front_wing": int(p.get("FrontWingDamageLevel", 0)),
                    "rear_wing": int(p.get("RearWingDamageLevel", 0)),
                    "sidepods": int(p.get("SidePodsDamageLevel", 0)),
                    "floor": int(p.get("FloorDamageLevel", 0)),
                    "suspension": int(p.get("SuspensionDamageLevel", 0)),
                },
                "wanted_incident": wanted_inc,
                "wanted_incident_zh": RACING_INCIDENT.get(wanted_inc, ("", "无"))[1],
                "active_incident": active_inc,
                "active_incident_zh": RACING_INCIDENT.get(active_inc, ("", "无"))[1],
                "next_track_node": int(simp.get("NextTrackNode", 0)),
                "speed_kph": round(float(simp.get("Speed", 0.0)) * 3.6, 1) if float(simp.get("Speed", 0.0)) < 130 else round(float(simp.get("Speed", 0.0)), 1),
                "time_penalty": round(pen_total, 1),
                "faults": faults_by_car.get(ci, []),
            })

        # Decode RaceEventFlags
        flags_val = int(sim_mgr["RaceEventFlags"]) if sim_mgr else 0
        active_flags = [
            {"bit": bit, "label": label}
            for bit, label in EVENT_FLAGS_ZH.items()
            if flags_val & bit
        ]
        sc_state = int(sim_mgr["SafetyCarState"]) if sim_mgr else 0

        # Live weather
        weather_rows = [dict(r) for r in self.conn.execute("SELECT * FROM Save_WeatherHistory ORDER BY Time DESC LIMIT 5")]
        latest_weather = weather_rows[0] if weather_rows else None

        # Pre-session car configs (always available even outside mid-session!)
        pre_configs = self.get_presession_configs()

        return {
            "has_mid_session": len(cars) > 0,
            "sim_time": float(sim_mgr["SimTime"]) if sim_mgr else 0.0,
            "race_event_flags": flags_val,
            "active_flags": active_flags,
            "safety_car_state": sc_state,
            "safety_car_state_zh": SAFETY_CAR_STATE.get(sc_state, ("None", "无安全车"))[1],
            "race_control": dict(rc) if rc else None,
            "race_control_incidents": [
                {
                    **inc,
                    "driver_name": drivers_map.get(int(inc["CarID"]), {}).get("name", f"Car #{inc['CarID']}"),
                    "response_zh": RACE_CONTROL_RESPONSE.get(int(inc["Response"]), ("", str(inc["Response"])))[1],
                    "severity_zh": RACE_CONTROL_SEVERITY.get(int(inc["Severity"]), ("", str(inc["Severity"])))[1],
                }
                for inc in rc_incidents
            ],
            "cars": cars,
            "latest_weather": latest_weather,
            "pre_configs": pre_configs,
            "tyre_alloc_count": self.conn.execute("SELECT COUNT(*) FROM Save_CarTyreAllocation").fetchone()[0],
            "enums": {
                "racing_incidents": [{"value": k, "en": v[0], "zh": v[1]} for k, v in RACING_INCIDENT.items()],
                "safety_car_states": [{"value": k, "en": v[0], "zh": v[1]} for k, v in SAFETY_CAR_STATE.items()],
                "mechanical_faults": [{"value": k, "en": v[0], "zh": v[1]} for k, v in MECHANICAL_FAULTS.items()],
                "damage_levels": [{"value": k, "en": v[0], "zh": v[1]} for k, v in PART_DAMAGE_LEVEL.items()],
                "weather_states": [{"value": k, "en": v[0], "zh": v[1], "rain": v[2]} for k, v in WEATHER_STATES.items()],
            },
        }

    def get_presession_configs(self) -> List[Dict[str, Any]]:
        """Read Save_CarConfig (fuel load, driver confidence, tyre choice) usable even before race starts."""
        drivers = self.get_active_f1_drivers()
        by_cfg = {(d["config_team_id"], d["config_loadout_id"]): d for d in drivers}
        rows = self.conn.execute(
            """
            SELECT TeamID, LoadoutID, DriverConfidence, SessionSetupFuelLoad,
                   SessionSetupTyreType, TrackAcclimatisation
            FROM Save_CarConfig
            ORDER BY TeamID, LoadoutID
            """
        ).fetchall()
        out = []
        for r in rows:
            key = (int(r["TeamID"]), int(r["LoadoutID"]))
            drv = by_cfg.get(key)
            if not drv:
                continue
            tyre_t = int(r["SessionSetupTyreType"]) if r["SessionSetupTyreType"] is not None else 0
            out.append({
                "config_team_id": key[0],
                "config_loadout_id": key[1],
                "car_index": drv["car_index"],
                "driver_name": drv["name"],
                "driver_code": drv["code"],
                "team_name": drv["team_name"],
                "team_short": drv["team_short"],
                "team_color": drv["team_color"],
                "is_player": drv["is_player"],
                "fuel_load": round(float(r["SessionSetupFuelLoad"] or 0.0), 2),
                "confidence": round(float(r["DriverConfidence"] or 0.0) * 100.0, 1),
                "tyre_type": tyre_t,
                "tyre_zh": WEEKEND_TYRE_TYPE.get(tyre_t, ("Hard", "硬胎 (H)", "#fff"))[1],
                "acclimatisation": round(float(r["TrackAcclimatisation"] or 0.0) * 100.0, 1),
            })
        return out

    # ------------------------------------------------------------------
    # Mid-Session Race Control Actions: Red Flag, Safety Car, VSC, Green
    # ------------------------------------------------------------------
    def _ensure_mid_session(self) -> float:
        mgr = self.conn.execute("SELECT SimTime FROM Save_RaceSimManager LIMIT 1").fetchone()
        if mgr is None:
            raise ValueError(
                "当前存档不是「比赛中途存档」(Save_RaceSimManager 为空)。\n"
                "请先在游戏比赛进行中按 ESC → 点击「保存」生成中途存档，再点击刷新加载！"
            )
        return float(mgr["SimTime"])

    def trigger_race_control(
        self,
        action: str,
        car_index: Optional[int] = None,
        sc_immediate: bool = False,
        duration_sec: float = 120.0,
        red_flag_skip_sec: float = 600.0,
    ) -> Dict[str, Any]:
        """Trigger Red Flag, Safety Car, VSC, Yellow Flag, or Clear back to Green Flag."""
        sim_time = self._ensure_mid_session()
        mgr = self.conn.execute("SELECT * FROM Save_RaceSimManager LIMIT 1").fetchone()
        flags = int(mgr["RaceEventFlags"])

        # Clear all incident/SC/flag bits first before applying target mode
        flag_mask_clear = (
            EVENT_FLAGS["SafetyCarRequested"]
            | EVENT_FLAGS["SafetyCarOnTrack"]
            | EVENT_FLAGS["VirtualSafetyCar"]
            | EVENT_FLAGS["StillYellowFlag"]
            | EVENT_FLAGS["WavedYellowFlag"]
            | EVENT_FLAGS["DoubleYellowFlag"]
            | EVENT_FLAGS["YellowRedFlag"]
            | EVENT_FLAGS["RedFlag"]
            | EVENT_FLAGS["SafetyCarOut"]
        )
        base_flags = flags & ~flag_mask_clear

        # Pick a target car for Save_RaceControl_Incidents if not specified
        if car_index is None:
            r_last = self.conn.execute(
                "SELECT CarIndex FROM Save_RaceSimCars ORDER BY RacePosition DESC LIMIT 1"
            ).fetchone()
            car_index = int(r_last["CarIndex"]) if r_last else 0

        # Ensure Save_RaceControl singleton row exists
        rc_exists = self.conn.execute("SELECT ID FROM Save_RaceControl LIMIT 1").fetchone()
        rc_id = int(rc_exists["ID"]) if rc_exists else 0
        if not rc_exists:
            self.conn.execute(
                """
                INSERT INTO Save_RaceControl
                (ID, SafetyCarReleasedSimTime, AdditionalSessionTime, RedFlagTimeToSkip, VscEnding, VscEndSimTime, SafetyCarUnlappingStartLap)
                VALUES (?, ?, 0.0, 0.0, 0, 0.0, 0)
                """,
                (rc_id, sim_time),
            )

        msg = ""
        if action == "red_flag":
            new_flags = base_flags | EVENT_FLAGS["RedFlag"]
            self.conn.execute(
                "UPDATE Save_RaceSimManager SET RaceEventFlags = ?, SafetyCarState = 0",
                (new_flags,),
            )
            self.conn.execute(
                "UPDATE Save_RaceControl SET RedFlagTimeToSkip = ?, VscEnding = 0, VscEndSimTime = 0.0 WHERE ID = ?",
                (float(red_flag_skip_sec), rc_id),
            )
            self.conn.execute(
                """
                INSERT OR REPLACE INTO Save_RaceControl_Incidents
                (CarID, ImpactSpeed, StartSimTime, RecoveryStartSimTime, RecoveryDuration,
                 TrackCleanupDuration, MarshalCheckpointIndex, Location, Severity, State, Response)
                VALUES (?, 55.0, ?, ?, ?, ?, 0, 1, 4, 1, 8)
                """,
                (car_index, sim_time, sim_time + 2.0, max(60.0, duration_sec), max(90.0, duration_sec + 30.0)),
            )
            self.conn.execute(
                "UPDATE Save_CarAI_Race SET RedFlagActive = 1, SafetyCarActive = 0, VirtualSafetyCarActive = 0"
            )
            msg = "已触发红旗 (MajorRedFlag)！保存并载入该中途存档后生效。"

        elif action == "safety_car":
            if sc_immediate:
                new_flags = base_flags | EVENT_FLAGS["SafetyCarOnTrack"] | EVENT_FLAGS["SafetyCarOut"]
                sc_state = 2  # GatheringLeader
            else:
                new_flags = base_flags | EVENT_FLAGS["SafetyCarRequested"]
                sc_state = 1  # WaitingInPits
            self.conn.execute(
                "UPDATE Save_RaceSimManager SET RaceEventFlags = ?, SafetyCarState = ?",
                (new_flags, sc_state),
            )
            self.conn.execute(
                "UPDATE Save_RaceControl SET SafetyCarReleasedSimTime = ?, VscEnding = 0, VscEndSimTime = 0.0, RedFlagTimeToSkip = 0.0 WHERE ID = ?",
                (sim_time, rc_id),
            )
            self.conn.execute(
                """
                INSERT OR REPLACE INTO Save_RaceControl_Incidents
                (CarID, ImpactSpeed, StartSimTime, RecoveryStartSimTime, RecoveryDuration,
                 TrackCleanupDuration, MarshalCheckpointIndex, Location, Severity, State, Response)
                VALUES (?, 42.0, ?, ?, ?, ?, 0, 1, 4, 1, 6)
                """,
                (car_index, sim_time, sim_time + 3.0, max(60.0, duration_sec), max(90.0, duration_sec + 30.0)),
            )
            self.conn.execute(
                "UPDATE Save_CarAI_Race SET SafetyCarActive = 1, VirtualSafetyCarActive = 0, RedFlagActive = 0"
            )
            msg = f"已召唤安全车 ({'赛道领跑模式' if sc_immediate else '维修区出动模式'})！"

        elif action == "vsc":
            new_flags = base_flags | EVENT_FLAGS["VirtualSafetyCar"]
            vsc_end = sim_time + max(30.0, float(duration_sec))
            self.conn.execute(
                "UPDATE Save_RaceSimManager SET RaceEventFlags = ?, SafetyCarState = 0",
                (new_flags,),
            )
            self.conn.execute(
                "UPDATE Save_RaceControl SET VscEnding = 0, VscEndSimTime = ?, RedFlagTimeToSkip = 0.0 WHERE ID = ?",
                (vsc_end, rc_id),
            )
            self.conn.execute(
                """
                INSERT OR REPLACE INTO Save_RaceControl_Incidents
                (CarID, ImpactSpeed, StartSimTime, RecoveryStartSimTime, RecoveryDuration,
                 TrackCleanupDuration, MarshalCheckpointIndex, Location, Severity, State, Response)
                VALUES (?, 25.0, ?, ?, ?, ?, 0, 2, 3, 1, 4)
                """,
                (car_index, sim_time, sim_time + 2.0, max(30.0, duration_sec), max(45.0, duration_sec)),
            )
            self.conn.execute(
                "UPDATE Save_CarAI_Race SET VirtualSafetyCarActive = 1, SafetyCarActive = 0, RedFlagActive = 0"
            )
            msg = f"已召唤虚拟安全车 (VSC，预计持续 {int(duration_sec)} 秒)！"

        elif action == "double_yellow":
            new_flags = base_flags | EVENT_FLAGS["DoubleYellowFlag"]
            self.conn.execute(
                "UPDATE Save_RaceSimManager SET RaceEventFlags = ?, SafetyCarState = 0",
                (new_flags,),
            )
            self.conn.execute(
                """
                INSERT OR REPLACE INTO Save_RaceControl_Incidents
                (CarID, ImpactSpeed, StartSimTime, RecoveryStartSimTime, RecoveryDuration,
                 TrackCleanupDuration, MarshalCheckpointIndex, Location, Severity, State, Response)
                VALUES (?, 18.0, ?, ?, 35.0, 45.0, 0, 2, 2, 1, 2)
                """,
                (car_index, sim_time, sim_time + 2.0),
            )
            msg = "已出示双黄旗 (Double Yellow)！"

        elif action == "green_flag":
            self.conn.execute(
                "UPDATE Save_RaceSimManager SET RaceEventFlags = ?, SafetyCarState = 0",
                (base_flags,),
            )
            self.conn.execute(
                "UPDATE Save_RaceControl SET VscEnding = 0, VscEndSimTime = 0.0, RedFlagTimeToSkip = 0.0 WHERE ID = ?",
                (rc_id,),
            )
            self.conn.execute("DELETE FROM Save_RaceControl_Incidents")
            self.conn.execute(
                "UPDATE Save_CarAI_Race SET RedFlagActive = 0, SafetyCarActive = 0, VirtualSafetyCarActive = 0"
            )
            msg = "已清除所有红旗/安全车/黄旗状态，恢复绿旗比赛！"

        elif action == "end_safety_car_this_lap":
            self.conn.execute("UPDATE Save_RaceSimManager SET SafetyCarState = 6")  # ReadyToEnd
            self.conn.execute("DELETE FROM Save_RaceControl_Incidents")
            msg = "已指令安全车本圈结束 (ReadyToEnd)！"
        else:
            raise ValueError(f"未知的赛会控制指令: {action}")

        self._mark_dirty()
        return {"ok": True, "message": msg}

    # ------------------------------------------------------------------
    # Mid-Session Car Control: Crash, Mechanical Fault, Fuel, Tyre, ERS, Damage
    # ------------------------------------------------------------------
    def force_driver_incident(
        self,
        car_index: int,
        incident_type: int = 5,
        add_damage: bool = False,
        immediate_dnf: bool = False,
        trigger_sc_or_rf: str = "none",
    ) -> Dict[str, Any]:
        """Make a driver crash / spin / lockup / run wide / collide, optionally with damage or SC/RF."""
        sim_time = self._ensure_mid_session()
        car_row = self.conn.execute(
            "SELECT CarIndex FROM Save_RaceSimCars WHERE CarIndex = ?", (car_index,)
        ).fetchone()
        if not car_row:
            raise ValueError(f"未在比赛中找到车辆 CarIndex={car_index}。")

        # Find upcoming track node so the incident triggers right away on resume
        simp = self.conn.execute(
            "SELECT NextTrackNode FROM Save_SimpleSimCars WHERE CarIndex = ?", (car_index,)
        ).fetchone()
        node_id = int(simp["NextTrackNode"]) if simp else 0

        inc_exists = self.conn.execute(
            "SELECT CarIndex FROM Save_RaceSimCars_Incident WHERE CarIndex = ?", (car_index,)
        ).fetchone()
        if inc_exists:
            self.conn.execute(
                """
                UPDATE Save_RaceSimCars_Incident
                SET WantedRacingIncident = ?, ActiveRacingIncident = 0, RacingIncidentNodeID = ?,
                    IncidentStartTime = ?, RecoveryState = 0, HasLeftTrack = 0
                WHERE CarIndex = ?
                """,
                (int(incident_type), node_id, sim_time, car_index),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO Save_RaceSimCars_Incident
                (CarIndex, WantedRacingIncident, ActiveRacingIncident, RacingIncidentNodeID,
                 IncidentStartDirectionWS_X, IncidentStartDirectionWS_Y, IncidentStartDirectionWS_Z,
                 RecoveryTargetPosition_X, RecoveryTargetPosition_Y, RecoveryTargetPosition_Z,
                 IncidentStartTime, ImpactSpeed, RecoveryState, RecoveryStateSimTime, HasLeftTrack)
                VALUES (?, ?, 0, ?, 0, 0, 0, 0, 0, 0, ?, 0, 0, 0, 0)
                """,
                (car_index, int(incident_type), node_id, sim_time),
            )

        if add_damage:
            self.conn.execute(
                """
                UPDATE Save_RaceSimCars_Parts
                SET FrontWingDamageLevel = 3, SuspensionDamageLevel = 3, BodyDamageLevel = 2,
                    SidePodsDamageLevel = 2, FloorDamageLevel = 2
                WHERE CarIndex = ?
                """,
                (car_index,),
            )

        if immediate_dnf:
            self.conn.execute(
                "UPDATE Save_RaceSimCars SET RaceCompleteState = 3, RaceCompleteStateChangeSimTime = ? WHERE CarIndex = ?",
                (sim_time, car_index),
            )

        extra_msg = ""
        if trigger_sc_or_rf in ("safety_car", "red_flag", "vsc"):
            self.trigger_race_control(trigger_sc_or_rf, car_index=car_index)
            extra_msg = f" 并联动触发 {trigger_sc_or_rf}"

        self._mark_dirty()
        inc_zh = RACING_INCIDENT.get(int(incident_type), ("", f"Incident #{incident_type}"))[1]
        drv = self._car_driver_map().get(car_index, {}).get("name", f"Car #{car_index}")
        return {"ok": True, "message": f"已为 {drv} 设置事故：{inc_zh}{extra_msg}！"}

    def inject_mechanical_fault(self, car_index: int, fault_type: int) -> Dict[str, Any]:
        """Inject a mechanical fault (Engine/ERS/Gearbox failure) into a car."""
        sim_time = self._ensure_mid_session()
        if fault_type not in MECHANICAL_FAULTS:
            raise ValueError(f"无效的机械故障编号: {fault_type}")
        fault_en, fault_zh = MECHANICAL_FAULTS[fault_type]
        self.conn.execute(
            """
            INSERT INTO Save_RaceSimCar_MechancialIssues
            (CarIndex, FaultType, FaultName, FaultDevelopedTime, NextEscalationCheckTime, NextDeescalationCheckTime)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (car_index, int(fault_type), fault_en, sim_time, sim_time + 5.0, sim_time + 99999.0),
        )
        self._mark_dirty()
        drv = self._car_driver_map().get(car_index, {}).get("name", f"Car #{car_index}")
        return {"ok": True, "message": f"已为 {drv} 注入机械故障：{fault_zh}！"}

    def clear_car_issues(self, car_index: int) -> Dict[str, Any]:
        """Clear pending incidents, mechanical faults, aero damage, and revive DNF if needed."""
        self._ensure_mid_session()
        self.conn.execute(
            """
            UPDATE Save_RaceSimCars_Incident
            SET WantedRacingIncident = 0, ActiveRacingIncident = 0, RecoveryState = 0, HasLeftTrack = 0
            WHERE CarIndex = ?
            """,
            (car_index,),
        )
        self.conn.execute(
            """
            UPDATE Save_RaceSimCars_Parts
            SET BodyDamageLevel = 0, FrontWingDamageLevel = 0, RearWingDamageLevel = 0,
                SidePodsDamageLevel = 0, FloorDamageLevel = 0, SuspensionDamageLevel = 0
            WHERE CarIndex = ?
            """,
            (car_index,),
        )
        self.conn.execute("DELETE FROM Save_RaceSimCar_MechancialIssues WHERE CarIndex = ?", (car_index,))
        self.conn.execute(
            "UPDATE Save_RaceSimCars SET Active = 1, RaceCompleteState = 0 WHERE CarIndex = ? AND RaceCompleteState = 3",
            (car_index,),
        )
        self._mark_dirty()
        drv = self._car_driver_map().get(car_index, {}).get("name", f"Car #{car_index}")
        return {"ok": True, "message": f"已清除 {drv} 的事故、故障和车损！"}

    def update_car_telemetry(self, car_index: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Edit Fuel, 4-wheel Tyre Condition %, Tyre Temp, ERS %, Aero Damage, and Time Penalty."""
        self._ensure_mid_session()
        tyre_scale = self._detect_tyre_condition_scale()
        alloc_mode, alloc_scale = self._detect_tyre_alloc_mode()
        ers_scale = self._detect_ers_scale()

        if "fuel" in payload and payload["fuel"] is not None:
            fuel_kg = max(0.0, min(115.0, float(payload["fuel"])))
            self.conn.execute("UPDATE Save_RaceSimCars SET Fuel = ? WHERE CarIndex = ?", (fuel_kg, car_index))

        if "race_position" in payload and payload["race_position"] is not None:
            self.conn.execute(
                "UPDATE Save_RaceSimCars SET RacePosition = ? WHERE CarIndex = ?",
                (max(1, int(payload["race_position"])), car_index),
            )

        if "tyre_pct" in payload and payload["tyre_pct"] is not None:
            pct = max(0.0, min(100.0, float(payload["tyre_pct"])))
            cond_val = (pct / 100.0) * tyre_scale
            self.conn.execute(
                """
                UPDATE Save_RaceSimCars_Parts
                SET Tyre1Condition = ?, Tyre2Condition = ?, Tyre3Condition = ?, Tyre4Condition = ?
                WHERE CarIndex = ?
                """,
                (cond_val, cond_val, cond_val, cond_val, car_index),
            )
            # Sync active tyre set in Save_CarTyreAllocation as well
            car_row = self.conn.execute(
                "SELECT CurrentActiveTyreID FROM Save_RaceSimCars WHERE CarIndex = ?", (car_index,)
            ).fetchone()
            if car_row:
                tset = int(car_row["CurrentActiveTyreID"])
                alloc_val = (pct / 100.0) * alloc_scale if alloc_mode == "remaining" else ((100.0 - pct) / 100.0) * alloc_scale
                self.conn.execute(
                    """
                    UPDATE Save_CarTyreAllocation
                    SET FrontLeftWear = ?, FrontRightWear = ?, BackLeftWear = ?, BackRightWear = ?
                    WHERE CarID = ? AND TyreSetID = ?
                    """,
                    (alloc_val, alloc_val, alloc_val, alloc_val, car_index, tset),
                )

        # Support individual 4-tyre override if provided
        for idx, key in enumerate(("tyre_fl", "tyre_fr", "tyre_rl", "tyre_rr"), start=1):
            if key in payload and payload[key] is not None:
                pct = max(0.0, min(100.0, float(payload[key])))
                cond_val = (pct / 100.0) * tyre_scale
                self.conn.execute(
                    f"UPDATE Save_RaceSimCars_Parts SET Tyre{idx}Condition = ? WHERE CarIndex = ?",
                    (cond_val, car_index),
                )

        if "tyre_temp" in payload and payload["tyre_temp"] is not None:
            temp = max(20.0, min(180.0, float(payload["tyre_temp"])))
            self.conn.execute(
                """
                UPDATE Save_RaceSimCars_Parts
                SET Tyre1SurfaceTemperature = ?, Tyre1CarcassTemperature = ?,
                    Tyre2SurfaceTemperature = ?, Tyre2CarcassTemperature = ?,
                    Tyre3SurfaceTemperature = ?, Tyre3CarcassTemperature = ?,
                    Tyre4SurfaceTemperature = ?, Tyre4CarcassTemperature = ?
                WHERE CarIndex = ?
                """,
                (temp, temp, temp, temp, temp, temp, temp, temp, car_index),
            )

        if "ers_pct" in payload and payload["ers_pct"] is not None:
            ers_pct = max(0.0, min(100.0, float(payload["ers_pct"])))
            ers_val = (ers_pct / 100.0) * ers_scale
            self.conn.execute(
                "UPDATE Save_RaceSimCars_Misc SET ErsBatteryCharge = ? WHERE CarIndex = ?",
                (ers_val, car_index),
            )

        if "damage" in payload and isinstance(payload["damage"], dict):
            col_map = {
                "body": "BodyDamageLevel",
                "front_wing": "FrontWingDamageLevel",
                "rear_wing": "RearWingDamageLevel",
                "sidepods": "SidePodsDamageLevel",
                "floor": "FloorDamageLevel",
                "suspension": "SuspensionDamageLevel",
            }
            for k, col in col_map.items():
                if k in payload["damage"] and payload["damage"][k] is not None:
                    lvl = max(0, min(3, int(payload["damage"][k])))
                    self.conn.execute(
                        f"UPDATE Save_RaceSimCars_Parts SET {col} = ? WHERE CarIndex = ?",
                        (lvl, car_index),
                    )

        if "time_penalty" in payload and payload["time_penalty"] is not None:
            pen = max(0.0, float(payload["time_penalty"]))
            self.conn.execute(
                "UPDATE Save_RaceSimCars_Strategy SET TimePenalty1 = ?, TimePenalty2 = 0, TimePenalty3 = 0, TimePenalty4 = 0 WHERE CarIndex = ?",
                (pen, car_index),
            )

        self._mark_dirty()
        drv = self._car_driver_map().get(car_index, {}).get("name", f"Car #{car_index}")
        return {"ok": True, "message": f"已更新 {drv} 的实时车辆数据！"}

    def apply_race_batch_preset(self, preset: str) -> Dict[str, Any]:
        """One-click batch presets during a mid-session race."""
        self._ensure_mid_session()
        drivers = self.get_active_f1_drivers()
        player_cars = [d["car_index"] for d in drivers if d["is_player"]]
        ai_cars = [d["car_index"] for d in drivers if not d["is_player"]]

        if preset == "player_god_mode":
            for ci in player_cars:
                self.update_car_telemetry(ci, {
                    "fuel": 110.0,
                    "tyre_pct": 100.0,
                    "tyre_temp": 95.0,
                    "ers_pct": 100.0,
                    "time_penalty": 0.0,
                    "damage": {"body": 0, "front_wing": 0, "rear_wing": 0, "sidepods": 0, "floor": 0, "suspension": 0},
                })
                self.clear_car_issues(ci)
            msg = "本队双车已满油(110kg) + 100%新胎(95°C最佳温度) + 100% ERS + 零损伤 + 清除罚时！"

        elif preset == "ai_empty_fuel":
            for ci in ai_cars:
                self.update_car_telemetry(ci, {"fuel": 0.5})
            msg = f"已将全部 {len(ai_cars)} 辆对手赛车油量降至 0.5 kg！"

        elif preset == "ai_worn_tyres":
            for ci in ai_cars:
                self.update_car_telemetry(ci, {"tyre_pct": 5.0, "tyre_temp": 135.0})
            msg = f"已将全部 {len(ai_cars)} 辆对手赛车轮胎磨损至 5% (高温濒临爆胎)！"

        elif preset == "all_fresh_tyres":
            for d in drivers:
                self.update_car_telemetry(d["car_index"], {"tyre_pct": 100.0, "tyre_temp": 95.0})
            msg = "已将全场所有车手轮胎恢复至 100% 最佳状态！"

        elif preset == "restore_all_tyre_sets":
            alloc_mode, alloc_scale = self._detect_tyre_alloc_mode()
            fresh = alloc_scale if alloc_mode == "remaining" else 0.0
            self.conn.execute(
                "UPDATE Save_CarTyreAllocation SET FrontLeftWear = ?, FrontRightWear = ?, BackLeftWear = ?, BackRightWear = ?",
                (fresh, fresh, fresh, fresh),
            )
            self._mark_dirty()
            msg = "已将本周末轮胎库存 (Save_CarTyreAllocation) 全部恢复为 100% 全新！"

        elif preset == "chaos_crash_sc":
            # Crash top 2 AI cars currently running and summon Safety Car
            top_ai = self.conn.execute(
                "SELECT CarIndex FROM Save_RaceSimCars WHERE RaceCompleteState = 0 ORDER BY RacePosition ASC"
            ).fetchall()
            targets = [int(r["CarIndex"]) for r in top_ai if int(r["CarIndex"]) in ai_cars][:2]
            if not targets:
                raise ValueError("没有可触发事故的对手赛车。")
            for ci in targets:
                self.force_driver_incident(ci, incident_type=5, add_damage=True)
            self.trigger_race_control("safety_car", car_index=targets[0])
            names = [self._car_driver_map().get(c, {}).get("name", f"#{c}") for c in targets]
            msg = f"大混乱模式已触发：{', '.join(names)} 强制撞车 + 安全车出动！"
        else:
            raise ValueError(f"未知的批量预设: {preset}")

        return {"ok": True, "message": msg}

    def update_live_weather(self, weather_state: int, rain: float, water_on_track: float, track_temp: float, ambient_temp: float) -> Dict[str, Any]:
        """Update Save_WeatherHistory for mid-session saves."""
        self._ensure_mid_session()
        cnt = self.conn.execute("SELECT COUNT(*) FROM Save_WeatherHistory").fetchone()[0]
        if cnt > 0:
            self.conn.execute(
                """
                UPDATE Save_WeatherHistory
                SET WeatherState = ?, Rain = ?, WaterOnTrack = ?, TrackTemperature = ?, AmbientTemperature = ?
                """,
                (int(weather_state), float(rain), float(water_on_track), float(track_temp), float(ambient_temp)),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO Save_WeatherHistory
                (Time, Rain, WaterOnTrack, AmbientTemperature, TrackTemperature, WeatherState, TimeUntilTrackDry, RubberOnTrack)
                VALUES (0, ?, ?, ?, ?, ?, 0.0, 0.5)
                """,
                (float(rain), float(water_on_track), float(ambient_temp), float(track_temp), int(weather_state)),
            )
        self._mark_dirty()
        w_zh = WEATHER_STATES.get(int(weather_state), ("", str(weather_state), 0))[1]
        return {"ok": True, "message": f"已将实时比赛天气修改为：{w_zh} (积水 {water_on_track} mm，赛道 {track_temp}°C)！"}

    def update_presession_config(self, config_team_id: int, config_loadout_id: int, fuel_load: Optional[float] = None, confidence_pct: Optional[float] = None, tyre_type: Optional[int] = None) -> Dict[str, Any]:
        """Update Save_CarConfig (works before session starts as well as during weekend)."""
        if fuel_load is not None:
            self.conn.execute(
                "UPDATE Save_CarConfig SET SessionSetupFuelLoad = ? WHERE TeamID = ? AND LoadoutID = ?",
                (max(1.0, min(115.0, float(fuel_load))), int(config_team_id), int(config_loadout_id)),
            )
        if confidence_pct is not None:
            self.conn.execute(
                "UPDATE Save_CarConfig SET DriverConfidence = ? WHERE TeamID = ? AND LoadoutID = ?",
                (max(0.0, min(1.0, float(confidence_pct) / 100.0)), int(config_team_id), int(config_loadout_id)),
            )
        if tyre_type is not None:
            self.conn.execute(
                "UPDATE Save_CarConfig SET SessionSetupTyreType = ? WHERE TeamID = ? AND LoadoutID = ?",
                (int(tyre_type), int(config_team_id), int(config_loadout_id)),
            )
        self._mark_dirty()
        return {"ok": True, "message": "已更新赛前赛车配置 (油量/信心/胎型)！"}

    # ------------------------------------------------------------------
    # Qualifying Results, Mid-Qualifying Laps, and Grid Penalties
    # ------------------------------------------------------------------
    def get_qualifying_meta(self) -> Dict[str, Any]:
        """Return available seasons, races with qualifying data, and mid-qualifying laps if present."""
        seasons = [
            int(r[0])
            for r in self.conn.execute("SELECT DISTINCT SeasonID FROM Races ORDER BY SeasonID DESC")
        ]
        cur_season = int(self.conn.execute("SELECT CurrentSeason FROM Player_State LIMIT 1").fetchone()[0])

        races = []
        for r in self.conn.execute(
            """
            SELECT r.RaceID, r.SeasonID, r.Day, r.State, r.WeekendType, t.Name AS TrackName,
                   (SELECT COUNT(*) FROM Races_QualifyingResults q WHERE q.RaceID = r.RaceID AND q.RaceFormula = 1) AS QCount
            FROM Races r
            JOIN Races_Tracks t ON r.TrackID = t.TrackID
            ORDER BY r.SeasonID DESC, r.Day ASC
            """
        ):
            tname = r["TrackName"]
            races.append({
                "race_id": int(r["RaceID"]),
                "season_id": int(r["SeasonID"]),
                "state": int(r["State"]),
                "weekend_type": int(r["WeekendType"]),
                "track_name": TRACK_NAMES_ZH.get(tname, tname),
                "has_quali_results": int(r["QCount"]) > 0,
            })

        # Grid penalties
        teams = {t["team_id"]: t for t in self.get_f1_teams()}
        drivers = self.get_active_f1_drivers()
        by_team_car = {(d["team_id"], d["parts_loadout_id"]): d for d in drivers}
        penalties = []
        for r in self.conn.execute("SELECT * FROM Races_GridPenalties ORDER BY PenaltyID DESC"):
            tid = int(r["TeamID"])
            cid = int(r["CarID"])
            drv = by_team_car.get((tid, cid)) or by_team_car.get((tid, cid + 1))
            reason = int(r["ReasonForPenalty"])
            penalties.append({
                "penalty_id": int(r["PenaltyID"]),
                "team_id": tid,
                "team_name": teams.get(tid, {}).get("name", f"Team {tid}"),
                "car_id": cid,
                "driver_name": drv["name"] if drv else f"Car #{cid}",
                "reason": reason,
                "reason_zh": PENALTY_TYPES_ZH.get(reason, f"Penalty #{reason}"),
                "served": bool(r["Served"]),
                "pit_lane_start": bool(r["PitLaneStart"]),
                "serve_in_race": bool(r["ServeInRace"]),
                "serve_in_sprint": bool(r["ServeInSprint"]),
            })

        # Mid-session live timing laps (if saved during Q1/Q2/Q3/Practice)
        mid_laps = self.get_mid_session_best_laps()

        return {
            "current_season": cur_season,
            "seasons": seasons,
            "races": races,
            "grid_penalties": penalties,
            "penalty_types": [{"value": k, "label": v} for k, v in PENALTY_TYPES_ZH.items()],
            "mid_session_laps": mid_laps,
            "drivers": drivers,
        }

    def get_qualifying_results(self, race_id: int, stage: int = 3, sprint_shootout: int = 0) -> Dict[str, Any]:
        """Fetch Races_QualifyingResults for a given RaceID, QualifyingStage (1/2/3), and SprintShootout (0/1)."""
        teams = {t["team_id"]: t for t in self.get_f1_teams()}
        rows = self.conn.execute(
            """
            SELECT q.SeasonID, q.RaceID, q.QualifyingStage, q.SprintShootout, q.FinishingPos,
                   q.DriverID, q.TeamID, q.FastestLap, q.DNF, q.LapCount, q.GridPenalty, q.ChampionshipPoints,
                   b.FirstName, b.LastName, d.DriverCode
            FROM Races_QualifyingResults q
            LEFT JOIN Staff_BasicData b ON q.DriverID = b.StaffID
            LEFT JOIN Staff_DriverData d ON q.DriverID = d.StaffID
            WHERE q.RaceID = ? AND q.QualifyingStage = ? AND q.SprintShootout = ? AND q.RaceFormula = 1
            ORDER BY q.FinishingPos ASC
            """,
            (int(race_id), int(stage), int(sprint_shootout)),
        ).fetchall()

        # Also inspect which stages exist for this race
        stage_counts = {}
        for sr in self.conn.execute(
            "SELECT QualifyingStage, COUNT(*) AS cnt FROM Races_QualifyingResults WHERE RaceID = ? AND SprintShootout = ? AND RaceFormula = 1 GROUP BY QualifyingStage",
            (int(race_id), int(sprint_shootout)),
        ):
            stage_counts[int(sr["QualifyingStage"])] = int(sr["cnt"])

        entries = []
        for r in rows:
            tid = int(r["TeamID"])
            tinfo = teams.get(tid, {"name": f"Team {tid}", "short": f"T{tid}", "color": "#888888", "is_player": False})
            fn = clean_loc_text(r["FirstName"])
            ln = clean_loc_text(r["LastName"])
            entries.append({
                "season_id": int(r["SeasonID"]),
                "race_id": int(r["RaceID"]),
                "stage": int(r["QualifyingStage"]),
                "sprint_shootout": int(r["SprintShootout"]),
                "finishing_pos": int(r["FinishingPos"]),
                "driver_id": int(r["DriverID"]),
                "driver_name": f"{fn} {ln}".strip() or f"Driver #{r['DriverID']}",
                "driver_code": clean_loc_text(r["DriverCode"]) or "DRV",
                "team_id": tid,
                "team_name": tinfo["name"],
                "team_short": tinfo["short"],
                "team_color": tinfo["color"],
                "is_player": tinfo.get("is_player", False),
                "fastest_lap": round(float(r["FastestLap"] or 0.0), 3),
                "fastest_lap_str": format_lap_time(float(r["FastestLap"] or 0.0)),
                "dnf": int(r["DNF"] or 0),
                "lap_count": int(r["LapCount"] or 0),
                "grid_penalty": int(r["GridPenalty"] or 0),
                "championship_points": int(r["ChampionshipPoints"] or 0),
            })

        return {
            "race_id": int(race_id),
            "stage": int(stage),
            "sprint_shootout": int(sprint_shootout),
            "stage_counts": stage_counts,
            "entries": entries,
        }

    def save_qualifying_results(self, race_id: int, stage: int, sprint_shootout: int, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Rewrite Races_QualifyingResults for (race_id, stage, sprint_shootout) in the exact new order."""
        if not entries:
            raise ValueError("排位成绩列表不能为空。")

        race_row = self.conn.execute("SELECT SeasonID FROM Races WHERE RaceID = ?", (int(race_id),)).fetchone()
        if not race_row:
            raise ValueError(f"未找到 RaceID={race_id}。")
        season_id = int(race_row["SeasonID"])

        # Delete stage rows and re-insert cleanly with sequential FinishingPos 1..N (avoids PK conflicts)
        self.conn.execute(
            """
            DELETE FROM Races_QualifyingResults
            WHERE SeasonID = ? AND RaceID = ? AND QualifyingStage = ? AND SprintShootout = ? AND RaceFormula = 1
            """,
            (season_id, int(race_id), int(stage), int(sprint_shootout)),
        )

        for idx, e in enumerate(entries, start=1):
            lap_sec = parse_lap_time(e.get("fastest_lap_str") if "fastest_lap_str" in e and e.get("fastest_lap_str") else e.get("fastest_lap", 0.0))
            self.conn.execute(
                """
                INSERT INTO Races_QualifyingResults
                (SeasonID, RaceID, QualifyingStage, SprintShootout, FinishingPos,
                 DriverID, TeamID, FastestLap, DNF, LapCount, GridPenalty, RaceFormula, ChampionshipPoints)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    season_id,
                    int(race_id),
                    int(stage),
                    int(sprint_shootout),
                    idx,
                    int(e["driver_id"]),
                    int(e["team_id"]),
                    lap_sec,
                    int(e.get("dnf", 0)),
                    int(e.get("lap_count", 5)),
                    int(e.get("grid_penalty", 0)),
                    int(e.get("championship_points", 1 if idx == 1 else 0)),
                ),
            )

        self._mark_dirty()
        label = ("SQ" if int(sprint_shootout) else "Q") + str(stage)
        return {"ok": True, "message": f"已保存 {label} 排位成绩（共 {len(entries)} 名车手）！"}

    def promote_driver_to_pole(self, race_id: int, driver_id: int, sprint_shootout: int = 0) -> Dict[str, Any]:
        """One-click: put a driver at P1 across all existing stages (Q1, Q2, Q3) for this race."""
        drivers = {d["staff_id"]: d for d in self.get_active_f1_drivers()}
        drv = drivers.get(int(driver_id))
        if not drv:
            raise ValueError(f"未找到车手 StaffID={driver_id}。")

        updated_stages = []
        for st in (1, 2, 3):
            data = self.get_qualifying_results(race_id, st, sprint_shootout)
            entries = data["entries"]
            if not entries:
                continue
            # Remove driver if already in stage, else drop last entry so stage size stays intact
            existing = [e for e in entries if e["driver_id"] == int(driver_id)]
            others = [e for e in entries if e["driver_id"] != int(driver_id)]
            best_lap = min((e["fastest_lap"] for e in entries if e["fastest_lap"] > 10.0), default=90.0)
            pole_lap = round(max(10.0, best_lap - 0.350), 3)
            if existing:
                pole_entry = dict(existing[0])
                pole_entry["fastest_lap"] = pole_lap
                pole_entry["fastest_lap_str"] = format_lap_time(pole_lap)
                pole_entry["dnf"] = 0
                pole_entry["grid_penalty"] = 0
                new_list = [pole_entry] + others
            else:
                pole_entry = {
                    "driver_id": drv["staff_id"],
                    "team_id": drv["team_id"],
                    "fastest_lap": pole_lap,
                    "fastest_lap_str": format_lap_time(pole_lap),
                    "dnf": 0,
                    "lap_count": 5,
                    "grid_penalty": 0,
                    "championship_points": 1,
                }
                new_list = [pole_entry] + others[: max(0, len(entries) - 1)]
            self.save_qualifying_results(race_id, st, sprint_shootout, new_list)
            updated_stages.append(("SQ" if sprint_shootout else "Q") + str(st))

        if not updated_stages:
            raise ValueError("该分站尚无排位成绩记录。请先进入或完成该站排位赛后再修改。")
        return {"ok": True, "message": f"已将 {drv['name']} 设为杆位 P1（同步更新 {', '.join(updated_stages)}）！"}

    def get_mid_session_best_laps(self) -> List[Dict[str, Any]]:
        """Read best completed lap times from Save_TimingManager_Laps (for mid-qualifying edits)."""
        if not self._table_exists("Save_TimingManager_Laps"):
            return []
        rows = self.conn.execute(
            """
            SELECT CarIndex, MIN(LapTimeMS) AS BestLapMS, COUNT(*) AS LapCount, MAX(Lap) AS LastLap
            FROM Save_TimingManager_Laps
            WHERE LapTimeMS > 0
            GROUP BY CarIndex
            ORDER BY BestLapMS ASC
            """
        ).fetchall()
        dmap = self._car_driver_map()
        out = []
        for idx, r in enumerate(rows, start=1):
            ci = int(r["CarIndex"])
            drv = dmap.get(ci, {"name": f"Car #{ci}", "code": f"C{ci}", "team_name": "", "team_color": "#888"})
            ms = int(r["BestLapMS"])
            out.append({
                "pos": idx,
                "car_index": ci,
                "driver_name": drv["name"],
                "driver_code": drv["code"],
                "team_name": drv["team_name"],
                "team_color": drv["team_color"],
                "best_lap_ms": ms,
                "best_lap_str": format_lap_time(ms / 1000.0),
                "lap_count": int(r["LapCount"]),
            })
        return out

    def update_mid_session_best_lap(self, car_index: int, lap_time_str: str) -> Dict[str, Any]:
        """Update a car's best lap time in Save_TimingManager_Laps during a mid-qualifying save."""
        sec = parse_lap_time(lap_time_str)
        if sec <= 10.0:
            raise ValueError("圈速格式无效，请输入如 1:28.500 或 88.500。")
        ms = int(round(sec * 1000))
        row = self.conn.execute(
            "SELECT Lap FROM Save_TimingManager_Laps WHERE CarIndex = ? AND LapTimeMS > 0 ORDER BY LapTimeMS ASC LIMIT 1",
            (int(car_index),),
        ).fetchone()
        if row:
            self.conn.execute(
                "UPDATE Save_TimingManager_Laps SET LapTimeMS = ? WHERE CarIndex = ? AND Lap = ?",
                (ms, int(car_index), int(row["Lap"])),
            )
        else:
            self.conn.execute(
                "INSERT OR REPLACE INTO Save_TimingManager_Laps (CarIndex, Lap, LapTimeMS, RaceTime, LapState) VALUES (?, 1, ?, ?, 1)",
                (int(car_index), ms, sec),
            )
        self._mark_dirty()
        return {"ok": True, "message": f"已修改 Car #{car_index} 实时排位最快圈速为 {format_lap_time(sec)}！"}

    def add_grid_penalty(self, team_id: int, car_id: int, reason: int, pit_lane_start: bool = False, serve_in_sprint: bool = False) -> Dict[str, Any]:
        self.conn.execute(
            """
            INSERT INTO Races_GridPenalties
            (TeamID, CarID, ReasonForPenalty, SessionReceived, Served, PitLaneStart, ServeInRace, ServeInSprint)
            VALUES (?, ?, ?, 6, 0, ?, ?, ?)
            """,
            (int(team_id), int(car_id), int(reason), 1 if pit_lane_start else 0, 0 if serve_in_sprint else 1, 1 if serve_in_sprint else 0),
        )
        self._mark_dirty()
        return {"ok": True, "message": "已添加发车罚退/维修区起步惩罚！"}

    def delete_grid_penalty(self, penalty_id: Optional[int] = None) -> Dict[str, Any]:
        if penalty_id is None:
            self.conn.execute("DELETE FROM Races_GridPenalties")
            msg = "已清空全部未执行的发车罚退！"
        else:
            self.conn.execute("DELETE FROM Races_GridPenalties WHERE PenaltyID = ?", (int(penalty_id),))
            msg = f"已移除罚退记录 #{penalty_id}！"
        self._mark_dirty()
        return {"ok": True, "message": msg}

    # ------------------------------------------------------------------
    # Career & Extras: Finance, Driver Stats & Cloning, Parts Repair, Calendar
    # ------------------------------------------------------------------
    DRIVER_PRESETS: Dict[str, Dict[str, Any]] = {
        "2026_rookie_star": {
            "zh": "2026 主力新星 (~86)",
            "en": "2026 Star Seat (~86 OVR)",
            "stats": {2: 86, 3: 85, 4: 89, 5: 84, 6: 85, 7: 83, 8: 87, 9: 88, 10: 85},
            "improvability": 95,
            "aggression": 58,
            "marketability": 82,
            "has_super_license": 1,
        },
        "2026_wdc_contender": {
            "zh": "2026 争冠顶级 (~91)",
            "en": "2026 Title Contender (~91 OVR)",
            "stats": {2: 92, 3: 91, 4: 92, 5: 90, 6: 90, 7: 89, 8: 91, 9: 93, 10: 89},
            "improvability": 95,
            "aggression": 62,
            "marketability": 90,
            "has_super_license": 1,
        },
        "legend_99": {
            "zh": "传奇全满 99",
            "en": "Legend All 99",
            "stats": {sid: 99 for sid in range(2, 11)},
            "improvability": 100,
            "aggression": 65,
            "marketability": 99,
            "has_super_license": 1,
            "mentality_opinion": 0,
        },
    }

    _MENTALITY_SCORE_BY_OPINION = {0: 96, 1: 78, 2: 50, 3: 22, 4: 5}

    def _clean_team_label(self, team_id: Optional[int], team_name: Optional[str], loc_key: Optional[str], is_custom: int) -> Tuple[str, str, str]:
        if not team_id:
            return ("自由车手 / 无合约", "Free Agent", "#64748b")
        if is_custom:
            cname = clean_loc_text(loc_key) or (team_name or f"Custom Team #{team_id}")
            return (f"{cname} (自定义)", f"{cname} (Custom)", "#d4af37")
        if team_id in TEAM_META:
            tm = TEAM_META[team_id]
            return (tm["label"], tm.get("label_en", tm["label"]), tm["color"])
        raw = str(loc_key or team_name or f"Team #{team_id}")
        # Decode keys like [TeamName_F2_PremaRacing] -> Prema Racing
        m = re.match(r"\[TeamName_F\d+_([^\]]+)\]", raw)
        if m:
            pretty = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m.group(1))
            return (pretty, pretty, "#60a5fa")
        pretty = clean_loc_text(raw) or f"Team #{team_id}"
        return (pretty, pretty, "#60a5fa")

    def get_all_drivers_with_stats(self) -> List[Dict[str, Any]]:
        """Return ALL drivers in Staff_DriverData (F1, F2, F3, Affiliates & Free Agents)
        so users can edit or clone abilities between ANY two drivers (e.g. Kimi Antonelli & Max Verstappen)."""
        player = self.conn.execute("SELECT TeamID FROM Player LIMIT 1").fetchone()
        player_team_id = int(player["TeamID"]) if player else 1

        stat_rows = self.conn.execute(
            "SELECT StaffID, StatID, Val FROM Staff_PerformanceStats WHERE StatID BETWEEN 2 AND 10"
        ).fetchall()
        stats_by_staff: Dict[int, Dict[int, int]] = {}
        for r in stat_rows:
            stats_by_staff.setdefault(int(r["StaffID"]), {})[int(r["StatID"])] = int(r["Val"])

        state_map = {
            int(r["StaffID"]): dict(r)
            for r in self.conn.execute("SELECT StaffID, UnspentXP, Mentality, MentalityOpinion FROM Staff_State")
        }

        rows = self.conn.execute(
            """
            SELECT d.StaffID, d.DriverCode, d.Improvability, d.Aggression, d.Marketability,
                   d.HasSuperLicense, d.LastKnownDriverNumber, d.AssignedCarNumber,
                   b.FirstName, b.LastName, b.DOB_ISO,
                   g.Retired,
                   ct.TeamID, ct.PosInTeam,
                   t.Formula, t.TeamName, t.TeamNameLocKey, t.IsCustomTeam
            FROM Staff_DriverData d
            JOIN Staff_BasicData b ON b.StaffID = d.StaffID
            LEFT JOIN Staff_GameData g ON g.StaffID = d.StaffID
            LEFT JOIN Staff_Contracts ct ON ct.StaffID = d.StaffID AND ct.ContractType = 0
            LEFT JOIN Teams t ON t.TeamID = ct.TeamID
            ORDER BY d.StaffID ASC
            """
        ).fetchall()

        seen: set[int] = set()
        out: List[Dict[str, Any]] = []
        for r in rows:
            sid = int(r["StaffID"])
            if sid in seen:
                continue
            seen.add(sid)
            if r["Retired"]:
                continue

            fn = clean_loc_text(r["FirstName"])
            ln = clean_loc_text(r["LastName"])
            name = f"{fn} {ln}".strip() or f"Driver #{sid}"
            code = clean_loc_text(r["DriverCode"]) or (ln[:3].upper() if ln else f"D{sid}")
            tid = int(r["TeamID"]) if r["TeamID"] is not None else 0
            pos = int(r["PosInTeam"]) if r["PosInTeam"] is not None else 0
            formula = int(r["Formula"]) if r["Formula"] is not None else 0
            is_player = bool(tid and tid == player_team_id)

            if formula == 1 and pos in (1, 2):
                series = "F1"
                sort_bucket = 0 if is_player else 1
            elif formula == 1 and pos >= 3:
                series = "F1-Aff"
                sort_bucket = 2
            elif formula == 2:
                series = "F2"
                sort_bucket = 3
            elif formula == 3:
                series = "F3"
                sort_bucket = 4
            else:
                series = "Free"
                sort_bucket = 5

            t_zh, t_en, t_col = self._clean_team_label(
                tid if tid else None,
                r["TeamName"],
                r["TeamNameLocKey"],
                int(r["IsCustomTeam"] or 0),
            )
            smap = stats_by_staff.get(sid, {})
            stats_dict = {str(st_id): smap.get(st_id, 65) for st_id, _, _ in DRIVER_STATS}
            overall = round(sum(stats_dict.values()) / len(DRIVER_STATS), 1)

            st = state_map.get(sid, {})
            ment_score = int(st.get("Mentality", 50) if st.get("Mentality") is not None else 50)
            ment_op = int(st.get("MentalityOpinion", 2) if st.get("MentalityOpinion") is not None else 2)

            out.append({
                "staff_id": sid,
                "name": name,
                "code": code,
                "dob": str(r["DOB_ISO"] or ""),
                "car_number": int(r["LastKnownDriverNumber"] or r["AssignedCarNumber"] or 0),
                "team_id": tid,
                "team_name": t_zh,
                "team_name_en": t_en,
                "team_color": t_col,
                "is_player": is_player,
                "pos_in_team": pos,
                "formula": formula,
                "series": series,
                "stats": stats_dict,
                "overall": overall,
                "improvability": int(r["Improvability"] or 0),
                "aggression": int(r["Aggression"] or 50),
                "marketability": int(r["Marketability"] or 50),
                "has_super_license": bool(r["HasSuperLicense"]),
                "unspent_xp": int(st.get("UnspentXP", 0) or 0),
                "mentality": ment_score,
                "mentality_opinion": ment_op,
                "_sort": (sort_bucket, -overall, name.lower()),
            })

        out.sort(key=lambda d: d["_sort"])
        for d in out:
            d.pop("_sort", None)
        return out

    def get_career_data(self) -> Dict[str, Any]:
        teams = self.get_f1_teams()
        bal_map = {int(r["TeamID"]): int(r["Balance"]) for r in self.conn.execute("SELECT TeamID, Balance FROM Finance_TeamBalance")}
        for t in teams:
            t["balance"] = bal_map.get(t["team_id"], 0)

        # ALL drivers in save DB (F1 + F2 + F3 + Affiliates + Free Agents, e.g. Kimi Antonelli!)
        all_drivers = self.get_all_drivers_with_stats()
        f1_drivers = [d for d in all_drivers if d["series"] == "F1"]

        # Current season calendar + track safety car chances
        cur_season = int(self.conn.execute("SELECT CurrentSeason FROM Player_State LIMIT 1").fetchone()[0])
        calendar = []
        for r in self.conn.execute(
            """
            SELECT r.RaceID, r.Day, r.TrackID, r.State, r.WeekendType,
                   r.RainPractice, r.TemperaturePractice, r.WeatherStatePractice,
                   r.RainQualifying, r.TemperatureQualifying, r.WeatherStateQualifying,
                   r.RainRace, r.TemperatureRace, r.WeatherStateRace,
                   t.Name AS TrackName, t.Laps, t.SafetyCarChance
            FROM Races r
            JOIN Races_Tracks t ON r.TrackID = t.TrackID
            WHERE r.SeasonID = ?
            ORDER BY r.Day ASC
            """,
            (cur_season,),
        ):
            tname = r["TrackName"]
            calendar.append({
                "race_id": int(r["RaceID"]),
                "track_id": int(r["TrackID"]),
                "track_name": TRACK_NAMES_ZH.get(tname, tname),
                "laps": int(r["Laps"]),
                "state": int(r["State"]),
                "weekend_type": int(r["WeekendType"]),
                "weather_practice": int(r["WeatherStatePractice"]),
                "weather_quali": int(r["WeatherStateQualifying"]),
                "weather_race": int(r["WeatherStateRace"]),
                "rain_race": round(float(r["RainRace"]), 2),
                "temp_race": round(float(r["TemperatureRace"]), 1),
                "sc_chance": round(float(r["SafetyCarChance"]) * 100.0, 1),
            })

        # Player team equipped parts condition
        player_tid = next((t["team_id"] for t in teams if t["is_player"]), 1)
        parts = []
        for r in self.conn.execute(
            """
            SELECT l.TeamID, l.LoadoutID, l.PartType, l.ItemID, i.Condition, i.InspectionState
            FROM Parts_CarLoadout l
            JOIN Parts_Items i ON l.ItemID = i.ItemID
            WHERE l.TeamID = ?
            ORDER BY l.LoadoutID, l.PartType
            """,
            (player_tid,),
        ):
            pt = int(r["PartType"])
            parts.append({
                "item_id": int(r["ItemID"]),
                "loadout_id": int(r["LoadoutID"]),
                "part_type": pt,
                "part_name": PART_TYPES_ZH.get(pt, f"Part #{pt}"),
                "condition_pct": round(float(r["Condition"]) * 100.0, 1),
            })

        return {
            "teams": teams,
            "drivers": f1_drivers,
            "all_drivers": all_drivers,
            "driver_stat_defs": [{"id": sid, "en": en, "zh": zh} for sid, en, zh in DRIVER_STATS],
            "driver_presets": [
                {"id": k, "zh": v["zh"], "en": v["en"]} for k, v in self.DRIVER_PRESETS.items()
            ],
            "calendar": calendar,
            "player_parts": parts,
            "weather_states": [{"value": k, "en": v[0], "zh": v[1], "rain": v[2]} for k, v in WEATHER_STATES.items()],
        }

    def update_team_balance(self, team_id: int, balance: int) -> Dict[str, Any]:
        self.conn.execute(
            "UPDATE Finance_TeamBalance SET Balance = ? WHERE TeamID = ?",
            (int(balance), int(team_id)),
        )
        self._mark_dirty()
        return {"ok": True, "message": f"已修改车队余额为 ${int(balance):,}！"}

    def _get_driver_display_name(self, staff_id: int) -> str:
        r = self.conn.execute(
            "SELECT FirstName, LastName FROM Staff_BasicData WHERE StaffID = ?",
            (int(staff_id),),
        ).fetchone()
        if not r:
            return f"Driver #{staff_id}"
        return f"{clean_loc_text(r['FirstName'])} {clean_loc_text(r['LastName'])}".strip() or f"Driver #{staff_id}"

    def update_driver_stats(
        self,
        staff_id: int,
        stats: Dict[str, int],
        unspent_xp: Optional[int] = None,
        mentality: Optional[int] = None,
        mentality_opinion: Optional[int] = None,
        improvability: Optional[int] = None,
        aggression: Optional[int] = None,
        marketability: Optional[int] = None,
        has_super_license: Optional[bool] = None,
    ) -> Dict[str, Any]:
        sid_int = int(staff_id)
        for st_str, val in (stats or {}).items():
            st_id = int(st_str)
            clamped = max(1, min(100, int(val)))
            self.conn.execute(
                "INSERT OR REPLACE INTO Staff_PerformanceStats (StaffID, StatID, Val, Max) VALUES (?, ?, ?, 100)",
                (sid_int, st_id, clamped),
            )

        if unspent_xp is not None:
            self.conn.execute(
                "UPDATE Staff_State SET UnspentXP = ? WHERE StaffID = ?",
                (max(0, int(unspent_xp)), sid_int),
            )

        # Backwards-compatible handling: legacy callers passed 0..4 as `mentality`
        op = mentality_opinion
        score = mentality
        if op is None and score is not None and 0 <= int(score) <= 4:
            op = int(score)
            score = self._MENTALITY_SCORE_BY_OPINION[op]
        if op is not None:
            op = max(0, min(4, int(op)))
            if score is None:
                score = self._MENTALITY_SCORE_BY_OPINION[op]
            self.conn.execute(
                "UPDATE Staff_State SET MentalityOpinion = ?, Mentality = ? WHERE StaffID = ?",
                (op, max(0, min(100, int(score))), sid_int),
            )
        elif score is not None:
            self.conn.execute(
                "UPDATE Staff_State SET Mentality = ? WHERE StaffID = ?",
                (max(0, min(100, int(score))), sid_int),
            )

        # Extended Staff_DriverData profile fields
        drv_updates: List[str] = []
        drv_params: List[Any] = []
        if improvability is not None:
            drv_updates.append("Improvability = ?")
            drv_params.append(max(0, min(100, int(improvability))))
        if aggression is not None:
            drv_updates.append("Aggression = ?")
            drv_params.append(max(0, min(100, int(aggression))))
        if marketability is not None:
            drv_updates.append("Marketability = ?")
            drv_params.append(max(0, min(100, int(marketability))))
        if has_super_license is not None:
            drv_updates.append("HasSuperLicense = ?")
            drv_params.append(1 if bool(has_super_license) else 0)
            if bool(has_super_license):
                drv_updates.append("HasRacedEnoughToJoinF1 = 1")
        if drv_updates:
            drv_params.append(sid_int)
            self.conn.execute(
                f"UPDATE Staff_DriverData SET {', '.join(drv_updates)} WHERE StaffID = ?",
                drv_params,
            )

        self._mark_dirty()
        name = self._get_driver_display_name(sid_int)
        vals = [
            int(r[0])
            for r in self.conn.execute(
                "SELECT Val FROM Staff_PerformanceStats WHERE StaffID = ? AND StatID BETWEEN 2 AND 10",
                (sid_int,),
            )
        ]
        ovr = round(sum(vals) / len(vals), 1) if vals else 0.0
        return {"ok": True, "overall": ovr, "message": f"✅ 已更新 {name} 的能力值与档案（新综评 {ovr:.1f}）！"}

    def copy_driver_abilities(
        self,
        source_staff_id: int,
        target_staff_id: int,
        copy_stats: bool = True,
        copy_growth: bool = True,
        copy_mentality: bool = False,
        delta: int = 0,
    ) -> Dict[str, Any]:
        """Copy abilities from one driver (e.g. Max Verstappen) onto another driver (e.g. Kimi Antonelli)."""
        src_id = int(source_staff_id)
        tgt_id = int(target_staff_id)
        if src_id == tgt_id:
            raise ValueError("源车手和目标车手不能是同一个人。")

        src_drv = self.conn.execute(
            "SELECT Improvability, Aggression, Marketability, HasSuperLicense FROM Staff_DriverData WHERE StaffID = ?",
            (src_id,),
        ).fetchone()
        tgt_drv = self.conn.execute(
            "SELECT StaffID FROM Staff_DriverData WHERE StaffID = ?",
            (tgt_id,),
        ).fetchone()
        if not src_drv or not tgt_drv:
            raise ValueError("未在存档中找到指定的源车手或目标车手。")

        delta_i = max(-50, min(50, int(delta or 0)))
        copied_parts: List[str] = []

        if copy_stats:
            src_stats = self.conn.execute(
                "SELECT StatID, Val, Max FROM Staff_PerformanceStats WHERE StaffID = ? AND StatID BETWEEN 2 AND 10",
                (src_id,),
            ).fetchall()
            if not src_stats:
                raise ValueError("源车手在 Staff_PerformanceStats 中无能力记录。")
            for r in src_stats:
                new_val = max(1, min(100, int(r["Val"]) + delta_i))
                max_val = max(100, int(r["Max"] or 100))
                self.conn.execute(
                    "INSERT OR REPLACE INTO Staff_PerformanceStats (StaffID, StatID, Val, Max) VALUES (?, ?, ?, ?)",
                    (tgt_id, int(r["StatID"]), new_val, max_val),
                )
            copied_parts.append("9项核心能力" + (f"({delta_i:+d})" if delta_i else ""))

        if copy_growth:
            self.conn.execute(
                """
                UPDATE Staff_DriverData
                SET Improvability = ?, Aggression = ?, Marketability = ?, HasSuperLicense = ?
                WHERE StaffID = ?
                """,
                (
                    int(src_drv["Improvability"]),
                    int(src_drv["Aggression"]),
                    int(src_drv["Marketability"]),
                    int(src_drv["HasSuperLicense"]),
                    tgt_id,
                ),
            )
            copied_parts.append("成长潜力/激进度/商业值")

        if copy_mentality:
            src_st = self.conn.execute(
                "SELECT UnspentXP, Mentality, MentalityOpinion FROM Staff_State WHERE StaffID = ?",
                (src_id,),
            ).fetchone()
            if src_st:
                self.conn.execute(
                    "UPDATE Staff_State SET UnspentXP = ?, Mentality = ?, MentalityOpinion = ? WHERE StaffID = ?",
                    (int(src_st["UnspentXP"] or 0), int(src_st["Mentality"] or 50), int(src_st["MentalityOpinion"] or 2), tgt_id),
                )
                copied_parts.append("心态与经验点")

        if not copied_parts:
            raise ValueError("请至少勾选一项要复制的属性。")

        self._mark_dirty()
        src_name = self._get_driver_display_name(src_id)
        tgt_name = self._get_driver_display_name(tgt_id)
        vals = [
            int(r[0])
            for r in self.conn.execute(
                "SELECT Val FROM Staff_PerformanceStats WHERE StaffID = ? AND StatID BETWEEN 2 AND 10",
                (tgt_id,),
            )
        ]
        ovr = round(sum(vals) / len(vals), 1) if vals else 0.0
        return {
            "ok": True,
            "overall": ovr,
            "message": f"🧬 已将 {src_name} 的【{' + '.join(copied_parts)}】复制给 {tgt_name}（新综评 {ovr:.1f}）！",
        }

    def apply_driver_preset(self, staff_id: int, preset: str) -> Dict[str, Any]:
        """Apply a one-click rating preset (e.g. 2026 Star Seat / Title Contender / +5 / +10 / All 99)."""
        sid_int = int(staff_id)
        if preset in ("boost_plus5", "boost_plus10"):
            delta = 5 if preset == "boost_plus5" else 10
            rows = self.conn.execute(
                "SELECT StatID, Val FROM Staff_PerformanceStats WHERE StaffID = ? AND StatID BETWEEN 2 AND 10",
                (sid_int,),
            ).fetchall()
            new_stats = {str(int(r["StatID"])): min(100, int(r["Val"]) + delta) for r in rows}
            return self.update_driver_stats(sid_int, new_stats)

        spec = self.DRIVER_PRESETS.get(preset)
        if not spec:
            raise ValueError(f"未知的车手预设模板: {preset}")
        return self.update_driver_stats(
            sid_int,
            stats={str(k): v for k, v in spec["stats"].items()},
            improvability=spec.get("improvability"),
            aggression=spec.get("aggression"),
            marketability=spec.get("marketability"),
            has_super_license=bool(spec.get("has_super_license", 1)),
            mentality_opinion=spec.get("mentality_opinion"),
        )

    def repair_team_parts(self, team_id: Optional[int] = None, condition_pct: float = 100.0) -> Dict[str, Any]:
        cond = max(0.0, min(1.0, float(condition_pct) / 100.0))
        if team_id is None:
            self.conn.execute("UPDATE Parts_Items SET Condition = ?, InspectionState = 0", (cond,))
            msg = f"已将全联盟所有部件耐久设为 {condition_pct:.0f}%！"
        else:
            self.conn.execute(
                """
                UPDATE Parts_Items SET Condition = ?, InspectionState = 0
                WHERE ItemID IN (SELECT ItemID FROM Parts_CarLoadout WHERE TeamID = ? AND ItemID IS NOT NULL)
                   OR DesignID IN (SELECT DesignID FROM Parts_Designs WHERE TeamID = ?)
                """,
                (cond, int(team_id), int(team_id)),
            )
            msg = f"已将目标车队所有动力单元与气动部件耐久设为 {condition_pct:.0f}%！"
        self._mark_dirty()
        return {"ok": True, "message": msg}

    def update_race_weather_and_sc(
        self,
        race_id: int,
        track_id: int,
        weather_practice: int,
        weather_quali: int,
        weather_race: int,
        temp_race: float,
        sc_chance_pct: float,
    ) -> Dict[str, Any]:
        rain_p = WEATHER_STATES.get(int(weather_practice), ("", "", 0.0))[2]
        rain_q = WEATHER_STATES.get(int(weather_quali), ("", "", 0.0))[2]
        rain_r = WEATHER_STATES.get(int(weather_race), ("", "", 0.0))[2]
        self.conn.execute(
            """
            UPDATE Races
            SET WeatherStatePractice = ?, RainPractice = ?,
                WeatherStateQualifying = ?, RainQualifying = ?,
                WeatherStateRace = ?, RainRace = ?, TemperatureRace = ?
            WHERE RaceID = ?
            """,
            (int(weather_practice), rain_p, int(weather_quali), rain_q, int(weather_race), rain_r, float(temp_race), int(race_id)),
        )
        self.conn.execute(
            "UPDATE Races_Tracks SET SafetyCarChance = ? WHERE TrackID = ?",
            (max(0.0, min(1.0, float(sc_chance_pct) / 100.0)), int(track_id)),
        )
        self._mark_dirty()
        return {"ok": True, "message": f"已更新该分站天气与赛道安全车出动概率 ({sc_chance_pct:.0f}%)！"}

    # ------------------------------------------------------------------
    # Raw SQLite Console
    # ------------------------------------------------------------------
    def list_tables(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        out = []
        for r in rows:
            t = r["name"]
            cnt = self.conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            out.append({"name": t, "rows": int(cnt)})
        return out

    def execute_sql(self, sql: str, max_rows: int = 200) -> Dict[str, Any]:
        sql_clean = sql.strip()
        if not sql_clean:
            raise ValueError("SQL 语句不能为空。")
        cur = self.conn.execute(sql_clean)
        if cur.description is not None:
            cols = [d[0] for d in cur.description]
            rows = [list(r) for r in cur.fetchmany(max_rows)]
            return {"type": "query", "columns": cols, "rows": rows, "count": len(rows)}
        self._mark_dirty()
        return {"type": "exec", "rowcount": cur.rowcount, "message": f"执行成功，影响 {cur.rowcount} 行。"}
