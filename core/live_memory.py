"""Real-time Win32 process memory trainer for F1 Manager 2024 (v1.11.0 / UE5.1).

100% offline, pure Python stdlib (ctypes -> kernel32.dll), zero DLL injection,
zero disk modification to F1Manager24.exe.

All structure offsets below were statically verified via Capstone disassembly of
F1Manager24.exe (CL-498643, ImageBase 0x140000000):
  - ARaceSimManager::Tick / SaveToDatabase (0x142289290, 0x14228DC50)
  - FRaceSimCar::SaveToDatabase / UpdateHUD (0x142260CC0, 0x1422799B0)
  - FRaceControl::Tick (0x1422B7FA0 .. 0x1422B8620)
  - FTimingManager::GetCarBestLap / SaveToDatabase (0x1422C8B20, 0x1422D0DE0)
  - FWeatherManager::LoadFromDatabase / Sample (0x1422D7D70, 0x1422E540D)
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .enums import (
    DEFENCE_STRATEGY,
    DRS_STATE,
    ERS_STRATEGY,
    EVENT_FLAGS,
    EVENT_FLAGS_EN,
    EVENT_FLAGS_ZH,
    FUEL_STRATEGY,
    OVERTAKE_STRATEGY,
    PART_DAMAGE_LEVEL,
    PIT_STOP_STATE,
    RACE_COMPLETE_STATE,
    RACING_INCIDENT,
    SAFETY_CAR_STATE,
    TEAM_META,
    TRACK_ID_MAP,
    TRACK_NAMES_EN,
    TRACK_NAMES_ZH,
    TYRE_WEAR_STRATEGY,
    WEATHER_STATES,
    WEEKEND_STAGE,
    WEEKEND_TYRE_TYPE,
    clean_loc_text,
)

# ---------------------------------------------------------------------------
# Binary-verified Offsets (F1Manager24.exe v1.11.0-CL-498643)
# ---------------------------------------------------------------------------
DEFAULT_TARGET_EXE = "F1Manager24.exe"

# Signature: FRaceSimCar vtable RVA (vtable[+0x30] == FRaceSimCar::SaveToDatabase)
VTABLE_FRACESIMCAR_RVA = 0x5FAAEE8

# Live SessionSetupData (+0x5D5DE) ESessionType enum (verified via 0x141F327D0..0x14232E789)
LIVE_SESSION_STAGE = {
    0: ("FP1", "一练 (FP1)"),
    1: ("FP2", "二练 (FP2)"),
    2: ("FP3", "三练 (FP3)"),
    3: ("Q1", "排位赛 Q1"),
    4: ("Q2", "排位赛 Q2"),
    5: ("Q3", "排位赛 Q3"),
    6: ("Race", "正赛 (Race)"),
    7: ("Sprint", "冲刺赛 (Sprint)"),
    8: ("SQ1", "冲刺排位 SQ1"),
    9: ("SQ2", "冲刺排位 SQ2"),
    10: ("SQ3", "冲刺排位 SQ3"),
}

# Exact VirtualAlloc region size of ARaceSimManager in F1Manager24.exe v1.11.0
ARACESIMMANAGER_REGION_HINT = 0xA14000

# ARaceSimManager inline layout
MGR_TYRE_ALLOC_PTR = 0x178          # -> TyreAllocManager* (0x1422E4FE0: base + (car_idx + 14) * 0x50)
TYRE_ALLOC_STRIDE = 0x50            # bytes per FCarTyreAllocation
TYRE_ALLOC_DATA_OFF = 0x00          # TArray<FTyreSet>.Data
TYRE_ALLOC_NUM_OFF = 0x08           # int32 count
TYRE_ALLOC_ACTIVE_IDX = 0x20        # uint8 active set index
TYRE_SET_STRIDE = 0x1C              # 28 bytes per FTyreSet (+0x00 ID, +0x01 Compound, +0x04..0x13 4xWear, +0x18 Avail)

MGR_SESSION_DATA_PTR = 0x1B0        # -> SessionSetupData*
SESSION_TEAMS_OFF = 0x40            # FTeamInfo[TeamCount] inline, stride 0xB0
SESSION_TEAM_STRIDE = 0xB0          # +0x00 int64 TeamID, +0x08 FString TeamName
TEAM_INFO_ID_OFF = 0x00
TEAM_INFO_NAME_OFF = 0x08
SESSION_DRIVERS_OFF = 0x7D8         # FDriverInfo[0..131] inline, stride 0xB40 (0x142276580..0x1422767AB)
SESSION_DRIVERS_INLINE_MAX = 0x84
SESSION_DRIVERS_OVERFLOW_PTR = 0x5D530  # heap array for drv_slot >= 0x84
SESSION_DRIVER_STRIDE = 0xB40
DRV_INFO_STAFF_ID = 0x000           # int64 StaffID
DRV_INFO_FIRST_NAME = 0x010         # FString FirstName (0x7E8 - 0x7D8)
DRV_INFO_LAST_NAME = 0x020          # FString LastName (0x7F8 - 0x7D8)
DRV_INFO_CODE = 0x038               # FString DriverCode 3-letter (0x810 - 0x7D8)
DRV_INFO_CAR_NUM = 0xB38            # int32 CarNumber (0x1310 - 0x7D8)
SESSION_TOTAL_LAPS = 0x5D5DC        # uint8
SESSION_WEEKEND_STAGE = 0x5D5DE     # uint8 (ESessionType 0..10)
SESSION_TRACK_ID = 0x5D5DF          # uint8 (TrackID 1..26 -> TRACK_ID_MAP)
SESSION_CAR_COUNT = 0x5D60C         # uint8 (20 or 22)
SESSION_TEAM_COUNT = 0x5D60D        # uint8 (10 or 11)

MGR_RACE_EVENT_FLAGS = 0x24C        # uint32 (EEventFlags bitmask)
MGR_SAFETY_CAR_STATE = 0x764        # uint8 (ESafetyCarState)

# Official per-car live Command Queue polled every tick for ALL 22 cars (0x1422725D0..0x142272EE6)
MGR_CMD_QUEUE = 0x770               # FDriverCommands[22] inline
CMD_STRIDE = 0x50                   # bytes per car command slot
CMD_FUEL_PENDING = 0x00
CMD_FUEL_VAL = 0x01                 # ELiftAndCoastStrategy (0=Push, 1=Balanced, 2=Conserve)
CMD_TYRE_PENDING = 0x02
CMD_TYRE_VAL = 0x03                 # ETyreWearSavingStrategy (0=Attack..4=Conserve)
CMD_ERS_PENDING = 0x04
CMD_ERS_VAL = 0x05                  # ERSStrategyType (0=Neutral, 1=Harvest, 2=Deploy, 3=TopUp)
CMD_OVERTAKE_PENDING = 0x06
CMD_OVERTAKE_VAL = 0x07             # EOvertakeRiskStrategy (0=High, 1=Medium, 2=Low)
CMD_DEFENCE_PENDING = 0x08
CMD_DEFENCE_VAL = 0x09              # EDefenceStrategy (0=HoldCarBehind, 1=Block, 2=HoldRacingLine)
CMD_CLEAN_AIR_PENDING = 0x0A
CMD_CLEAN_AIR_VAL = 0x0B            # bool AvoidDirtyAir
CMD_AVOID_KERBS_PENDING = 0x0C
CMD_AVOID_KERBS_VAL = 0x0D          # bool AvoidKerbs
CMD_ERS_ASSIST_PENDING = 0x0E
CMD_ERS_ASSIST_VAL = 0x0F           # bool ErsOvertakeAssist
CMD_ALLOW_TM_PENDING = 0x18
CMD_ALLOW_TM_VAL = 0x19             # bool AllowTeamMatePast
CMD_PIT_REASON = 0x45               # uint8 PitLaneReason (0=Normal Race Pit Stop)
CMD_PIT_PENDING = 0x48              # uint8 write 1 LAST to trigger (game auto-clears to 0)
CMD_PIT_REQUEST = 0x49              # uint8 1=RequestPitStop (Box This Lap), 0=CancelPitStop
CMD_PIT_REPLACE_FW = 0x4A           # uint8 bool bReplaceFrontWing
CMD_PIT_REPLACE_TYRES = 0x4B        # uint8 bool bReplaceTyres
CMD_PIT_SERVE_PENALTY = 0x4C        # uint8 bool bServePenalty
CMD_PIT_NEW_TYRE_ID = 0x4E          # uint8 NewTyreSetID (0..19, 0xFF on cancel)

MGR_CARS_ARRAY = 0x95BC00           # FRaceSimCar[22] inline
CAR_STRIDE = 0x10D8                 # bytes per FRaceSimCar
MGR_SORTED_CAR_PTRS = 0x972E98      # FRaceSimCar*[22]
MGR_PLAYER_TEAM_INDEX = 0x99ACA8    # uint8 (0..10)
MGR_SIM_TIME = 0x99AF1C             # float (seconds)
MGR_DISPLAY_SIM_TIME = 0x99AF24     # float (seconds)
MGR_WEATHER_TIME_OFFSET = 0x99AF2C  # float (seconds)
MGR_HUD_DIRTY_FLAG = 0x99AF34       # uint8 (1 triggers HUD leaderboard refresh)

# FWeatherManager inline at ARaceSimManager + 0x99B510
# Verified from FWeatherManager::UpdateCurrentWeather (0x1422DA830..0x1422DAB17)
MGR_WEATHER_MGR = 0x99B510
WEATHER_FORECAST_DATA = 0x20        # TArray<FWeatherBlock>.Data (stride 0x28, byte[0]=WeatherState)
WEATHER_FORECAST_NUM = 0x28         # int32 count of forecast blocks
WEATHER_CURRENT_BASE = 0x228        # 40-byte live CurrentWeather struct
WEATHER_CURVE_RAIN = 0x250          # float[100] live Rain curve (0.0 .. 1.0)
WEATHER_CURVE_WATER = 0x3E8         # float[100] live WaterOnTrack curve (normalized 0.0 .. 1.0)
WEATHER_CURVE_AMBIENT = 0x580       # float[100] live AmbientTemperature curve (C)
WEATHER_CURVE_TRACK = 0x718         # float[100] live TrackTemperature curve (C)
WEATHER_TIMELINE_OFF = 0x8B0        # per-second recorded history (40-byte entries)
WEATHER_ENTRY_STRIDE = 0x28
WEATHER_TIMELINE_COUNT = 0x481B0    # int32 history count
WEATHER_CUR_BLOCK_IDX = 0x481C4     # int32 active forecast block index
WEATHER_PREV_BLOCK_IDX = 0x481C8    # int32 previous block index (-1 forces sky/state event 0x4C)
WEATHER_TRACK_DATA_PTR = 0x481D0    # -> TrackData* (+0x6C0 float MaxWaterMM, typically 8.0 mm)
WEATHER_TRACK_MAX_WATER_MM = 0x6C0  # float inside TrackData
WEATHER_PREV_WETNESS_LVL = 0x481E0  # uint8 previous wetness level (0xFF forces wetness event 0x4B)
WEATHER_PROGRESS = 0x481F4          # float normalized session progress (0.0 .. 1.0)
WEATHER_DURATION = 0x481F8          # float total session duration (seconds)

# FTimingManager inline at ARaceSimManager + 0x9E3718
MGR_TIMING_MGR = 0x9E3718
TIMING_CAR_STRIDE = 0x17C8
TIMING_LAPS_BASE = 0x10             # + car_idx * 0x17C8 -> Lap[100]
TIMING_LAP_STRIDE = 0x38            # +0x2C int32 LapTimeMS, +0x30 float RaceTime, +0x34 uint8 State
TIMING_CAR_NUMLAPS = 0x15E0         # relative to (TIMING_MGR + 0x10 + car_idx * 0x17C8)
TIMING_BEST_ARRAY_DATA = 0x15F8     # relative to (TIMING_MGR + car_idx * 0x17C8) -> FBestLapEntry*
TIMING_BEST_ARRAY_NUM = 0x1600      # relative to (TIMING_MGR + car_idx * 0x17C8) -> int32
BEST_LAP_ENTRY_STRIDE = 0x0C        # +0x00 float RaceTime, +0x04 int32 LapTimeMS, +0x08 uint8 CarIndex

# FRaceControl inline at ARaceSimManager + 0xA04578
MGR_RACE_CONTROL = 0xA04578
RC_SC_RELEASED_TIME = 0x04          # float
RC_RED_FLAG_SKIP = 0x18             # float
RC_FORCE_SAFETY_CAR = 0x21          # uint8 (official live debug trigger!)
RC_FORCE_VSC = 0x22                 # uint8 (official live debug trigger!)
RC_FORCE_RED_FLAG = 0x23            # uint8 (official live debug trigger, auto-clears!)
RC_STATE = 0x48                     # uint8
RC_VSC_ENDING = 0x758               # uint8
RC_VSC_END_TIME = 0x75C             # float

MGR_NEEDS_QUALI_RESORT = 0xA13288   # uint8 (1 triggers live qualifying re-sort on next tick!)

# FRaceSimCar field offsets
CAR_VTABLE = 0x000                  # uint64
CAR_SPEED = 0x198                   # float (m/s)
CAR_NEXT_TRACK_NODE = 0x1FC         # int32
CAR_INDEX = 0x710                   # uint8 (0..21)
CAR_ACTIVE = 0x728                  # uint8
CAR_FUEL = 0x778                    # float (kg)
CAR_ENGINE_TEMP = 0x77C             # float
CAR_BRAKE_TEMP = 0x780              # float
CAR_COLLISION_ACTIVE = 0x7BC        # uint8
CAR_RACE_POSITION = 0x7E0           # uint8 (0-based in live memory!)
CAR_LAP_COUNT = 0x7E4               # int32
CAR_TOTAL_RACE_TIME = 0x7E8         # float
CAR_COMPLETE_STATE = 0x7F3          # uint8 (0=Racing, 1=Normal, 2=Lapped, 3=DNF)
CAR_TEAM_SLOT_IDX = 0x804           # uint8 index into SessionSetupData FTeamInfo[] (+0x40, stride 0xB0)
CAR_DRIVER_SLOT_IDX = 0x805         # uint8 index into SessionSetupData FDriverInfo[] (+0x7D8, stride 0xB40)
CAR_LOADOUT_NUM = 0x806             # uint8 (1 or 2)
CAR_DRS_STATE = 0x86D               # uint8 (EDRSState: 0=Disabled, 1=Detected, 2=Enabled, 3=Active — checked by physics!)
CAR_DRS_ZONE = 0x86E                # uint8
CAR_DRS_ACTIVE_LAP = 0x870          # int32
CAR_ERS_STATE = 0x874               # uint8
CAR_ERS_CHARGE = 0x878              # float (0.0 .. 1.0)
CAR_PIT_STATE = 0x8A8               # uint8 (EPitStopState: 0=None, 1=Requested, 2=Entering..12=WaitingForRelease)
CAR_PIT_REASON = 0x8A9              # uint8 (0=Normal Pit Stop)
CAR_PIT_OPTIONS = 0x8C8             # uint8 (EPitStopOptionsFlags: 1=ReplaceTyres, 2=ReplaceFrontWing, 4=Retire, 8=ServePenalty)
CAR_PIT_NEW_TYRE_ID = 0x8F8         # uint8 (0..19, 0xFF=None)
CAR_PIT_STOPS_COUNT = 0x8F9         # uint8
CAR_PIT_QUEUE_FW = 0x8FC            # uint8 (bool)
CAR_TYRE_COMPOUND = 0x978           # uint8 (WeekendTyreType: 0=Hard, 1=Medium, 2=Soft, 3=Inter, 4=Wet)

# 4-wheel tyres: FL, FR, RL, RR — each (SurfaceTemp, CarcassTemp, Condition[0..1])
CAR_TYRE_OFFSETS = (
    (0x97C, 0x980, 0x984),  # FL
    (0x988, 0x98C, 0x990),  # FR
    (0x994, 0x998, 0x99C),  # RL
    (0x9A0, 0x9A4, 0x9A8),  # RR
)

# 6 aero parts: uint8 (0=Pristine, 1=Minor, 2=Major, 3=Destroyed)
CAR_DAMAGE_OFFSETS = {
    "body": 0x9C8,
    "front_wing": 0x9C9,
    "rear_wing": 0x9CA,
    "sidepods": 0x9CB,
    "floor": 0x9CC,
    "suspension": 0x9CD,
}

CAR_HAS_TIME_PENALTY = 0xA10        # uint8 (bool: pending time penalty to serve in pit)
CAR_STARTING_FUEL = 0xED0           # float (kg)

# Per-car live driving strategy bytes (verified via Save_RaceSimCars_Strategy 0x142261547..0x1422615C6)
CAR_STRAT_FUEL = 0xEF0              # uint8 ELiftAndCoastStrategy (0=Push, 1=Balanced, 2=Conserve)
CAR_STRAT_TYRE = 0xEF1              # uint8 ETyreWearSavingStrategy (0=Attack, 1=Aggressive, 2=Standard, 3=Light, 4=Conserve)
CAR_STRAT_ERS = 0xEF2               # uint8 ERSStrategyType (0=Neutral, 1=Harvest, 2=Deploy, 3=TopUp)
CAR_STRAT_ERS_ASSIST = 0xEF3        # uint8 bool ErsOvertakeAssist
CAR_STRAT_OVERTAKE = 0xEF4          # uint8 EOvertakeRiskStrategy (0=High, 1=Medium, 2=Low)
CAR_STRAT_DEFENCE = 0xEF5           # uint8 EDefenceStrategy (0=HoldCarBehind, 1=Block, 2=HoldRacingLine)
CAR_STRAT_AVOID_DIRTY_AIR = 0xEF6   # uint8 bool AvoidDirtyAir
CAR_STRAT_AVOID_KERBS = 0xEF7       # uint8 bool AvoidKerbs
CAR_STRAT_ALLOW_TM_PAST = 0xEF8     # uint8 bool AllowTeamMatePast
CAR_ACTIVE_TYRE_ID = 0xEF9          # uint8 CurrentActiveTyreSetID (updated by ApplyTyreSet 0x142262490)

# Strategy field -> (FRaceSimCar offset, CommandQueue pending offset, CommandQueue value offset, min, max)
STRATEGY_FIELD_SPECS: Dict[str, Tuple[int, int, int, int, int]] = {
    "fuel_strategy": (CAR_STRAT_FUEL, CMD_FUEL_PENDING, CMD_FUEL_VAL, 0, 2),
    "tyre_strategy": (CAR_STRAT_TYRE, CMD_TYRE_PENDING, CMD_TYRE_VAL, 0, 4),
    "ers_strategy": (CAR_STRAT_ERS, CMD_ERS_PENDING, CMD_ERS_VAL, 0, 3),
    "ers_assist": (CAR_STRAT_ERS_ASSIST, CMD_ERS_ASSIST_PENDING, CMD_ERS_ASSIST_VAL, 0, 1),
    "overtake_strategy": (CAR_STRAT_OVERTAKE, CMD_OVERTAKE_PENDING, CMD_OVERTAKE_VAL, 0, 2),
    "defence_strategy": (CAR_STRAT_DEFENCE, CMD_DEFENCE_PENDING, CMD_DEFENCE_VAL, 0, 2),
    "avoid_dirty_air": (CAR_STRAT_AVOID_DIRTY_AIR, CMD_CLEAN_AIR_PENDING, CMD_CLEAN_AIR_VAL, 0, 1),
    "avoid_kerbs": (CAR_STRAT_AVOID_KERBS, CMD_AVOID_KERBS_PENDING, CMD_AVOID_KERBS_VAL, 0, 1),
    "allow_teammate_past": (CAR_STRAT_ALLOW_TM_PAST, CMD_ALLOW_TM_PENDING, CMD_ALLOW_TM_VAL, 0, 1),
}
CAR_WANTED_INCIDENT = 0xF38         # uint8 (ERacingIncident)
CAR_ACTIVE_INCIDENT = 0xF39         # uint8 (ERacingIncident)
CAR_INCIDENT_NODE_ID = 0xF3C        # int32
CAR_INCIDENT_SIM_TIME = 0xF88       # float
CAR_INCIDENT_IMPACT_SPD = 0xF8C     # float
CAR_RECOVERY_STATE = 0xF90          # int32
CAR_HAS_LEFT_TRACK = 0xF98          # uint8

# ---------------------------------------------------------------------------
# Win32 API bindings (64-bit safe)
# ---------------------------------------------------------------------------
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_ACCESS_FLAGS = (
    PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION
)

TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
STILL_ACTIVE = 259

MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READWRITE = 0x40
PAGE_GUARD = 0x100
PAGE_NOACCESS = 0x01
WRITABLE_PROTECTS = {PAGE_READWRITE, PAGE_EXECUTE_READWRITE}


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("th32ModuleID", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("GlblcntUsage", wt.DWORD),
        ("ProccntUsage", wt.DWORD),
        ("modBaseAddr", ctypes.c_void_p),
        ("modBaseSize", wt.DWORD),
        ("hModule", wt.HMODULE),
        ("szModule", wt.WCHAR * 256),
        ("szExePath", wt.WCHAR * 260),
    ]


class MEMORY_BASIC_INFORMATION64(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_uint64),
        ("AllocationBase", ctypes.c_uint64),
        ("AllocationProtect", ctypes.c_uint32),
        ("__alignment1", ctypes.c_uint32),
        ("RegionSize", ctypes.c_uint64),
        ("State", ctypes.c_uint32),
        ("Protect", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
        ("__alignment2", ctypes.c_uint32),
    ]


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p

kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wt.BOOL

kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wt.BOOL

kernel32.Module32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MODULEENTRY32W)]
kernel32.Module32FirstW.restype = wt.BOOL

kernel32.Module32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MODULEENTRY32W)]
kernel32.Module32NextW.restype = wt.BOOL

kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = ctypes.c_void_p

kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = wt.BOOL

kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.DWORD)]
kernel32.GetExitCodeProcess.restype = wt.BOOL

kernel32.VirtualQueryEx.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(MEMORY_BASIC_INFORMATION64),
    ctypes.c_size_t,
]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t

kernel32.ReadProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.ReadProcessMemory.restype = wt.BOOL

kernel32.WriteProcessMemory.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.WriteProcessMemory.restype = wt.BOOL


def format_ms(ms: int) -> str:
    if ms <= 0:
        return "--:--.---"
    secs = ms / 1000.0
    mins = int(secs // 60)
    rem = secs - mins * 60
    return f"{mins}:{rem:06.3f}"


def parse_lap_ms(val: Any) -> int:
    if isinstance(val, int):
        return val if val > 5000 else int(val * 1000)
    if isinstance(val, float):
        return int(round(val * 1000.0)) if val < 5000 else int(round(val))
    s = str(val).strip()
    if not s or s.startswith("--"):
        raise ValueError("请输入有效圈速（例如 1:18.450 或 78.450）")
    if ":" in s:
        parts = s.split(":")
        sec = float(parts[0]) * 60.0 + float(parts[1])
    else:
        sec = float(s)
    ms = int(round(sec * 1000.0)) if sec < 5000 else int(round(sec))
    if ms < 10000 or ms > 600000:
        raise ValueError("圈速超出合理范围（应介于 0:10.000 至 10:00.000 之间）")
    return ms


def find_process_by_name(exe_name: str = DEFAULT_TARGET_EXE) -> Optional[int]:
    """Find the real game process PID, skipping tiny UE5 launcher stubs sharing the same exe name."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return None
    pids: List[int] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        target_lower = exe_name.lower()
        if kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                if entry.szExeFile.lower() == target_lower:
                    pids.append(int(entry.th32ProcessID))
                if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        kernel32.CloseHandle(snap)

    if not pids:
        return None
    if len(pids) == 1:
        return pids[0]

    # UE5 spawns a tiny (~364 KB) launcher stub + the real (~560 MB) Win64 game binary
    # both named "F1Manager24.exe". Pick the PID with the largest main module size!
    best_pid: Optional[int] = None
    best_size = -1
    for p in pids:
        try:
            _base, mod_sz, _mname = get_module_base(p, exe_name)
            if mod_sz > best_size:
                best_size = mod_sz
                best_pid = p
        except Exception:
            if best_pid is None:
                best_pid = p
    return best_pid


def get_module_base(pid: int, module_name: Optional[str] = None) -> Tuple[int, int, str]:
    """Return (base_addr, module_size, actual_module_name) for the target process."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if not snap or snap == INVALID_HANDLE_VALUE:
        err = ctypes.get_last_error()
        if err == 5:
            raise PermissionError(
                "权限不足 (Win32 Error 5)：F1Manager24.exe 可能是管理员权限运行的，请右键「F1M24_Trainer.bat」选择「以管理员身份运行」！"
                " / Access Denied (Win32 Error 5): Run F1M24_Trainer.bat as Administrator."
            )
        raise OSError(f"无法枚举目标进程模块 (PID={pid}, Win32 Error {err})")
    try:
        me = MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(MODULEENTRY32W)
        if not kernel32.Module32FirstW(snap, ctypes.byref(me)):
            raise OSError(f"Module32FirstW 失败 (PID={pid})")
        first = (int(me.modBaseAddr or 0), int(me.modBaseSize), str(me.szModule))
        if not module_name:
            return first
        want = module_name.lower()
        while True:
            if me.szModule.lower() == want:
                return (int(me.modBaseAddr or 0), int(me.modBaseSize), str(me.szModule))
            if not kernel32.Module32NextW(snap, ctypes.byref(me)):
                break
        return first
    finally:
        kernel32.CloseHandle(snap)


# Fallback official 2024 roster if user has not loaded a .sav file yet
DEFAULT_2024_ROSTER: Dict[int, Dict[str, Any]] = {
    0: {"name": "Charles Leclerc", "code": "LEC", "team_name": "Ferrari 法拉利", "team_short": "FER", "team_color": "#e80020"},
    1: {"name": "Carlos Sainz", "code": "SAI", "team_name": "Ferrari 法拉利", "team_short": "FER", "team_color": "#e80020"},
    2: {"name": "Lando Norris", "code": "NOR", "team_name": "McLaren 迈凯伦", "team_short": "MCL", "team_color": "#ff8000"},
    3: {"name": "Oscar Piastri", "code": "PIA", "team_name": "McLaren 迈凯伦", "team_short": "MCL", "team_color": "#ff8000"},
    4: {"name": "Max Verstappen", "code": "VER", "team_name": "Red Bull 红牛", "team_short": "RBR", "team_color": "#3671c6"},
    5: {"name": "Sergio Perez", "code": "PER", "team_name": "Red Bull 红牛", "team_short": "RBR", "team_color": "#3671c6"},
    6: {"name": "Lewis Hamilton", "code": "HAM", "team_name": "Mercedes 梅赛德斯", "team_short": "MER", "team_color": "#27f4d2"},
    7: {"name": "George Russell", "code": "RUS", "team_name": "Mercedes 梅赛德斯", "team_short": "MER", "team_color": "#27f4d2"},
    8: {"name": "Esteban Ocon", "code": "OCO", "team_name": "Alpine 阿尔派", "team_short": "ALP", "team_color": "#ff87bc"},
    9: {"name": "Pierre Gasly", "code": "GAS", "team_name": "Alpine 阿尔派", "team_short": "ALP", "team_color": "#ff87bc"},
    10: {"name": "Alex Albon", "code": "ALB", "team_name": "Williams 威廉姆斯", "team_short": "WIL", "team_color": "#64c4ff"},
    11: {"name": "Logan Sargeant", "code": "SAR", "team_name": "Williams 威廉姆斯", "team_short": "WIL", "team_color": "#64c4ff"},
    12: {"name": "Nico Hulkenberg", "code": "HUL", "team_name": "Haas 哈斯", "team_short": "HAA", "team_color": "#b6babd"},
    13: {"name": "Kevin Magnussen", "code": "MAG", "team_name": "Haas 哈斯", "team_short": "HAA", "team_color": "#b6babd"},
    14: {"name": "Yuki Tsunoda", "code": "TSU", "team_name": "RB 小红牛", "team_short": "RB", "team_color": "#6692ff"},
    15: {"name": "Daniel Ricciardo", "code": "RIC", "team_name": "RB 小红牛", "team_short": "RB", "team_color": "#6692ff"},
    16: {"name": "Valtteri Bottas", "code": "BOT", "team_name": "Kick Sauber 索伯", "team_short": "SAU", "team_color": "#52e252"},
    17: {"name": "Zhou Guanyu", "code": "ZHO", "team_name": "Kick Sauber 索伯", "team_short": "SAU", "team_color": "#52e252"},
    18: {"name": "Fernando Alonso", "code": "ALO", "team_name": "Aston Martin 阿斯顿马丁", "team_short": "AST", "team_color": "#229971"},
    19: {"name": "Lance Stroll", "code": "STR", "team_name": "Aston Martin 阿斯顿马丁", "team_short": "AST", "team_color": "#229971"},
    20: {"name": "Custom Driver 1", "code": "CU1", "team_name": "自定义车队", "team_short": "CUS", "team_color": "#d4af37"},
    21: {"name": "Custom Driver 2", "code": "CU2", "team_name": "自定义车队", "team_short": "CUS", "team_color": "#d4af37"},
}


class LiveMemoryTrainer:
    """Attaches to a running F1Manager24.exe process and reads/writes ARaceSimManager live."""

    def __init__(
        self,
        exe_name: str = DEFAULT_TARGET_EXE,
        vtable_rva: int = VTABLE_FRACESIMCAR_RVA,
        roster_provider: Optional[Callable[[], Dict[int, Dict[str, Any]]]] = None,
    ):
        self.exe_name = exe_name
        self.vtable_rva = vtable_rva
        self.roster_provider = roster_provider
        self.lang: str = "zh"

        self.lock = threading.RLock()
        self.pid: Optional[int] = None
        self.handle: Optional[int] = None
        self.module_base: int = 0
        self.module_size: int = 0
        self.module_name: str = ""
        self.expected_vtable: int = 0
        self.mgr_addr: Optional[int] = None
        self.last_scan_time: float = 0.0
        self.last_scan_ms: float = 0.0
        self.last_error: str = ""

        # Live freeze entries: key = (car_index, field_name) -> value
        # field_name in {"fuel", "tyre_pct", "tyre_temp", "ers_pct", "no_damage"}
        self.freezes: Dict[Tuple[int, str], float] = {}
        # Per-car explicit strategy overrides (ONLY cars/fields touched by user; untouched = 100% native game AI!)
        self.strategy_overrides: Dict[int, Dict[str, Any]] = {}
        # Active user-issued pit orders (auto-cleared as soon as car enters pit lane PitStopState >= 2)
        self.pit_orders: Dict[int, Dict[str, Any]] = {}
        # Cached live RAM roster read directly from SessionSetupData (zero .sav dependency!)
        self._ram_roster_key: Optional[Tuple[int, int, int, int]] = None
        self._ram_roster_cache: Dict[int, Dict[str, Any]] = {}
        self._ram_roster_source: str = "fallback"

        # Performance caches & throttling (eliminates cross-process syscall storms & game stutters)
        self._last_proc_probe_ts: float = 0.0
        self._cached_snapshot: Optional[Dict[str, Any]] = None
        self._cached_snapshot_ts: float = 0.0
        self._session_meta_cache: Optional[Tuple[int, int, Tuple[int, int, int, int]]] = None
        self._max_water_cache: Optional[Tuple[int, float]] = None
        self._timing_cache: Dict[Tuple[int, int], Tuple[Tuple[int, int, int], Dict[str, Any]]] = {}
        self._tyre_inv_cache: Dict[Tuple[int, int], Tuple[Tuple[int, int, int], float, List[Dict[str, Any]]]] = {}
        self.rpm_call_count: int = 0
        self.wpm_call_count: int = 0

        self._stop_event = threading.Event()
        self._freeze_wake = threading.Event()
        self._freeze_thread = threading.Thread(
            target=self._freeze_loop, name="F1M24-LiveFreeze", daemon=True
        )
        self._freeze_thread.start()

    # ------------------------------------------------------------------
    # Process Lifecycle & Safe Read/Write Primitives
    # ------------------------------------------------------------------
    def _invalidate_live_caches_unlocked(self, full: bool = False) -> None:
        self._cached_snapshot = None
        self._cached_snapshot_ts = 0.0
        if full:
            self._session_meta_cache = None
            self._max_water_cache = None
            self._timing_cache.clear()
            self._tyre_inv_cache.clear()

    def close(self) -> None:
        self._stop_event.set()
        self._freeze_wake.set()
        with self.lock:
            self._detach_unlocked()

    def _detach_unlocked(self) -> None:
        if self.handle:
            try:
                kernel32.CloseHandle(self.handle)
            except Exception:
                pass
        self.handle = None
        self.pid = None
        self.module_base = 0
        self.module_size = 0
        self.module_name = ""
        self.expected_vtable = 0
        self.mgr_addr = None
        self.pit_orders.clear()
        self._ram_roster_key = None
        self._ram_roster_cache.clear()
        self._ram_roster_source = "fallback"
        self._invalidate_live_caches_unlocked(full=True)

    def _is_process_alive_unlocked(self) -> bool:
        if not self.handle:
            return False
        code = wt.DWORD(0)
        if not kernel32.GetExitCodeProcess(self.handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE

    def attach(
        self,
        pid: Optional[int] = None,
        override_vtable: Optional[int] = None,
        scan_now: bool = True,
    ) -> Dict[str, Any]:
        """Attach to F1Manager24.exe (or a specified PID) and optionally scan for ARaceSimManager."""
        with self.lock:
            target_pid = pid if pid is not None else find_process_by_name(self.exe_name)
            if not target_pid:
                self._detach_unlocked()
                self.last_error = f"未检测到正在运行的 {self.exe_name}，请先启动游戏。"
                return self.get_status()

            # Already attached to the same live PID?
            if self.pid == target_pid and self._is_process_alive_unlocked():
                if override_vtable is not None:
                    self.expected_vtable = override_vtable
                if scan_now and not self._validate_manager_unlocked():
                    self._scan_for_manager_unlocked()
                self.last_error = ""
                return self.get_status()

            self._detach_unlocked()
            h = kernel32.OpenProcess(PROCESS_ACCESS_FLAGS, False, target_pid)
            if not h:
                err = ctypes.get_last_error()
                if err == 5:
                    self.last_error = (
                        "权限不足 (Win32 Error 5)：游戏进程可能以管理员权限运行，"
                        "请右键点击「F1M24_Trainer.bat」→「以管理员身份运行」！"
                        " / Access Denied (Win32 Error 5): Run F1M24_Trainer.bat as Administrator."
                    )
                else:
                    self.last_error = f"OpenProcess 失败 (PID={target_pid}, Error={err})"
                return self.get_status()

            try:
                base, mod_sz, mname = get_module_base(
                    target_pid, None if pid is not None else self.exe_name
                )
            except Exception as exc:
                kernel32.CloseHandle(h)
                self.last_error = str(exc)
                return self.get_status()

            self.pid = target_pid
            self.handle = h
            self.module_base = base
            self.module_size = mod_sz
            self.module_name = mname
            self.expected_vtable = (
                override_vtable if override_vtable is not None else (base + self.vtable_rva)
            )
            self.mgr_addr = None
            self.last_error = ""

            if scan_now:
                self._scan_for_manager_unlocked(thorough=True)

            self._invalidate_live_caches_unlocked()
            return self.get_status()

    def _read_bytes(self, addr: int, size: int) -> Optional[bytes]:
        if not self.handle or addr <= 0x10000 or size <= 0:
            return None
        buf = ctypes.create_string_buffer(size)
        nread = ctypes.c_size_t(0)
        self.rpm_call_count += 1
        ok = kernel32.ReadProcessMemory(
            self.handle,
            ctypes.c_void_p(addr),
            buf,
            size,
            ctypes.byref(nread),
        )
        if not ok or nread.value != size:
            return None
        return buf.raw

    def _write_bytes(self, addr: int, data: bytes) -> bool:
        if not self.handle or addr <= 0x10000 or not data:
            return False
        nwritten = ctypes.c_size_t(0)
        self.wpm_call_count += 1
        ok = kernel32.WriteProcessMemory(
            self.handle,
            ctypes.c_void_p(addr),
            data,
            len(data),
            ctypes.byref(nwritten),
        )
        if ok and nwritten.value == len(data):
            self._cached_snapshot = None
            return True
        return False

    def _read_u8(self, addr: int) -> Optional[int]:
        b = self._read_bytes(addr, 1)
        return b[0] if b else None

    def _read_u32(self, addr: int) -> Optional[int]:
        b = self._read_bytes(addr, 4)
        return struct.unpack("<I", b)[0] if b else None

    def _read_i32(self, addr: int) -> Optional[int]:
        b = self._read_bytes(addr, 4)
        return struct.unpack("<i", b)[0] if b else None

    def _read_u64(self, addr: int) -> Optional[int]:
        b = self._read_bytes(addr, 8)
        return struct.unpack("<Q", b)[0] if b else None

    def _read_f32(self, addr: int) -> Optional[float]:
        b = self._read_bytes(addr, 4)
        return struct.unpack("<f", b)[0] if b else None

    def _write_u8(self, addr: int, val: int) -> bool:
        return self._write_bytes(addr, struct.pack("<B", int(val) & 0xFF))

    def _write_i32(self, addr: int, val: int) -> bool:
        return self._write_bytes(addr, struct.pack("<i", int(val)))

    def _write_u32(self, addr: int, val: int) -> bool:
        return self._write_bytes(addr, struct.pack("<I", int(val) & 0xFFFFFFFF))

    def _write_f32(self, addr: int, val: float) -> bool:
        return self._write_bytes(addr, struct.pack("<f", float(val)))

    # ------------------------------------------------------------------
    # ARaceSimManager Live Discovery & Validation
    # ------------------------------------------------------------------
    def _verify_candidate_car0(self, car0_addr: int) -> bool:
        """Verify car[0..19] vtables & CarIndex==i at stride 0x10D8, and manager bounds."""
        if car0_addr < MGR_CARS_ARRAY + 0x10000:
            return False
        mgr = car0_addr - MGR_CARS_ARRAY
        # Check key car indices across the 20-car grid (0, 1, 2, 5, 10, 19)
        for idx in (0, 1, 2, 5, 10, 19):
            caddr = car0_addr + idx * CAR_STRIDE
            vt = self._read_u64(caddr + CAR_VTABLE)
            if vt != self.expected_vtable:
                return False
            ci = self._read_u8(caddr + CAR_INDEX)
            if ci != idx:
                return False
        # Sanity check SimTime and RaceControl readability
        sim_t = self._read_f32(mgr + MGR_SIM_TIME)
        if sim_t is None or not math.isfinite(sim_t) or sim_t < -100.0 or sim_t > 1e7:
            return False
        rc_flags = self._read_bytes(mgr + MGR_RACE_CONTROL + RC_FORCE_SAFETY_CAR, 3)
        if rc_flags is None:
            return False
        return True

    def _validate_manager_unlocked(self) -> bool:
        if not self._is_process_alive_unlocked():
            self._detach_unlocked()
            return False
        if not self.mgr_addr:
            return False
        car0 = self.mgr_addr + MGR_CARS_ARRAY
        vt0 = self._read_u64(car0 + CAR_VTABLE)
        ci0 = self._read_u8(car0 + CAR_INDEX)
        vt1 = self._read_u64(car0 + CAR_STRIDE + CAR_VTABLE)
        ci1 = self._read_u8(car0 + CAR_STRIDE + CAR_INDEX)
        if vt0 == self.expected_vtable and ci0 == 0 and vt1 == self.expected_vtable and ci1 == 1:
            return True
        self.mgr_addr = None
        return False

    def _scan_for_manager_unlocked(self, thorough: bool = False) -> Optional[int]:
        """Bounded, zero-stutter VirtualQueryEx scanner for ARaceSimManager (~0xA14000 bytes).

        Avoids scanning multi-GB UE5 asset/texture heaps so background menu scans take < 5ms
        and NEVER cause frame drops in F1Manager24.exe!
        """
        if not self._is_process_alive_unlocked() or not self.expected_vtable:
            return None

        t0 = time.perf_counter()
        self.last_scan_time = time.time()
        needle = struct.pack("<Q", self.expected_vtable)

        exact_regions: List[Tuple[int, int]] = []
        medium_regions: List[Tuple[int, int]] = []

        mbi = MEMORY_BASIC_INFORMATION64()
        mbi_size = ctypes.sizeof(mbi)
        addr = 0x10000
        max_addr = 0x7FFFFFFFFFFF

        while addr < max_addr:
            res = kernel32.VirtualQueryEx(
                self.handle, ctypes.c_void_p(addr), ctypes.byref(mbi), mbi_size
            )
            if res == 0:
                break
            rbase = int(mbi.BaseAddress)
            rsize = int(mbi.RegionSize)
            if rsize <= 0:
                break
            next_addr = rbase + rsize
            if next_addr <= addr:
                break
            addr = next_addr

            if mbi.State != MEM_COMMIT:
                continue
            if mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS):
                continue
            if (mbi.Protect & 0xFF) not in WRITABLE_PROTECTS:
                continue
            if mbi.Type != MEM_PRIVATE:
                continue

            # ARaceSimManager is ~10.58 MB (0xA14000). Skip giant >= 64 MB UE5 texture/mesh pools!
            if 0x9F0000 <= rsize <= 0x1200000:
                exact_regions.append((rbase, rsize))
            elif 0x1200000 < rsize <= (0x8000000 if thorough else 0x3000000):
                medium_regions.append((rbase, rsize))

        exact_regions.sort(key=lambda r: abs(r[1] - ARACESIMMANAGER_REGION_HINT))
        medium_regions.sort(key=lambda r: abs(r[1] - ARACESIMMANAGER_REGION_HINT))

        def _accept_mgr(new_mgr: int) -> int:
            if self.mgr_addr != new_mgr:
                self.pit_orders.clear()
                self._ram_roster_key = None
                self._ram_roster_cache.clear()
                self._invalidate_live_caches_unlocked(full=True)
            self.mgr_addr = new_mgr
            self.last_scan_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            return new_mgr

        # Pass 0 (< 0.2 ms!): Direct O(1) offset probe at rbase + MGR_CARS_ARRAY!
        # UE5 BinnedAllocFromOS allocates ARaceSimManager (>10MB) at the base of its VirtualAlloc region.
        for rbase, rsize in exact_regions:
            cand = rbase + MGR_CARS_ARRAY
            if cand + 20 * CAR_STRIDE <= rbase + rsize:
                if self._read_u64(cand) == self.expected_vtable and self._verify_candidate_car0(cand):
                    return _accept_mgr(rbase)

        # Pass 1: Bounded chunk scan over candidate regions (hard-capped byte budget so zero hitch!)
        max_bytes_budget = (384 if thorough else 96) * 1024 * 1024
        bytes_scanned = 0
        chunk_size = 4 * 1024 * 1024  # 4 MB chunks (gentle on OS working-set lock & GC)
        passes = (exact_regions, medium_regions)

        for pass_regions in passes:
            for rbase, rsize in pass_regions:
                # Car0 sits at +0x95BC00 inside ARaceSimManager (~10.58MB total), so car0+20*CAR_STRIDE needs ~1.2MB tail
                offset = 0
                while offset < rsize:
                    if bytes_scanned >= max_bytes_budget:
                        self.mgr_addr = None
                        self.last_scan_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                        return None
                    to_read = min(chunk_size, rsize - offset)
                    buf = self._read_bytes(rbase + offset, to_read)
                    bytes_scanned += to_read
                    if buf:
                        pos = 0
                        while True:
                            idx = buf.find(needle, pos)
                            if idx == -1:
                                break
                            cand = rbase + offset + idx
                            if (cand & 0x7) == 0 and self._verify_candidate_car0(cand):
                                return _accept_mgr(cand - MGR_CARS_ARRAY)
                            pos = idx + 8
                    offset += max(1, to_read - 8) if to_read == chunk_size else to_read

        self.mgr_addr = None
        self.last_scan_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return None

    def _t(self, zh: str, en: str) -> str:
        return en if self.lang == "en" else zh

    def _require_manager_unlocked(self) -> int:
        if not self._is_process_alive_unlocked():
            self.attach(scan_now=True)
        if not self.handle:
            raise RuntimeError(
                self.last_error
                or self._t(
                    f"尚未连接到 {self.exe_name}，请先启动游戏！",
                    f"Not attached to {self.exe_name}. Please launch the game first!",
                )
            )
        if not self._validate_manager_unlocked():
            self._scan_for_manager_unlocked()
        if not self.mgr_addr:
            raise RuntimeError(
                self._t(
                    "已连接到游戏进程，但当前不在比赛/练习/排位赛的实时赛道界面（尚未检测到 ARaceSimManager）。"
                    "请先进入一场练习赛、排位赛或正赛后再操作！",
                    "Attached to game process, but no live on-track session (ARaceSimManager) was found. "
                    "Enter Practice, Qualifying, Sprint, Race, or Moments first!",
                )
            )
        return self.mgr_addr

    # ------------------------------------------------------------------
    # Zero-Save Live RAM Roster Resolution (reads directly from SessionSetupData!)
    # Works in Career, Custom Team, Moments ("精彩瞬间"), Race Replay — zero .sav needed!
    # ------------------------------------------------------------------
    def _read_fstring_unlocked(self, fstr_addr: int, max_chars: int = 96) -> str:
        """Read a UE5 FString {wchar_t* Data, int32 Num, int32 Max} safely from target RAM."""
        raw = self._read_bytes(fstr_addr, 16)
        if not raw:
            return ""
        data_ptr, num, cap = struct.unpack("<Qii", raw)
        if data_ptr <= 0x10000 or num <= 1 or num > max_chars or cap < num or cap > 4096:
            return ""
        wbytes = self._read_bytes(data_ptr, num * 2)
        if not wbytes:
            return ""
        try:
            text = wbytes.decode("utf-16-le", errors="ignore").split("\x00", 1)[0].strip()
        except Exception:
            return ""
        return clean_loc_text(text)

    def _get_live_roster_unlocked(
        self,
        mgr: int,
        car_count: int,
        player_team_idx: int,
        cars_blob: Optional[bytes] = None,
    ) -> Dict[int, Dict[str, Any]]:
        """Read the real live driver & team roster directly from SessionSetupData (+0x1B0) in RAM.
        Never polluted by unrelated .sav career files!"""
        sptr = self._read_u64(mgr + MGR_SESSION_DATA_PTR) or 0
        cache_key = (mgr, sptr, car_count, player_team_idx)
        if self._ram_roster_key == cache_key and self._ram_roster_cache:
            return self._ram_roster_cache

        roster: Dict[int, Dict[str, Any]] = {}
        ram_hits = 0
        overflow_ptr = 0
        if sptr > 0x10000:
            overflow_ptr = self._read_u64(sptr + SESSION_DRIVERS_OVERFLOW_PTR) or 0

        for idx in range(car_count):
            if cars_blob is not None and (idx + 1) * CAR_STRIDE <= len(cars_blob):
                base = idx * CAR_STRIDE
                ci = int(cars_blob[base + CAR_INDEX])
                team_slot = int(cars_blob[base + CAR_TEAM_SLOT_IDX])
                drv_slot = int(cars_blob[base + CAR_DRIVER_SLOT_IDX])
            else:
                caddr = mgr + MGR_CARS_ARRAY + idx * CAR_STRIDE
                ci = self._read_u8(caddr + CAR_INDEX)
                if ci is None:
                    ci = idx
                ts_val = self._read_u8(caddr + CAR_TEAM_SLOT_IDX)
                ds_val = self._read_u8(caddr + CAR_DRIVER_SLOT_IDX)
                team_slot = ts_val if ts_val is not None else (ci // 2)
                drv_slot = ds_val if ds_val is not None else ci

            if team_slot > 15:
                team_slot = ci // 2

            # 1. Read FTeamInfo from SessionSetupData + 0x40 + team_slot * 0xB0
            team_id = 0
            team_name = ""
            team_name_en = ""
            team_short = ""
            team_color = ""
            if sptr > 0x10000:
                t_addr = sptr + SESSION_TEAMS_OFF + team_slot * SESSION_TEAM_STRIDE
                tid_raw = self._read_u64(t_addr + TEAM_INFO_ID_OFF)
                if tid_raw is not None and 0 < tid_raw < 100000:
                    team_id = int(tid_raw)
                raw_tname = self._read_fstring_unlocked(t_addr + TEAM_INFO_NAME_OFF, max_chars=80)
                if team_id in TEAM_META and team_id != 32:
                    tm = TEAM_META[team_id]
                    team_name = tm["label"]
                    team_name_en = tm.get("label_en", tm["label"])
                    team_short = tm["short"]
                    team_color = tm["color"]
                elif raw_tname:
                    team_name = f"{raw_tname} (自定义)" if team_id == 32 else raw_tname
                    team_name_en = f"{raw_tname} (Custom)" if team_id == 32 else raw_tname
                    alnum = "".join(ch for ch in raw_tname.upper() if ch.isalnum())
                    team_short = (alnum[:3] if len(alnum) >= 2 else f"T{team_slot + 1}")
                    team_color = "#d4af37" if team_id == 32 else "#888888"
                elif team_id == 32:
                    tm = TEAM_META[32]
                    team_name, team_name_en, team_short, team_color = tm["label"], tm["label_en"], tm["short"], tm["color"]

            # 2. Read FDriverInfo from SessionSetupData + 0x7D8 + drv_slot * 0xB40 (or overflow heap)
            drv_name = ""
            drv_code = ""
            car_num = 0
            staff_id = 0
            if sptr > 0x10000:
                d_addr = 0
                if drv_slot < SESSION_DRIVERS_INLINE_MAX:
                    d_addr = sptr + SESSION_DRIVERS_OFF + drv_slot * SESSION_DRIVER_STRIDE
                elif overflow_ptr > 0x10000:
                    d_addr = overflow_ptr + (drv_slot - SESSION_DRIVERS_INLINE_MAX) * SESSION_DRIVER_STRIDE

                if d_addr > 0x10000:
                    sid_raw = self._read_u64(d_addr + DRV_INFO_STAFF_ID)
                    if sid_raw is not None and 0 < sid_raw < 10_000_000:
                        staff_id = int(sid_raw)
                    fn = self._read_fstring_unlocked(d_addr + DRV_INFO_FIRST_NAME, max_chars=64)
                    ln = self._read_fstring_unlocked(d_addr + DRV_INFO_LAST_NAME, max_chars=64)
                    code = self._read_fstring_unlocked(d_addr + DRV_INFO_CODE, max_chars=16)
                    cnum = self._read_i32(d_addr + DRV_INFO_CAR_NUM)
                    if cnum is not None and 1 <= cnum <= 99:
                        car_num = int(cnum)
                    if fn or ln:
                        drv_name = f"{fn} {ln}".strip()
                        drv_code = code.upper()[:4] if code else (ln[:3].upper() if ln else fn[:3].upper())
                        ram_hits += 1

            # 3. Fallback ONLY if SessionSetupData had empty strings (e.g. minimal mock)
            fb = DEFAULT_2024_ROSTER.get(ci, {})
            if not drv_name and self.roster_provider:
                try:
                    provided = self.roster_provider() or {}
                    if ci in provided:
                        fb = {**fb, **provided[ci]}
                except Exception:
                    pass
            if not drv_name:
                drv_name = fb.get("name", f"Car #{ci}")
            if not drv_code:
                drv_code = fb.get("code", f"C{ci:02d}")
            if not team_name:
                team_name = fb.get("team_name", f"Team #{team_slot + 1}")
            if not team_name_en:
                team_name_en = team_name.split(" ")[0] if " " in team_name else team_name
            if not team_short:
                team_short = fb.get("team_short", f"T{team_slot + 1}")
            if not team_color:
                team_color = fb.get("team_color", "#888888")
            if not car_num:
                car_num = int(fb.get("car_number", ci + 1))

            is_player = (team_slot == player_team_idx) if (0 <= player_team_idx <= 10) else False
            roster[ci] = {
                "name": drv_name,
                "code": drv_code,
                "staff_id": staff_id,
                "team_id": team_id,
                "team_slot": team_slot,
                "team_name": team_name,
                "team_name_en": team_name_en,
                "team_short": team_short,
                "team_color": team_color,
                "is_player": is_player,
                "car_number": car_num,
            }

        self._ram_roster_key = cache_key
        self._ram_roster_cache = roster
        self._ram_roster_source = "live_ram" if ram_hits > 0 else "fallback"
        return roster

    def _read_session_meta_unlocked(self, mgr: int, sptr_hint: Optional[int] = None) -> Tuple[int, int, int, int]:
        """Return (car_count, total_laps, session_stage, track_id) — cached per session!"""
        sptr = sptr_hint if sptr_hint is not None else (self._read_u64(mgr + MGR_SESSION_DATA_PTR) or 0)
        if self._session_meta_cache and self._session_meta_cache[0] == mgr and self._session_meta_cache[1] == sptr:
            return self._session_meta_cache[2]

        car_count = 20
        total_laps = 0
        stage = 6
        track_id = 0
        if sptr and sptr > 0x10000:
            # Read 0x5D5DC..0x5D60E (52 bytes) in ONE ReadProcessMemory call instead of 4!
            meta_buf = self._read_bytes(sptr + SESSION_TOTAL_LAPS, (SESSION_CAR_COUNT - SESSION_TOTAL_LAPS) + 2)
            if meta_buf and len(meta_buf) >= 0x31:
                tl = meta_buf[0]
                st = meta_buf[SESSION_WEEKEND_STAGE - SESSION_TOTAL_LAPS]
                tid = meta_buf[SESSION_TRACK_ID - SESSION_TOTAL_LAPS]
                cc = meta_buf[SESSION_CAR_COUNT - SESSION_TOTAL_LAPS]
                if 1 <= cc <= 22:
                    car_count = int(cc)
                total_laps = int(tl)
                stage = int(st)
                track_id = int(tid)
        else:
            car0 = mgr + MGR_CARS_ARRAY
            if (
                self._read_u64(car0 + 20 * CAR_STRIDE + CAR_VTABLE) == self.expected_vtable
                and self._read_u8(car0 + 20 * CAR_STRIDE + CAR_INDEX) == 20
                and self._read_u64(car0 + 21 * CAR_STRIDE + CAR_VTABLE) == self.expected_vtable
                and self._read_u8(car0 + 21 * CAR_STRIDE + CAR_INDEX) == 21
            ):
                car_count = 22
        res = (car_count, total_laps, stage, track_id)
        self._session_meta_cache = (mgr, sptr, res)
        return res

    def _read_car_best_lap_unlocked(
        self,
        mgr: int,
        car_idx: int,
        display_sim_time: float,
        timing_blob: Optional[bytes] = None,
    ) -> Dict[str, Any]:
        """Read FTimingManager best lap + completed laps count using bulk timing_blob & per-lap cache!"""
        c_off = car_idx * TIMING_CAR_STRIDE
        if timing_blob is not None and c_off + TIMING_CAR_STRIDE <= len(timing_blob):
            num_laps = struct.unpack_from("<i", timing_blob, c_off + TIMING_LAPS_BASE + TIMING_CAR_NUMLAPS)[0]
            best_data_ptr = struct.unpack_from("<Q", timing_blob, c_off + TIMING_BEST_ARRAY_DATA)[0]
            best_num = struct.unpack_from("<i", timing_blob, c_off + TIMING_BEST_ARRAY_NUM)[0]
        else:
            tm = mgr + MGR_TIMING_MGR
            block_base = tm + TIMING_LAPS_BASE + c_off
            num_laps = self._read_i32(block_base + TIMING_CAR_NUMLAPS) or 0
            best_data_ptr = self._read_u64(tm + c_off + TIMING_BEST_ARRAY_DATA) or 0
            best_num = self._read_i32(tm + c_off + TIMING_BEST_ARRAY_NUM) or 0

        if num_laps < 0 or num_laps > 100:
            num_laps = 0
        safe_best_num = best_num if 0 <= best_num <= 200 else 0

        cache_key = (mgr, car_idx)
        state_sig = (num_laps, safe_best_num, best_data_ptr)
        cached = self._timing_cache.get(cache_key)
        if cached is not None and cached[0] == state_sig:
            return cached[1]

        best_ms = 0
        best_race_time = 0.0
        best_entry_idx = -1

        if best_data_ptr > 0x10000 and 0 < safe_best_num <= 200:
            raw = self._read_bytes(best_data_ptr, safe_best_num * BEST_LAP_ENTRY_STRIDE)
            if raw:
                for k in range(safe_best_num - 1, -1, -1):
                    rtime, lms, _c = struct.unpack_from("<fiB", raw, k * BEST_LAP_ENTRY_STRIDE)
                    if rtime <= display_sim_time + 1.0 and lms > 0:
                        best_ms = int(lms)
                        best_race_time = float(rtime)
                        best_entry_idx = k
                        break

        last_lap_ms = 0
        if num_laps > 0:
            if timing_blob is not None and c_off + TIMING_LAPS_BASE + num_laps * TIMING_LAP_STRIDE <= len(timing_blob):
                raw_laps = memoryview(timing_blob)[c_off + TIMING_LAPS_BASE : c_off + TIMING_LAPS_BASE + num_laps * TIMING_LAP_STRIDE]
            else:
                block_base = mgr + MGR_TIMING_MGR + TIMING_LAPS_BASE + c_off
                raw_laps = self._read_bytes(block_base, num_laps * TIMING_LAP_STRIDE)  # type: ignore[assignment]
            if raw_laps:
                for k in range(num_laps - 1, -1, -1):
                    lms, _rtime, lstate = struct.unpack_from("<ifB", raw_laps, k * TIMING_LAP_STRIDE + 0x2C)
                    if lms > 0 and lstate == 1:
                        if last_lap_ms == 0:
                            last_lap_ms = int(lms)
                        if best_ms == 0 or lms < best_ms:
                            best_ms = int(lms)

        out = {
            "timing_laps": num_laps,
            "best_lap_ms": best_ms,
            "best_lap_str": format_ms(best_ms),
            "last_lap_ms": last_lap_ms,
            "last_lap_str": format_ms(last_lap_ms),
            "best_history_num": safe_best_num,
            "best_entry_idx": best_entry_idx,
            "best_race_time": best_race_time,
        }
        self._timing_cache[cache_key] = (state_sig, out)
        return out

    def _get_track_max_water_mm_unlocked(self, wm: int) -> float:
        if self._max_water_cache and self._max_water_cache[0] == wm:
            return self._max_water_cache[1]
        val = 8.0
        tptr = self._read_u64(wm + WEATHER_TRACK_DATA_PTR)
        if tptr and tptr > 0x10000:
            mm = self._read_f32(tptr + WEATHER_TRACK_MAX_WATER_MM)
            if mm is not None and math.isfinite(mm) and 1.0 <= mm <= 30.0:
                val = float(mm)
        self._max_water_cache = (wm, val)
        return val

    def _read_live_weather_unlocked(self, mgr: int, sim_time: float) -> Optional[Dict[str, Any]]:
        wm = mgr + MGR_WEATHER_MGR
        entry = self._read_bytes(wm + WEATHER_CURRENT_BASE, WEATHER_ENTRY_STRIDE)
        if not entry:
            return None
        rain = struct.unpack_from("<f", entry, 0x00)[0]
        water_norm = struct.unpack_from("<f", entry, 0x08)[0]
        air_t = struct.unpack_from("<f", entry, 0x10)[0]
        track_t = struct.unpack_from("<f", entry, 0x18)[0]
        wstate = entry[0x1D]
        dry_t = struct.unpack_from("<f", entry, 0x20)[0]
        rubber = struct.unpack_from("<f", entry, 0x24)[0]

        if not (math.isfinite(rain) and math.isfinite(water_norm) and math.isfinite(track_t)):
            return None

        max_mm = self._get_track_max_water_mm_unlocked(wm)
        water_mm = max(0.0, water_norm * max_mm)
        # Bulk read tail (0x481B0..0x481F8 = 72 bytes) in 1 single read!
        tail = self._read_bytes(wm + WEATHER_TIMELINE_COUNT, (WEATHER_PROGRESS - WEATHER_TIMELINE_COUNT) + 4)
        if tail and len(tail) >= (WEATHER_PROGRESS - WEATHER_TIMELINE_COUNT) + 4:
            cnt = struct.unpack_from("<i", tail, 0)[0]
            prog = struct.unpack_from("<f", tail, WEATHER_PROGRESS - WEATHER_TIMELINE_COUNT)[0]
        else:
            cnt = 0
            prog = 0.0
        w_en, w_zh, _ = WEATHER_STATES.get(wstate, (f"State{wstate}", f"天气({wstate})", rain))
        return {
            "timeline_count": cnt,
            "progress": round(float(prog), 4),
            "max_water_mm": round(max_mm, 1),
            "weather_state": int(wstate),
            "weather_en": w_en,
            "weather_zh": w_zh,
            "rain": round(max(0.0, float(rain)), 3),
            "water_on_track": round(water_mm, 2),
            "water_norm": round(max(0.0, float(water_norm)), 3),
            "ambient_temp": round(float(air_t), 1),
            "track_temp": round(float(track_t), 1),
            "time_until_dry": round(float(dry_t), 1),
            "rubber_on_track": round(float(rubber), 3),
        }

    def _read_car_tyre_inventory_unlocked(
        self,
        mgr: int,
        car_idx: int,
        alloc_mgr_hint: Optional[int] = None,
        alloc_table_blob: Optional[bytes] = None,
        sig_hint: Optional[Tuple[int, int, int]] = None,
    ) -> List[Dict[str, Any]]:
        """Read a car's live FCarTyreAllocation TArray<FTyreSet> from RAM (cached unless pit/tyre state changes!)."""
        now = time.time()
        if sig_hint is not None:
            ck = (mgr, car_idx)
            cached = self._tyre_inv_cache.get(ck)
            if cached is not None and cached[0] == sig_hint and (now - cached[1]) < 6.0:
                return cached[2]

        alloc_mgr = alloc_mgr_hint if alloc_mgr_hint is not None else (self._read_u64(mgr + MGR_TYRE_ALLOC_PTR) or 0)
        if not alloc_mgr or alloc_mgr <= 0x10000:
            return []

        slot_off = (car_idx + 14) * TYRE_ALLOC_STRIDE
        if alloc_table_blob is not None and slot_off + 12 <= len(alloc_table_blob):
            data_ptr, num = struct.unpack_from("<Qi", alloc_table_blob, slot_off)
        else:
            alloc = alloc_mgr + slot_off
            data_ptr = self._read_u64(alloc + TYRE_ALLOC_DATA_OFF) or 0
            num = self._read_i32(alloc + TYRE_ALLOC_NUM_OFF) or 0

        if not data_ptr or data_ptr <= 0x10000 or num <= 0 or num > 40:
            return []
        raw = self._read_bytes(data_ptr, num * TYRE_SET_STRIDE)
        if not raw:
            return []
        sets: List[Dict[str, Any]] = []
        for i in range(num):
            off = i * TYRE_SET_STRIDE
            set_id = raw[off]
            compound = raw[off + 1]
            if compound > 4:
                continue
            w0, w1, w2, w3 = struct.unpack_from("<4f", raw, off + 4)
            if not (math.isfinite(w0) and math.isfinite(w1) and math.isfinite(w2) and math.isfinite(w3)):
                avg_w = 1.0
            else:
                avg_w = max(0.0, min(1.0, (w0 + w1 + w2 + w3) / 4.0))
            avail = raw[off + 0x18]
            sets.append({
                "index": i,
                "set_id": int(set_id),
                "compound": int(compound),
                "avg_wear": round(avg_w, 4),
                "avail": int(avail),  # 0=Available, 1=Locked, 2=Returned
                "addr": data_ptr + off,
            })
        if sig_hint is not None:
            self._tyre_inv_cache[(mgr, car_idx)] = (sig_hint, now, sets)
        return sets

    def get_status(self) -> Dict[str, Any]:
        with self.lock:
            alive = self._is_process_alive_unlocked()
            if not alive and self.handle:
                self._detach_unlocked()
            in_race = self._validate_manager_unlocked() if alive else False
            return {
                "attached": alive,
                "pid": self.pid,
                "exe_name": self.module_name or self.exe_name,
                "module_base": f"0x{self.module_base:X}" if self.module_base else None,
                "in_session": in_race,
                "manager_addr": f"0x{self.mgr_addr:X}" if self.mgr_addr else None,
                "last_scan_ms": self.last_scan_ms,
                "freeze_count": len(self.freezes),
                "override_count": len(self.strategy_overrides),
                "pit_order_count": len(self.pit_orders),
                "roster_source": self._ram_roster_source,
                "last_error": self.last_error,
            }

    def get_live_state(self, auto_attach: bool = True) -> Dict[str, Any]:
        """Return full live race snapshot using minimal bulk ReadProcessMemory & 0.45s dedup cache."""
        with self.lock:
            now = time.time()
            # Serve 0.45s cached snapshot when multiple UI clients (Overlay + Web + AI) poll concurrently
            if self._cached_snapshot is not None and (now - self._cached_snapshot_ts) < 0.45:
                return self._cached_snapshot

            if auto_attach and (
                not self._is_process_alive_unlocked()
                or (self.module_name.lower() == self.exe_name.lower() and self.module_size < 0x1000000)
            ):
                # Throttle CreateToolhelp32Snapshot to at most once every 4.0s when game is closed!
                if now - self._last_proc_probe_ts >= 4.0:
                    self._last_proc_probe_ts = now
                    self.attach(scan_now=True)
            elif auto_attach and self.handle and not self._validate_manager_unlocked():
                # Gentle 5.0s bounded scan while in main menu / HQ (zero game stutter!)
                if now - self.last_scan_time >= 5.0:
                    self._scan_for_manager_unlocked(thorough=False)

            alive = self._is_process_alive_unlocked()
            if not alive and self.handle:
                self._detach_unlocked()

            if not alive or not self.mgr_addr:
                res_empty = {"status": self.get_status(), "session": None}
                self._cached_snapshot = res_empty
                self._cached_snapshot_ts = now
                return res_empty

            mgr = self.mgr_addr
            # 1. Bulk-read manager low header (0x178..0x768 = 1,520 bytes) in ONE syscall!
            hdr_low = self._read_bytes(mgr + MGR_TYRE_ALLOC_PTR, (MGR_SAFETY_CAR_STATE - MGR_TYRE_ALLOC_PTR) + 4)
            if not hdr_low:
                self.mgr_addr = None
                return {"status": self.get_status(), "session": None}
            alloc_mgr_ptr = struct.unpack_from("<Q", hdr_low, 0)[0]
            sptr = struct.unpack_from("<Q", hdr_low, MGR_SESSION_DATA_PTR - MGR_TYRE_ALLOC_PTR)[0]
            flags_val = struct.unpack_from("<I", hdr_low, MGR_RACE_EVENT_FLAGS - MGR_TYRE_ALLOC_PTR)[0]
            sc_state = hdr_low[MGR_SAFETY_CAR_STATE - MGR_TYRE_ALLOC_PTR]

            car_count, total_laps, stage_code, track_id = self._read_session_meta_unlocked(mgr, sptr_hint=sptr)

            # 2. Bulk-read all car structs in ONE ReadProcessMemory call (~95 KB) & validate vtables in-place!
            cars_blob = self._read_bytes(mgr + MGR_CARS_ARRAY, car_count * CAR_STRIDE)
            if not cars_blob or len(cars_blob) < 2 * CAR_STRIDE:
                self.mgr_addr = None
                return {"status": self.get_status(), "session": None}
            vt0 = struct.unpack_from("<Q", cars_blob, CAR_VTABLE)[0]
            vt1 = struct.unpack_from("<Q", cars_blob, CAR_STRIDE + CAR_VTABLE)[0]
            if vt0 != self.expected_vtable or cars_blob[CAR_INDEX] != 0 or vt1 != self.expected_vtable or cars_blob[CAR_STRIDE + CAR_INDEX] != 1:
                self.mgr_addr = None
                self._invalidate_live_caches_unlocked(full=True)
                return {"status": self.get_status(), "session": None}

            # 3. Bulk-read SimTime / PlayerTeamIndex block (0x99ACA8..0x99AF30 = 648 bytes) in ONE syscall!
            sim_hdr = self._read_bytes(mgr + MGR_PLAYER_TEAM_INDEX, (MGR_DISPLAY_SIM_TIME - MGR_PLAYER_TEAM_INDEX) + 8)
            if sim_hdr and len(sim_hdr) >= (MGR_DISPLAY_SIM_TIME - MGR_PLAYER_TEAM_INDEX) + 4:
                player_team_idx = sim_hdr[0]
                sim_time = struct.unpack_from("<f", sim_hdr, MGR_SIM_TIME - MGR_PLAYER_TEAM_INDEX)[0]
                disp_time = struct.unpack_from("<f", sim_hdr, MGR_DISPLAY_SIM_TIME - MGR_PLAYER_TEAM_INDEX)[0] or sim_time
            else:
                player_team_idx = 0
                sim_time = 0.0
                disp_time = 0.0

            # 4. Bulk-read RaceControl block (0xA04578..0xA04CD8 = 1,888 bytes) in ONE syscall!
            rc_blob = self._read_bytes(mgr + MGR_RACE_CONTROL, RC_VSC_ENDING + 4)
            if rc_blob and len(rc_blob) > RC_VSC_ENDING:
                force_sc = bool(rc_blob[RC_FORCE_SAFETY_CAR])
                force_vsc = bool(rc_blob[RC_FORCE_VSC])
                force_rf = bool(rc_blob[RC_FORCE_RED_FLAG])
                rc_state = int(rc_blob[RC_STATE])
                vsc_ending = bool(rc_blob[RC_VSC_ENDING])
            else:
                force_sc = force_vsc = force_rf = vsc_ending = False
                rc_state = 0

            # 5. Bulk-read FTimingManager for all cars in ONE syscall (~133 KB)!
            timing_blob = self._read_bytes(mgr + MGR_TIMING_MGR, car_count * TIMING_CAR_STRIDE)

            # Optional bulk-read of TyreAlloc headers if any car's tyre inventory cache needs refresh
            alloc_table_blob: Optional[bytes] = None
            if alloc_mgr_ptr and alloc_mgr_ptr > 0x10000:
                need_alloc_table = False
                for idx in range(car_count):
                    b0 = idx * CAR_STRIDE
                    ci0 = cars_blob[b0 + CAR_INDEX]
                    sig0 = (cars_blob[b0 + CAR_ACTIVE_TYRE_ID], cars_blob[b0 + CAR_PIT_STOPS_COUNT], cars_blob[b0 + CAR_PIT_STATE])
                    c_entry = self._tyre_inv_cache.get((mgr, ci0))
                    if c_entry is None or c_entry[0] != sig0 or (now - c_entry[1]) >= 6.0:
                        need_alloc_table = True
                        break
                if need_alloc_table:
                    alloc_table_blob = self._read_bytes(alloc_mgr_ptr, (car_count + 14) * TYRE_ALLOC_STRIDE)

            stage_en, stage_zh = LIVE_SESSION_STAGE.get(stage_code, (f"Stage{stage_code}", f"阶段 {stage_code}"))
            track_raw = TRACK_ID_MAP.get(track_id, "")
            track_name = TRACK_NAMES_ZH.get(track_raw, track_raw) if track_raw else ""
            track_name_en = TRACK_NAMES_EN.get(track_raw, track_raw) if track_raw else ""
            is_quali_or_practice = stage_code in (0, 1, 2, 3, 4, 5, 8, 9, 10)

            active_flags = [
                {"bit": bit, "label": label, "label_en": EVENT_FLAGS_EN.get(bit, label)}
                for bit, label in EVENT_FLAGS_ZH.items()
                if flags_val & bit
            ]

            cars: List[Dict[str, Any]] = []
            max_lap = 0

            # Read live driver & team roster directly from SessionSetupData in RAM (cached per session!)
            roster = self._get_live_roster_unlocked(mgr, car_count, player_team_idx, cars_blob=cars_blob)
            status = {
                "attached": True,
                "pid": self.pid,
                "exe_name": self.module_name or self.exe_name,
                "module_base": f"0x{self.module_base:X}" if self.module_base else None,
                "in_session": True,
                "manager_addr": f"0x{mgr:X}",
                "last_scan_ms": self.last_scan_ms,
                "freeze_count": len(self.freezes),
                "override_count": len(self.strategy_overrides),
                "pit_order_count": len(self.pit_orders),
                "roster_source": self._ram_roster_source,
                "last_error": self.last_error,
            }

            for idx in range(car_count):
                base = idx * CAR_STRIDE
                ci = cars_blob[base + CAR_INDEX]
                active = bool(cars_blob[base + CAR_ACTIVE])
                speed_ms = struct.unpack_from("<f", cars_blob, base + CAR_SPEED)[0]
                next_node = struct.unpack_from("<i", cars_blob, base + CAR_NEXT_TRACK_NODE)[0]
                fuel = struct.unpack_from("<f", cars_blob, base + CAR_FUEL)[0]
                eng_t = struct.unpack_from("<f", cars_blob, base + CAR_ENGINE_TEMP)[0]
                brk_t = struct.unpack_from("<f", cars_blob, base + CAR_BRAKE_TEMP)[0]
                pos0 = cars_blob[base + CAR_RACE_POSITION]
                lap = struct.unpack_from("<i", cars_blob, base + CAR_LAP_COUNT)[0]
                if lap > max_lap:
                    max_lap = lap
                comp_state = cars_blob[base + CAR_COMPLETE_STATE]
                drs_state = cars_blob[base + CAR_DRS_STATE]
                ers_raw = struct.unpack_from("<f", cars_blob, base + CAR_ERS_CHARGE)[0]
                pit_state = cars_blob[base + CAR_PIT_STATE]
                pit_new_tyre = cars_blob[base + CAR_PIT_NEW_TYRE_ID]
                pit_stops = cars_blob[base + CAR_PIT_STOPS_COUNT]
                tyre_id = cars_blob[base + CAR_ACTIVE_TYRE_ID]
                tyre_comp = cars_blob[base + CAR_TYRE_COMPOUND]

                # Per-car live driving strategy bytes (0xEF0..0xEF8)
                strat_fuel = cars_blob[base + CAR_STRAT_FUEL]
                strat_tyre = cars_blob[base + CAR_STRAT_TYRE]
                strat_ers = cars_blob[base + CAR_STRAT_ERS]
                strat_ers_assist = bool(cars_blob[base + CAR_STRAT_ERS_ASSIST])
                strat_overtake = cars_blob[base + CAR_STRAT_OVERTAKE]
                strat_defence = cars_blob[base + CAR_STRAT_DEFENCE]
                strat_clean_air = bool(cars_blob[base + CAR_STRAT_AVOID_DIRTY_AIR])
                strat_avoid_kerbs = bool(cars_blob[base + CAR_STRAT_AVOID_KERBS])
                strat_allow_tm = bool(cars_blob[base + CAR_STRAT_ALLOW_TM_PAST])

                inv = self._read_car_tyre_inventory_unlocked(
                    mgr,
                    ci,
                    alloc_mgr_hint=alloc_mgr_ptr,
                    alloc_table_blob=alloc_table_blob,
                    sig_hint=(tyre_id, pit_stops, pit_state),
                )
                tyre_avail = {str(k): 0 for k in range(5)}
                pit_target_comp = None
                for ts in inv:
                    if ts["avail"] == 0 and ts["set_id"] != tyre_id:
                        tyre_avail[str(ts["compound"])] = tyre_avail.get(str(ts["compound"]), 0) + 1
                    if ts["set_id"] == tyre_id and tyre_comp > 4:
                        tyre_comp = ts["compound"]
                    if pit_new_tyre != 0xFF and ts["set_id"] == pit_new_tyre:
                        pit_target_comp = ts["compound"]
                if tyre_comp > 4:
                    tyre_comp = 2  # Soft fallback
                comp_en, comp_zh, comp_col = WEEKEND_TYRE_TYPE.get(tyre_comp, ("Soft", "软胎 (S)", "#e10600"))

                tyre_conds = []
                tyre_temps = []
                for surf_o, _carc_o, cond_o in CAR_TYRE_OFFSETS:
                    stemp = struct.unpack_from("<f", cars_blob, base + surf_o)[0]
                    cond = struct.unpack_from("<f", cars_blob, base + cond_o)[0]
                    tyre_temps.append(stemp)
                    tyre_conds.append(max(0.0, min(100.0, cond * 100.0)))

                dmg = {k: int(cars_blob[base + off]) for k, off in CAR_DAMAGE_OFFSETS.items()}
                wanted_inc = cars_blob[base + CAR_WANTED_INCIDENT]
                active_inc = cars_blob[base + CAR_ACTIVE_INCIDENT]

                timing = self._read_car_best_lap_unlocked(mgr, ci, disp_time, timing_blob=timing_blob)
                drv = roster.get(ci, {})

                car_freezes = {
                    fld: val
                    for (fci, fld), val in self.freezes.items()
                    if fci == ci
                }
                car_overrides = dict(self.strategy_overrides.get(ci, {}))
                car_pit_order = dict(self.pit_orders[ci]) if ci in self.pit_orders else None

                cars.append({
                    "car_index": int(ci),
                    "driver_name": drv.get("name", f"Car #{ci}"),
                    "driver_code": drv.get("code", f"C{ci:02d}"),
                    "car_number": drv.get("car_number", ci + 1),
                    "team_name": drv.get("team_name", f"Team #{ci // 2 + 1}"),
                    "team_name_en": drv.get("team_name_en", drv.get("team_name", f"Team #{ci // 2 + 1}")),
                    "team_short": drv.get("team_short", f"T{ci // 2 + 1}"),
                    "team_color": drv.get("team_color", "#888888"),
                    "is_player": bool(drv.get("is_player", False)),
                    "active": active,
                    "race_position": int(pos0) + 1,
                    "lap_count": int(lap),
                    "speed_kph": round(max(0.0, float(speed_ms)) * 3.6, 1),
                    "next_track_node": int(next_node),
                    "race_complete_state": int(comp_state),
                    "race_complete_en": RACE_COMPLETE_STATE.get(comp_state, ("Racing", ""))[0],
                    "race_complete_zh": RACE_COMPLETE_STATE.get(comp_state, ("", "未知"))[1],
                    "fuel": round(max(0.0, float(fuel)), 2),
                    "engine_temp": round(float(eng_t), 1),
                    "brake_temp": round(float(brk_t), 1),
                    "ers_pct": round(max(0.0, min(100.0, float(ers_raw) * 100.0)), 1),
                    "tyre_id": int(tyre_id),
                    "tyre_compound": int(tyre_comp),
                    "tyre_compound_en": comp_en,
                    "tyre_compound_zh": comp_zh,
                    "tyre_compound_color": comp_col,
                    "tyre_avail": tyre_avail,
                    "tyre_pct": round(min(tyre_conds), 1),
                    "tyre_fl": round(tyre_conds[0], 1),
                    "tyre_fr": round(tyre_conds[1], 1),
                    "tyre_rl": round(tyre_conds[2], 1),
                    "tyre_rr": round(tyre_conds[3], 1),
                    "tyre_temp": round(sum(tyre_temps) / 4.0, 1),
                    "pit_state": int(pit_state),
                    "pit_state_en": PIT_STOP_STATE.get(pit_state, (f"State{pit_state}", ""))[0],
                    "pit_state_zh": PIT_STOP_STATE.get(pit_state, ("None", f"状态{pit_state}"))[1],
                    "pit_stops_count": int(pit_stops),
                    "pit_new_tyre_id": int(pit_new_tyre),
                    "pit_target_compound": pit_target_comp,
                    "pit_order": car_pit_order,
                    "drs_state": int(drs_state),
                    "drs_state_en": DRS_STATE.get(drs_state, ("Disabled", ""))[0],
                    "drs_state_zh": DRS_STATE.get(drs_state, ("Disabled", "关闭"))[1],
                    "strategy": {
                        "fuel_strategy": int(strat_fuel),
                        "fuel_en": FUEL_STRATEGY.get(strat_fuel, (str(strat_fuel), ""))[0],
                        "fuel_zh": FUEL_STRATEGY.get(strat_fuel, ("", str(strat_fuel)))[1],
                        "tyre_strategy": int(strat_tyre),
                        "tyre_en": TYRE_WEAR_STRATEGY.get(strat_tyre, (str(strat_tyre), ""))[0],
                        "tyre_zh": TYRE_WEAR_STRATEGY.get(strat_tyre, ("", str(strat_tyre)))[1],
                        "ers_strategy": int(strat_ers),
                        "ers_en": ERS_STRATEGY.get(strat_ers, (str(strat_ers), ""))[0],
                        "ers_zh": ERS_STRATEGY.get(strat_ers, ("", str(strat_ers)))[1],
                        "ers_assist": strat_ers_assist,
                        "overtake_strategy": int(strat_overtake),
                        "overtake_en": OVERTAKE_STRATEGY.get(strat_overtake, (str(strat_overtake), ""))[0],
                        "overtake_zh": OVERTAKE_STRATEGY.get(strat_overtake, ("", str(strat_overtake)))[1],
                        "defence_strategy": int(strat_defence),
                        "defence_en": DEFENCE_STRATEGY.get(strat_defence, (str(strat_defence), ""))[0],
                        "defence_zh": DEFENCE_STRATEGY.get(strat_defence, ("", str(strat_defence)))[1],
                        "avoid_dirty_air": strat_clean_air,
                        "avoid_kerbs": strat_avoid_kerbs,
                        "allow_teammate_past": strat_allow_tm,
                    },
                    "strategy_overrides": car_overrides,
                    "has_override": bool(car_overrides or car_pit_order),
                    "damage": dmg,
                    "wanted_incident": int(wanted_inc),
                    "wanted_incident_en": RACING_INCIDENT.get(wanted_inc, ("None", ""))[0],
                    "wanted_incident_zh": RACING_INCIDENT.get(wanted_inc, ("", "无"))[1],
                    "active_incident": int(active_inc),
                    "active_incident_en": RACING_INCIDENT.get(active_inc, ("None", ""))[0],
                    "active_incident_zh": RACING_INCIDENT.get(active_inc, ("", "无"))[1],
                    "best_lap_ms": timing["best_lap_ms"],
                    "best_lap_str": timing["best_lap_str"],
                    "last_lap_ms": timing["last_lap_ms"],
                    "last_lap_str": timing["last_lap_str"],
                    "timing_laps": timing["timing_laps"],
                    "can_edit_best_lap": timing["best_history_num"] > 0 or timing["timing_laps"] > 0,
                    "freezes": car_freezes,
                })

            cars.sort(key=lambda c: (c["race_position"], c["car_index"]))
            weather = self._read_live_weather_unlocked(mgr, sim_time)
            pcar = next((c for c in cars if c["is_player"]), None)

            snapshot = {
                "status": status,
                "session": {
                    "car_count": car_count,
                    "total_laps": total_laps,
                    "current_lap": max(1, max_lap + 1) if total_laps > 0 else max_lap,
                    "stage_code": stage_code,
                    "stage_en": stage_en,
                    "stage_zh": stage_zh,
                    "track_id": int(track_id),
                    "track_name": track_name,
                    "track_name_en": track_name_en,
                    "player_team_name": pcar["team_name"] if pcar else "",
                    "player_team_name_en": pcar["team_name_en"] if pcar else "",
                    "player_team_color": pcar["team_color"] if pcar else "#e10600",
                    "roster_source": self._ram_roster_source,
                    "is_quali_or_practice": is_quali_or_practice,
                    "player_team_index": int(player_team_idx),
                    "sim_time": round(float(sim_time), 2),
                    "race_event_flags": int(flags_val),
                    "active_flags": active_flags,
                    "safety_car_state": int(sc_state),
                    "safety_car_state_en": SAFETY_CAR_STATE.get(sc_state, ("None", ""))[0],
                    "safety_car_state_zh": SAFETY_CAR_STATE.get(sc_state, ("None", "无安全车"))[1],
                    "force_sc": force_sc,
                    "force_vsc": force_vsc,
                    "force_red_flag": force_rf,
                    "rc_state": int(rc_state),
                    "vsc_ending": vsc_ending,
                    "weather": weather,
                    "cars": cars,
                },
            }
            self._cached_snapshot = snapshot
            self._cached_snapshot_ts = now
            return snapshot

    # ------------------------------------------------------------------
    # Live Real-Time Actions (Takes effect IMMEDIATELY in game memory!)
    # ------------------------------------------------------------------
    def trigger_race_control(self, action: str, red_flag_skip_sec: Optional[float] = None) -> Dict[str, Any]:
        """Trigger official live Red Flag / Safety Car / VSC / Green Flag directly via FRaceControl."""
        with self.lock:
            mgr = self._require_manager_unlocked()
            rc = mgr + MGR_RACE_CONTROL

            if action == "red_flag":
                if red_flag_skip_sec is not None:
                    self._write_f32(rc + RC_RED_FLAG_SKIP, max(30.0, float(red_flag_skip_sec)))
                # Official live debug flag polled every tick at 0x1422B82C5 -> triggers full Red Flag!
                self._write_u8(rc + RC_FORCE_RED_FLAG, 1)
                msg = self._t(
                    "🟥 已实时触发【红旗】！游戏将在下一帧立刻出示红旗并召回所有赛车进维修区。",
                    "🟥 Live RED FLAG triggered! All cars will return to the pit lane on the next tick.",
                )

            elif action == "safety_car":
                # Clear VSC trigger first, then set official bForceSafetyCar = 1 (0x1422B8346)
                self._write_u8(rc + RC_FORCE_VSC, 0)
                self._write_u8(rc + RC_FORCE_SAFETY_CAR, 1)
                msg = self._t(
                    "🟨 已实时召唤【实体安全车 (SC)】！安全车将立刻从维修区驶出并触发官方广播。",
                    "🟨 Live SAFETY CAR (SC) deployed! The Safety Car is exiting the pit lane now.",
                )

            elif action == "end_safety_car":
                # Release force lock & transition SafetyCarState to ReadyToEnd (6) so SC pits this lap!
                self._write_u8(rc + RC_FORCE_SAFETY_CAR, 0)
                cur_sc = self._read_u8(mgr + MGR_SAFETY_CAR_STATE) or 0
                if cur_sc in (1, 2, 3, 4, 5):
                    self._write_u8(mgr + MGR_SAFETY_CAR_STATE, 6)
                msg = self._t(
                    "🏁 已指令安全车【本圈撤回】！",
                    "🏁 Safety Car commanded to come IN THIS LAP!",
                )

            elif action == "vsc":
                # Official bForceVSC = 1 (0x1422B8545 -> calls FRaceControl::StartVSC!)
                self._write_u8(rc + RC_FORCE_SAFETY_CAR, 0)
                self._write_u8(rc + RC_FORCE_VSC, 1)
                msg = self._t(
                    "🟧 已实时召唤【虚拟安全车 (VSC)】！",
                    "🟧 Live VIRTUAL SAFETY CAR (VSC) deployed!",
                )

            elif action == "end_vsc":
                # Clearing bForceVSC while VSC active triggers official VSC Ending countdown (0x1422B858D)!
                self._write_u8(rc + RC_FORCE_VSC, 0)
                sim_t = self._read_f32(mgr + MGR_SIM_TIME) or 0.0
                self._write_u8(rc + RC_VSC_ENDING, 1)
                self._write_f32(rc + RC_VSC_END_TIME, sim_t + 3.0)
                msg = self._t(
                    "🟩 已触发【虚拟安全车即将结束】倒计时！",
                    "🟩 VSC Ending countdown triggered!",
                )

            elif action == "double_yellow":
                flags = self._read_u32(mgr + MGR_RACE_EVENT_FLAGS) or 0
                self._write_u32(mgr + MGR_RACE_EVENT_FLAGS, flags | EVENT_FLAGS["DoubleYellowFlag"])
                msg = self._t(
                    "⚠️ 已实时出示【双黄旗】！",
                    "⚠️ Live DOUBLE YELLOW FLAG deployed!",
                )

            elif action == "green_flag":
                self._write_u8(rc + RC_FORCE_SAFETY_CAR, 0)
                self._write_u8(rc + RC_FORCE_VSC, 0)
                self._write_u8(rc + RC_FORCE_RED_FLAG, 0)
                self._write_u8(mgr + MGR_SAFETY_CAR_STATE, 0)
                flags = self._read_u32(mgr + MGR_RACE_EVENT_FLAGS) or 0
                clear_mask = (
                    EVENT_FLAGS["SafetyCarRequested"]
                    | EVENT_FLAGS["SafetyCarOnTrack"]
                    | EVENT_FLAGS["SafetyCarOut"]
                    | EVENT_FLAGS["VirtualSafetyCar"]
                    | EVENT_FLAGS["StillYellowFlag"]
                    | EVENT_FLAGS["WavedYellowFlag"]
                    | EVENT_FLAGS["DoubleYellowFlag"]
                    | EVENT_FLAGS["YellowRedFlag"]
                    | EVENT_FLAGS["RedFlag"]
                )
                self._write_u32(mgr + MGR_RACE_EVENT_FLAGS, flags & (~clear_mask))
                msg = self._t(
                    "🟩 已实时清除所有赛会旗帜，恢复绿旗！",
                    "🟩 All flags cleared — GREEN FLAG restored!",
                )
            else:
                raise ValueError(self._t(f"未知的实时赛会指令: {action}", f"Unknown live race control action: {action}"))

            return {"ok": True, "message": msg}

    def trigger_car_incident(
        self,
        car_index: int,
        mode: str = "crash_dnf",
        add_damage: bool = True,
        cascade: str = "none",
    ) -> Dict[str, Any]:
        """Trigger real-time on-track Spin / Lockup / RunWide / Severe Crash / Clear on a car."""
        with self.lock:
            mgr = self._require_manager_unlocked()
            car_count, _, _, _ = self._read_session_meta_unlocked(mgr)
            if car_index < 0 or car_index >= car_count:
                raise ValueError(f"无效的 CarIndex: {car_index}")

            car = mgr + MGR_CARS_ARRAY + car_index * CAR_STRIDE
            sim_t = self._read_f32(mgr + MGR_SIM_TIME) or 0.0
            next_node = self._read_i32(car + CAR_NEXT_TRACK_NODE) or 0

            player_team_idx = self._read_u8(mgr + MGR_PLAYER_TEAM_INDEX) or 0
            drv_name = self._get_live_roster_unlocked(mgr, car_count, player_team_idx).get(car_index, {}).get("name", f"Car #{car_index}")

            if mode == "spin":
                # Live on-track Spin physics (0x14230AC06 checks +0xF38 == 1 & +0xF39 == 0)
                self._write_u8(car + CAR_ACTIVE_INCIDENT, 0)
                self._write_i32(car + CAR_INCIDENT_NODE_ID, next_node)
                self._write_u8(car + CAR_WANTED_INCIDENT, 1)
                msg = self._t(
                    f"🌀 已向 {drv_name} 注入实时【打滑失控 (Spin)】！赛车将在当前高速弯立刻失控旋转。",
                    f"🌀 Live SPIN injected for {drv_name}!",
                )

            elif mode == "lockup":
                # Live on-track Lockup physics (0x14230A2FB checks +0xF38 == 2 & +0xF39 == 0)
                self._write_u8(car + CAR_ACTIVE_INCIDENT, 0)
                self._write_i32(car + CAR_INCIDENT_NODE_ID, next_node)
                self._write_u8(car + CAR_WANTED_INCIDENT, 2)
                msg = self._t(
                    f"🔥 已向 {drv_name} 注入实时【严重锁死 (Lockup)】！",
                    f"🔥 Live LOCKUP injected for {drv_name}!",
                )

            elif mode == "run_wide":
                # Live on-track Run Wide physics (0x14230A458 checks +0xF38 == 3 & +0xF39 == 0)
                self._write_u8(car + CAR_ACTIVE_INCIDENT, 0)
                self._write_i32(car + CAR_INCIDENT_NODE_ID, next_node)
                self._write_u8(car + CAR_WANTED_INCIDENT, 3)
                msg = self._t(
                    f"↪️ 已向 {drv_name} 注入实时【冲出赛道 (Run Wide)】！",
                    f"↪️ Live RUN WIDE injected for {drv_name}!",
                )

            elif mode in ("crash", "crash_dnf"):
                # Direct barrier-crash state (matches 0x1422501F6..0x142250217)
                self._write_f32(car + CAR_SPEED, 0.0)
                self._write_u8(car + CAR_WANTED_INCIDENT, 0)
                self._write_u8(car + CAR_ACTIVE_INCIDENT, 4)  # ERacingIncident::Crash
                self._write_i32(car + CAR_INCIDENT_NODE_ID, next_node)
                self._write_f32(car + CAR_INCIDENT_SIM_TIME, sim_t)
                self._write_f32(car + CAR_INCIDENT_IMPACT_SPD, 38.0)
                self._write_i32(car + CAR_RECOVERY_STATE, 0)
                self._write_u8(car + CAR_HAS_LEFT_TRACK, 1)
                if add_damage:
                    self._write_u8(car + CAR_DAMAGE_OFFSETS["front_wing"], 3)
                    self._write_u8(car + CAR_DAMAGE_OFFSETS["suspension"], 3)
                    self._write_u8(car + CAR_DAMAGE_OFFSETS["body"], 2)
                    self._write_u8(car + CAR_DAMAGE_OFFSETS["sidepods"], 2)
                if mode == "crash_dnf":
                    self._write_u8(car + CAR_COMPLETE_STATE, 3)  # DNF
                    msg = self._t(
                        f"💥 {drv_name} 已实时【严重撞车并退赛 (Crash + DNF)】！",
                        f"💥 Live CRASH + DNF triggered for {drv_name}!",
                    )
                else:
                    msg = self._t(
                        f"💥 {drv_name} 已实时【严重撞车停摆 (Crash)】！",
                        f"💥 Live CRASH triggered for {drv_name}!",
                    )

            elif mode == "clear":
                self._write_u8(car + CAR_WANTED_INCIDENT, 0)
                self._write_u8(car + CAR_ACTIVE_INCIDENT, 0)
                self._write_i32(car + CAR_RECOVERY_STATE, 0)
                self._write_u8(car + CAR_HAS_LEFT_TRACK, 0)
                self._write_u8(car + CAR_COMPLETE_STATE, 0)
                for off in CAR_DAMAGE_OFFSETS.values():
                    self._write_u8(car + off, 0)
                msg = self._t(
                    f"💚 已实时修复 {drv_name} 的所有车损与事故状态！",
                    f"💚 Repaired all damage & cleared incident for {drv_name}!",
                )
            else:
                raise ValueError(self._t(f"未知的事故模式: {mode}", f"Unknown incident mode: {mode}"))

            if cascade in ("safety_car", "red_flag", "vsc"):
                self.trigger_race_control(cascade)
                msg += self._t(f"（并同步触发了 {cascade.upper()}）", f" (+ triggered {cascade.upper()})")

            return {"ok": True, "message": msg}

    def update_car_live(self, car_index: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Directly write Fuel, 4-wheel Tyre Condition %, Tyre Temp, ERS %, and Aero Damage in RAM."""
        with self.lock:
            mgr = self._require_manager_unlocked()
            car_count, _, _, _ = self._read_session_meta_unlocked(mgr)
            if car_index < 0 or car_index >= car_count:
                raise ValueError(f"无效的 CarIndex: {car_index}")

            car = mgr + MGR_CARS_ARRAY + car_index * CAR_STRIDE
            self._write_car_fields_unlocked(car, payload)

            player_team_idx = self._read_u8(mgr + MGR_PLAYER_TEAM_INDEX) or 0
            drv_name = self._get_live_roster_unlocked(mgr, car_count, player_team_idx).get(car_index, {}).get("name", f"Car #{car_index}")
            return {
                "ok": True,
                "message": self._t(
                    f"⚡ 已实时修改 {drv_name} 的游戏内存数值！",
                    f"⚡ Live memory updated for {drv_name}!",
                ),
            }

    def _write_car_fields_unlocked(self, car_addr: int, payload: Dict[str, Any]) -> None:
        if "fuel" in payload and payload["fuel"] is not None:
            fuel = max(0.0, min(115.0, float(payload["fuel"])))
            self._write_f32(car_addr + CAR_FUEL, fuel)

        if "tyre_pct" in payload and payload["tyre_pct"] is not None:
            cond = max(0.0, min(1.0, float(payload["tyre_pct"]) / 100.0))
            for _s, _c, cond_o in CAR_TYRE_OFFSETS:
                self._write_f32(car_addr + cond_o, cond)

        for idx, key in enumerate(("tyre_fl", "tyre_fr", "tyre_rl", "tyre_rr")):
            if key in payload and payload[key] is not None:
                cond = max(0.0, min(1.0, float(payload[key]) / 100.0))
                self._write_f32(car_addr + CAR_TYRE_OFFSETS[idx][2], cond)

        if "tyre_temp" in payload and payload["tyre_temp"] is not None:
            temp = max(20.0, min(180.0, float(payload["tyre_temp"])))
            for surf_o, carc_o, _cond_o in CAR_TYRE_OFFSETS:
                self._write_f32(car_addr + surf_o, temp)
                self._write_f32(car_addr + carc_o, temp)

        if "ers_pct" in payload and payload["ers_pct"] is not None:
            ers = max(0.0, min(1.0, float(payload["ers_pct"]) / 100.0))
            self._write_f32(car_addr + CAR_ERS_CHARGE, ers)

        if "damage" in payload and isinstance(payload["damage"], dict):
            for part_key, off in CAR_DAMAGE_OFFSETS.items():
                if part_key in payload["damage"] and payload["damage"][part_key] is not None:
                    lvl = max(0, min(3, int(payload["damage"][part_key])))
                    self._write_u8(car_addr + off, lvl)

    def update_live_qualifying_lap(self, car_index: int, lap_time_input: Any) -> Dict[str, Any]:
        """Edit a car's live Best Lap in FTimingManager (0x9E3718) and trigger immediate leaderboard re-sort!"""
        with self.lock:
            mgr = self._require_manager_unlocked()
            car_count, _, _, _ = self._read_session_meta_unlocked(mgr)
            if car_index < 0 or car_index >= car_count:
                raise ValueError(f"无效的 CarIndex: {car_index}")

            new_ms = parse_lap_ms(lap_time_input)
            disp_time = self._read_f32(mgr + MGR_DISPLAY_SIM_TIME) or (self._read_f32(mgr + MGR_SIM_TIME) or 0.0)

            tm = mgr + MGR_TIMING_MGR
            best_data_ptr = self._read_u64(tm + car_index * TIMING_CAR_STRIDE + TIMING_BEST_ARRAY_DATA) or 0
            best_num = self._read_i32(tm + car_index * TIMING_CAR_STRIDE + TIMING_BEST_ARRAY_NUM) or 0

            updated_any = False
            if best_data_ptr > 0x10000 and 0 < best_num <= 200:
                # Update the latest PB entry so FTimingManager::GetCarBestLap (0x1422C8B20) returns new_ms!
                entry_addr = best_data_ptr + (best_num - 1) * BEST_LAP_ENTRY_STRIDE
                rtime = self._read_f32(entry_addr) or 0.0
                if rtime > disp_time:
                    self._write_f32(entry_addr, max(0.0, disp_time - 0.1))
                self._write_i32(entry_addr + 4, new_ms)
                updated_any = True

            # Also update the best completed lap inside Laps[] so SaveToDatabase & HUD stay 100% consistent!
            block_base = tm + TIMING_LAPS_BASE + car_index * TIMING_CAR_STRIDE
            num_laps = self._read_i32(block_base + TIMING_CAR_NUMLAPS) or 0
            if 0 < num_laps <= 100:
                best_k = -1
                min_ms = 1 << 30
                for k in range(num_laps):
                    laddr = block_base + k * TIMING_LAP_STRIDE
                    lms = self._read_i32(laddr + 0x2C) or 0
                    lstate = self._read_u8(laddr + 0x34) or 0
                    if lms > 0 and lstate == 1 and lms < min_ms:
                        min_ms = lms
                        best_k = k
                if best_k >= 0:
                    laddr = block_base + best_k * TIMING_LAP_STRIDE
                    self._write_i32(laddr + 0x2C, new_ms)
                    updated_any = True

            if not updated_any:
                raise RuntimeError(
                    self._t(
                        "该车手在本节排位/练习赛中尚未完成首个有效计时圈（内存中尚无圈速条目）。"
                        "请等该车手跑完第 1 个飞行圈后再实时改圈速，或赛后使用「排位成绩存档编辑」修改！",
                        "This driver has not set a valid timed lap in the current session yet. "
                        "Wait for 1 flying lap before editing live lap times.",
                    )
                )

            # Trigger ARaceSimManager's official live qualifying re-sort (0x1422897C0) & HUD refresh!
            self._write_u8(mgr + MGR_NEEDS_QUALI_RESORT, 1)
            self._write_u8(mgr + MGR_HUD_DIRTY_FLAG, 1)
            self._timing_cache.pop((mgr, car_index), None)
            self._invalidate_live_caches_unlocked()

            player_team_idx = self._read_u8(mgr + MGR_PLAYER_TEAM_INDEX) or 0
            drv_name = self._get_live_roster_unlocked(mgr, car_count, player_team_idx).get(car_index, {}).get("name", f"Car #{car_index}")
            return {
                "ok": True,
                "message": self._t(
                    f"⏱️ 已将 {drv_name} 的实时最快圈速改为 {format_ms(new_ms)}，并触发排位榜立即重排！",
                    f"⏱️ Set {drv_name}'s live best lap to {format_ms(new_ms)} & re-sorted leaderboard!",
                ),
            }

    def update_live_weather(
        self,
        weather_state: int,
        rain: float,
        water_on_track: float,
        track_temp: float,
        ambient_temp: float,
        duration_sec: int = 3600,
    ) -> Dict[str, Any]:
        """Overwrite FWeatherManager's 4 live 100-point curves + Forecast blocks + CurrentWeather
        so 3D rain, sky, track water mm, grip, HUD, and AI pit strategy ALL react immediately!"""
        with self.lock:
            mgr = self._require_manager_unlocked()
            wm = mgr + MGR_WEATHER_MGR

            max_mm = self._get_track_max_water_mm_unlocked(wm)
            rain_clamped = max(0.0, min(1.0, float(rain)))
            water_mm = max(0.0, min(max_mm, float(water_on_track)))
            water_norm = max(0.0, min(1.0, water_mm / max_mm))
            air_clamped = max(0.0, min(60.0, float(ambient_temp)))
            track_clamped = max(0.0, min(75.0, float(track_temp)))
            wstate_u8 = int(weather_state) & 0xFF

            # Determine current progress index (0..99) in the 100-float curves
            prog = self._read_f32(wm + WEATHER_PROGRESS)
            if prog is None or not math.isfinite(prog):
                prog = 0.0
            start_idx = max(0, min(98, int(prog * 99.0) - 1))
            n_pts = 100 - start_idx

            # 1. Overwrite all 4 live 100-float interpolation curves from current progress to session end!
            ok = True
            ok &= self._write_bytes(wm + WEATHER_CURVE_RAIN + start_idx * 4, struct.pack("<f", rain_clamped) * n_pts)
            ok &= self._write_bytes(wm + WEATHER_CURVE_WATER + start_idx * 4, struct.pack("<f", water_norm) * n_pts)
            ok &= self._write_bytes(wm + WEATHER_CURVE_AMBIENT + start_idx * 4, struct.pack("<f", air_clamped) * n_pts)
            ok &= self._write_bytes(wm + WEATHER_CURVE_TRACK + start_idx * 4, struct.pack("<f", track_clamped) * n_pts)
            if not ok:
                raise RuntimeError("写入实时天气曲线内存失败。")

            # 2. Overwrite Forecast WeatherState blocks ([wm + 0x20], stride 0x28, byte[0]=WeatherState)
            f_ptr = self._read_u64(wm + WEATHER_FORECAST_DATA)
            f_num = self._read_i32(wm + WEATHER_FORECAST_NUM) or 0
            cur_blk = self._read_i32(wm + WEATHER_CUR_BLOCK_IDX) or 0
            if f_ptr and f_ptr > 0x10000 and 0 < f_num <= 200:
                blk_start = max(0, min(f_num - 1, cur_blk))
                for k in range(blk_start, f_num):
                    self._write_u8(f_ptr + k * WEATHER_ENTRY_STRIDE, wstate_u8)

            # 3. Update live CurrentWeather struct (+0x228) immediately
            self._write_f32(wm + WEATHER_CURRENT_BASE + 0x00, rain_clamped)
            self._write_f32(wm + WEATHER_CURRENT_BASE + 0x08, water_norm)
            self._write_f32(wm + WEATHER_CURRENT_BASE + 0x10, air_clamped)
            self._write_f32(wm + WEATHER_CURRENT_BASE + 0x18, track_clamped)
            self._write_u8(wm + WEATHER_CURRENT_BASE + 0x1D, wstate_u8)

            # 4. Also sync the latest recorded history entry if present
            cnt = self._read_i32(wm + WEATHER_TIMELINE_COUNT) or 0
            if 0 < cnt <= 20000:
                last_off = wm + WEATHER_TIMELINE_OFF + (cnt - 1) * WEATHER_ENTRY_STRIDE
                self._write_f32(last_off + 0x00, rain_clamped)
                self._write_f32(last_off + 0x08, water_norm)
                self._write_f32(last_off + 0x10, air_clamped)
                self._write_f32(last_off + 0x18, track_clamped)
                self._write_u8(last_off + 0x1D, wstate_u8)

            # 5. Reset previous block & wetness state so next tick fires official sky/rain/wetness events!
            self._write_i32(wm + WEATHER_PREV_BLOCK_IDX, -1)
            self._write_u8(wm + WEATHER_PREV_WETNESS_LVL, 0xFF)

            w_en, w_zh, _ = WEATHER_STATES.get(wstate_u8, (str(wstate_u8), str(wstate_u8), 0))
            return {
                "ok": True,
                "message": self._t(
                    f"🌦️ 实时赛道天气已切换为：{w_zh}（降雨 {rain_clamped:.2f} / 积水 {water_mm:.1f} mm / 赛道 {track_clamped:.0f}°C）！",
                    f"🌦️ Live track weather updated: {w_en} (Rain {rain_clamped:.2f} / Water {water_mm:.1f} mm / Track {track_clamped:.0f}°C)!",
                ),
            }

    def apply_live_batch(self, preset: str) -> Dict[str, Any]:
        """One-click live batch presets affecting multiple cars immediately in RAM."""
        with self.lock:
            mgr = self._require_manager_unlocked()
            car_count, _, _, _ = self._read_session_meta_unlocked(mgr)
            player_team_idx = self._read_u8(mgr + MGR_PLAYER_TEAM_INDEX) or 0
            roster = self._get_live_roster_unlocked(mgr, car_count, player_team_idx)
            player_cars = [ci for ci in range(car_count) if roster.get(ci, {}).get("is_player")]
            ai_cars = [ci for ci in range(car_count) if ci not in player_cars]

            if preset == "player_god_mode":
                for ci in player_cars:
                    car = mgr + MGR_CARS_ARRAY + ci * CAR_STRIDE
                    self._write_car_fields_unlocked(car, {
                        "fuel": 110.0,
                        "tyre_pct": 100.0,
                        "tyre_temp": 95.0,
                        "ers_pct": 100.0,
                        "damage": {k: 0 for k in CAR_DAMAGE_OFFSETS},
                    })
                msg = self._t(
                    f"🛡️ 本队 {len(player_cars)} 辆赛车已实时拉满：110kg油 + 100%新胎95°C + 满ERS + 零车损！",
                    f"🛡️ Maxed {len(player_cars)} team car(s): 110kg Fuel + 100% Tyres 95°C + 100% ERS + Zero Damage!",
                )

            elif preset == "player_freeze_all":
                for ci in player_cars:
                    self.freezes[(ci, "fuel")] = 100.0
                    self.freezes[(ci, "tyre_pct")] = 100.0
                    self.freezes[(ci, "tyre_temp")] = 95.0
                    self.freezes[(ci, "ers_pct")] = 100.0
                    self.freezes[(ci, "no_damage")] = 1.0
                self._apply_freezes_once_unlocked()
                self._freeze_wake.set()
                msg = self._t(
                    f"🔒 已开启本队 {len(player_cars)} 辆赛车【全项无限锁定】（无限油 + 轮胎不磨损 + 最佳胎温 + 无限ERS + 无敌车损）！",
                    f"🔒 Froze ALL stats for {len(player_cars)} team car(s) (Infinite Fuel, Tyres, Optimal Temp, ERS & Invincible)!",
                )

            elif preset == "clear_all_freezes":
                self.freezes.clear()
                self._invalidate_live_caches_unlocked()
                msg = self._t("🔓 已解除全部实时数值锁定！", "🔓 Cleared all live value freezes!")

            elif preset == "ai_empty_fuel":
                for ci in ai_cars:
                    car = mgr + MGR_CARS_ARRAY + ci * CAR_STRIDE
                    self._write_car_fields_unlocked(car, {"fuel": 0.4})
                msg = self._t(
                    f"⛽ 已实时将 {len(ai_cars)} 辆对手赛车油量抽空至 0.4 kg！",
                    f"⛽ Drained fuel to 0.4 kg for all {len(ai_cars)} rival cars!",
                )

            elif preset == "ai_worn_tyres":
                for ci in ai_cars:
                    car = mgr + MGR_CARS_ARRAY + ci * CAR_STRIDE
                    self._write_car_fields_unlocked(car, {"tyre_pct": 5.0, "tyre_temp": 135.0})
                msg = self._t(
                    f"🔥 已实时将 {len(ai_cars)} 辆对手赛车轮胎降至 5% + 135°C 严重过热！",
                    f"🔥 Wore tyres to 5% + 135°C overheat for all {len(ai_cars)} rival cars!",
                )

            elif preset == "chaos_crash_sc":
                # Find top 2 running AI cars by live RacePosition
                running_ai = []
                for ci in ai_cars:
                    car = mgr + MGR_CARS_ARRAY + ci * CAR_STRIDE
                    st = self._read_u8(car + CAR_COMPLETE_STATE) or 0
                    pos = self._read_u8(car + CAR_RACE_POSITION) or 99
                    if st == 0:
                        running_ai.append((pos, ci))
                running_ai.sort()
                targets = [ci for _p, ci in running_ai[:2]]
                if not targets:
                    raise RuntimeError(self._t("没有正在赛道上行驶的对手赛车可触发撞车。", "No running rival cars available to crash."))
                for ci in targets:
                    self.trigger_car_incident(ci, mode="crash_dnf", add_damage=True)
                self.trigger_race_control("safety_car")
                names = [roster.get(c, {}).get("name", f"#{c}") for c in targets]
                msg = self._t(
                    f"🌪️ 实时大混乱：{', '.join(names)} 严重撞车退赛 + 实体安全车立刻出动！",
                    f"🌪️ Live Chaos: {', '.join(names)} crashed out (DNF) + Safety Car deployed!",
                )

            elif preset == "all_fresh_tyres":
                for ci in range(car_count):
                    car = mgr + MGR_CARS_ARRAY + ci * CAR_STRIDE
                    self._write_car_fields_unlocked(car, {"tyre_pct": 100.0, "tyre_temp": 95.0})
                msg = self._t(
                    "🛞 已实时为全场赛车换上 100% 满状态 + 95°C 最佳胎温轮胎！",
                    "🛞 Restored 100% fresh tyres @ 95°C for all cars on grid!",
                )

            else:
                raise ValueError(self._t(f"未知的实时预设: {preset}", f"Unknown live preset: {preset}"))

            return {"ok": True, "message": msg}

    # ------------------------------------------------------------------
    # Live Pit Stop & Tyre/Fuel/ERS/DRS Strategy Control (ALL 20/22 Cars)
    # Zero-touch default: cars/fields NOT touched by user receive ZERO writes!
    # ------------------------------------------------------------------
    def _resolve_target_cars_unlocked(
        self, mgr: int, car_index: Optional[int] = None, target: Optional[str] = None
    ) -> Tuple[List[int], Dict[int, Dict[str, Any]]]:
        car_count, _, _, _ = self._read_session_meta_unlocked(mgr)
        player_team_idx = self._read_u8(mgr + MGR_PLAYER_TEAM_INDEX) or 0
        roster = self._get_live_roster_unlocked(mgr, car_count, player_team_idx)
        if target == "all":
            return list(range(car_count)), roster
        if target == "player":
            return [ci for ci in range(car_count) if roster.get(ci, {}).get("is_player")], roster
        if target == "all_ai":
            return [ci for ci in range(car_count) if not roster.get(ci, {}).get("is_player")], roster
        if car_index is None:
            raise ValueError("必须指定目标车手 car_index 或批量目标 target (all_ai / player / all)")
        ci = int(car_index)
        if ci < 0 or ci >= car_count:
            raise ValueError(f"无效的 CarIndex: {ci}")
        return [ci], roster

    def _pick_best_tyre_set_unlocked(
        self, mgr: int, car_idx: int, tyre_compound: int, active_tyre_id: int
    ) -> Tuple[int, bool]:
        """Find the freshest Available TyreSetID matching tyre_compound (0=H..4=W).
        Returns (chosen_set_id, unlocked_used_set)."""
        inv = self._read_car_tyre_inventory_unlocked(mgr, car_idx)
        # 1. Prefer genuinely Available (avail==0) sets of desired compound, excluding current set
        avail_match = [
            ts for ts in inv
            if ts["compound"] == tyre_compound and ts["set_id"] != active_tyre_id and ts["avail"] == 0
        ]
        if avail_match:
            avail_match.sort(key=lambda ts: ts["avg_wear"], reverse=True)
            return avail_match[0]["set_id"], False

        # 2. If all sets of that compound were locked/returned, pick the best non-active set & unlock it
        any_match = [
            ts for ts in inv
            if ts["compound"] == tyre_compound and ts["set_id"] != active_tyre_id
        ]
        if any_match:
            any_match.sort(key=lambda ts: ts["avg_wear"], reverse=True)
            chosen = any_match[0]
            self._write_u8(chosen["addr"] + 0x18, 0)  # ETyreAvailabilityState::Available
            if chosen["avg_wear"] < 0.25:
                self._write_bytes(chosen["addr"] + 4, struct.pack("<4f", 1.0, 1.0, 1.0, 1.0))
            return chosen["set_id"], True

        # 3. Rare edge case (e.g. only 1 set of that compound exists and it's active, or empty inventory)
        same_comp = [ts for ts in inv if ts["compound"] == tyre_compound]
        if same_comp:
            chosen = same_comp[0]
            self._write_u8(chosen["addr"] + 0x18, 0)
            return chosen["set_id"], True

        return (0 if active_tyre_id != 0 else 1), False

    def _send_pit_cmd_unlocked(
        self,
        mgr: int,
        car_idx: int,
        request: bool,
        tyre_set_id: int = 0xFF,
        replace_front_wing: bool = False,
        serve_penalty: bool = False,
    ) -> None:
        """Write to ARaceSimManager's official per-car Command Queue (0x770 + car_idx * 0x50).
        Polled every tick by ProcessDriverCommands (0x1422727CC) for ALL 22 cars."""
        cmd = mgr + MGR_CMD_QUEUE + car_idx * CMD_STRIDE
        self._write_u8(cmd + CMD_PIT_REASON, 0)  # 0 = Normal Race Pit Stop
        if request:
            self._write_u8(cmd + CMD_PIT_REPLACE_FW, 1 if replace_front_wing else 0)
            self._write_u8(cmd + CMD_PIT_REPLACE_TYRES, 1)
            self._write_u8(cmd + CMD_PIT_SERVE_PENALTY, 1 if serve_penalty else 0)
            self._write_u8(cmd + CMD_PIT_NEW_TYRE_ID, int(tyre_set_id) & 0xFF)
            self._write_u8(cmd + CMD_PIT_REQUEST, 1)
        else:
            self._write_u8(cmd + CMD_PIT_REPLACE_FW, 0)
            self._write_u8(cmd + CMD_PIT_REPLACE_TYRES, 0)
            self._write_u8(cmd + CMD_PIT_SERVE_PENALTY, 0)
            self._write_u8(cmd + CMD_PIT_NEW_TYRE_ID, 0xFF)
            self._write_u8(cmd + CMD_PIT_REQUEST, 0)
        # Write pending flag LAST so game tick reads consistent arguments atomically
        self._write_u8(cmd + CMD_PIT_PENDING, 1)

    def command_pit_stop(
        self,
        car_index: Optional[int] = None,
        tyre_compound: int = 2,
        replace_front_wing: bool = False,
        cancel: bool = False,
        target: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Command any car (or all AI / player / all cars) to Box This Lap onto a chosen tyre compound, or cancel."""
        with self.lock:
            mgr = self._require_manager_unlocked()
            targets, roster = self._resolve_target_cars_unlocked(mgr, car_index=car_index, target=target)

            if cancel:
                cancelled = 0
                for ci in targets:
                    self.pit_orders.pop(ci, None)
                    self._send_pit_cmd_unlocked(mgr, ci, request=False)
                    cancelled += 1
                if len(targets) == 1:
                    name = roster.get(targets[0], {}).get("name", f"Car #{targets[0]}")
                    msg = self._t(
                        f"❌ 已取消 {name} 的进站指令，恢复游戏自然策略！",
                        f"❌ Cancelled pit order for {name} — restored native game AI!",
                    )
                else:
                    msg = self._t(
                        f"❌ 已取消 {cancelled} 辆赛车的进站指令！",
                        f"❌ Cancelled pit orders for {cancelled} car(s)!",
                    )
                return {"ok": True, "message": msg, "pit_order_count": len(self.pit_orders)}

            comp = int(tyre_compound)
            if comp not in WEEKEND_TYRE_TYPE:
                raise ValueError(
                    self._t(
                        f"无效的轮胎配方: {comp}（应为 0硬/1中性/2软/3半雨/4全雨）",
                        f"Invalid tyre compound: {comp} (expected 0=H..4=W)",
                    )
                )
            comp_en, comp_zh, _ = WEEKEND_TYRE_TYPE[comp]

            ordered: List[str] = []
            for ci in targets:
                car = mgr + MGR_CARS_ARRAY + ci * CAR_STRIDE
                comp_state = self._read_u8(car + CAR_COMPLETE_STATE) or 0
                if comp_state != 0:
                    continue  # skip DNF / finished cars
                active_tid = self._read_u8(car + CAR_ACTIVE_TYRE_ID)
                if active_tid is None:
                    active_tid = 0xFF
                has_pen = bool(self._read_u8(car + CAR_HAS_TIME_PENALTY) or 0)
                chosen_tid, _unlocked = self._pick_best_tyre_set_unlocked(mgr, ci, comp, active_tid)

                self._send_pit_cmd_unlocked(
                    mgr,
                    ci,
                    request=True,
                    tyre_set_id=chosen_tid,
                    replace_front_wing=bool(replace_front_wing),
                    serve_penalty=has_pen,
                )
                self.pit_orders[ci] = {
                    "tyre_compound": comp,
                    "tyre_compound_en": WEEKEND_TYRE_TYPE[comp][0],
                    "tyre_compound_zh": comp_zh,
                    "tyre_set_id": int(chosen_tid),
                    "replace_front_wing": bool(replace_front_wing),
                    "serve_penalty": has_pen,
                    "created_at": time.time(),
                }
                ordered.append(roster.get(ci, {}).get("name", f"Car #{ci}"))

            if not ordered:
                raise RuntimeError(
                    self._t(
                        "没有正在赛道上行驶的目标赛车可下达进站指令。",
                        "No running target cars available for pit order.",
                    )
                )
            self._tyre_inv_cache.clear()
            self._invalidate_live_caches_unlocked()
            self._freeze_wake.set()
            fw_zh = " + 更换前翼" if replace_front_wing else ""
            fw_en = " + Front Wing" if replace_front_wing else ""
            if len(ordered) == 1:
                msg = self._t(
                    f"🏁 已指挥 {ordered[0]}【本圈进站】换上 {comp_zh}{fw_zh}！（进站后自动交还游戏AI）",
                    f"🏁 Commanded {ordered[0]} to BOX THIS LAP for {comp_en}{fw_en}! (Auto-releases to AI on pit entry)",
                )
            else:
                msg = self._t(
                    f"🏁 已指挥 {len(ordered)} 辆赛车【本圈进站】换上 {comp_zh}{fw_zh}！",
                    f"🏁 Commanded {len(ordered)} cars to BOX THIS LAP for {comp_en}{fw_en}!",
                )
            return {"ok": True, "message": msg, "pit_order_count": len(self.pit_orders)}

    def _write_strategy_field_unlocked(self, mgr: int, car_idx: int, field: str, val: Any) -> None:
        car = mgr + MGR_CARS_ARRAY + car_idx * CAR_STRIDE
        if field == "drs_mode":
            if val == "force_open":
                self._write_u8(car + CAR_DRS_STATE, 3)  # EDRSState::Active (checked by 3 physics funcs!)
                flags = self._read_u32(mgr + MGR_RACE_EVENT_FLAGS) or 0
                if not (flags & EVENT_FLAGS["DRSEnabled"]):
                    self._write_u32(mgr + MGR_RACE_EVENT_FLAGS, flags | EVENT_FLAGS["DRSEnabled"])
            elif val == "force_off":
                self._write_u8(car + CAR_DRS_STATE, 0)  # EDRSState::Disabled
            return

        spec = STRATEGY_FIELD_SPECS.get(field)
        if not spec:
            return
        car_off, cmd_pend_off, cmd_val_off, lo, hi = spec
        ival = max(lo, min(hi, int(val)))
        cur = self._read_u8(car + car_off)
        if cur != ival:
            cmd = mgr + MGR_CMD_QUEUE + car_idx * CMD_STRIDE
            self._write_u8(cmd + cmd_val_off, ival)
            self._write_u8(cmd + cmd_pend_off, 1)
            self._write_u8(car + car_off, ival)

    def set_car_strategy(
        self,
        car_index: Optional[int] = None,
        payload: Optional[Dict[str, Any]] = None,
        target: Optional[str] = None,
        reset_auto: bool = False,
    ) -> Dict[str, Any]:
        """Override Tyre/Fuel/ERS/DRS/Tactics for chosen car(s), or release back to native game AI.
        Any field omitted or set to None/'auto' is NEVER touched so game AI controls it normally."""
        with self.lock:
            # Allow global reset even when not currently in a session
            if reset_auto and car_index is None and target in (None, "all"):
                self.strategy_overrides.clear()
                self.pit_orders.clear()
                return {
                    "ok": True,
                    "message": self._t(
                        "🤖 已将全场所有车手恢复为【游戏原版 AI 自动策略】！",
                        "🤖 Restored ALL drivers to native Game AI Auto strategy!",
                    ),
                    "override_count": 0,
                    "pit_order_count": 0,
                }

            mgr = self._require_manager_unlocked()
            targets, roster = self._resolve_target_cars_unlocked(mgr, car_index=car_index, target=target)

            if reset_auto:
                for ci in targets:
                    self.strategy_overrides.pop(ci, None)
                    self.pit_orders.pop(ci, None)
                if len(targets) == 1:
                    name = roster.get(targets[0], {}).get("name", f"Car #{targets[0]}")
                    msg = self._t(
                        f"🤖 {name} 已恢复【游戏自动策略】（修改器不再写入该车任何策略）！",
                        f"🤖 {name} restored to Game AI Auto (zero writes from trainer)!",
                    )
                else:
                    msg = self._t(
                        f"🤖 已将 {len(targets)} 辆赛车恢复【游戏自动策略】！",
                        f"🤖 Restored {len(targets)} car(s) to Game AI Auto!",
                    )
                return {
                    "ok": True,
                    "message": msg,
                    "override_count": len(self.strategy_overrides),
                    "pit_order_count": len(self.pit_orders),
                }

            patch = payload or {}
            changed_keys: List[str] = []
            for ci in targets:
                ov = self.strategy_overrides.get(ci, {})
                for key, spec in STRATEGY_FIELD_SPECS.items():
                    if key not in patch:
                        continue
                    raw_v = patch[key]
                    if raw_v is None or raw_v == "" or raw_v == "auto":
                        ov.pop(key, None)
                    else:
                        _co, _cp, _cv, lo, hi = spec
                        iv = max(lo, min(hi, int(raw_v)))
                        ov[key] = iv
                        self._write_strategy_field_unlocked(mgr, ci, key, iv)
                        if key not in changed_keys:
                            changed_keys.append(key)

                if "drs_mode" in patch:
                    dm = patch["drs_mode"]
                    if dm is None or dm == "" or dm == "auto":
                        ov.pop("drs_mode", None)
                    elif dm in ("force_open", "force_off"):
                        ov["drs_mode"] = dm
                        self._write_strategy_field_unlocked(mgr, ci, "drs_mode", dm)
                        if "drs_mode" not in changed_keys:
                            changed_keys.append("drs_mode")
                    else:
                        raise ValueError(f"无效的 DRS 控制模式: {dm}")

                if ov:
                    self.strategy_overrides[ci] = ov
                else:
                    self.strategy_overrides.pop(ci, None)

            self._invalidate_live_caches_unlocked()
            if self.strategy_overrides:
                self._freeze_wake.set()

            if len(targets) == 1:
                name = roster.get(targets[0], {}).get("name", f"Car #{targets[0]}")
                ov_now = self.strategy_overrides.get(targets[0], {})
                if not ov_now:
                    msg = self._t(
                        f"🤖 {name} 所有策略均已切回【游戏自动】！",
                        f"🤖 All strategies for {name} returned to Game AI Auto!",
                    )
                else:
                    msg = self._t(
                        f"⚙️ 已实时下达 {name} 的策略指令（当前接管 {len(ov_now)} 项，其余仍由游戏自动）！",
                        f"⚙️ Applied live strategy to {name} ({len(ov_now)} active override(s), rest AI Auto)!",
                    )
            else:
                msg = self._t(
                    f"⚙️ 已向 {len(targets)} 辆赛车实时下达策略指令！",
                    f"⚙️ Applied live strategy to {len(targets)} car(s)!",
                )
            return {
                "ok": True,
                "message": msg,
                "override_count": len(self.strategy_overrides),
            }

    def _apply_strategy_overrides_unlocked(self, cars_blob: Optional[bytes] = None, car_count_hint: Optional[int] = None) -> None:
        if not self.strategy_overrides or not self.mgr_addr:
            return
        mgr = self.mgr_addr
        car_count = car_count_hint if car_count_hint is not None else self._read_session_meta_unlocked(mgr)[0]
        need_drs_flag_check = False
        for ci, ov in list(self.strategy_overrides.items()):
            if ci < 0 or ci >= car_count or not ov:
                continue
            base = ci * CAR_STRIDE
            car_addr = mgr + MGR_CARS_ARRAY + base
            has_blob = cars_blob is not None and base + CAR_STRIDE <= len(cars_blob)
            for field, val in list(ov.items()):
                if field == "drs_mode":
                    want_drs = 3 if val == "force_open" else (0 if val == "force_off" else None)
                    if want_drs is not None:
                        cur_drs = cars_blob[base + CAR_DRS_STATE] if has_blob else self._read_u8(car_addr + CAR_DRS_STATE)
                        if cur_drs != want_drs:
                            self._write_u8(car_addr + CAR_DRS_STATE, want_drs)
                        if want_drs == 3:
                            need_drs_flag_check = True
                    continue
                spec = STRATEGY_FIELD_SPECS.get(field)
                if not spec:
                    continue
                car_off, cmd_pend_off, cmd_val_off, lo, hi = spec
                ival = max(lo, min(hi, int(val)))
                cur = cars_blob[base + car_off] if has_blob else self._read_u8(car_addr + car_off)
                if cur != ival:
                    cmd = mgr + MGR_CMD_QUEUE + ci * CMD_STRIDE
                    self._write_bytes(cmd + cmd_pend_off, struct.pack("<BB", 1, ival) if cmd_val_off == cmd_pend_off + 1 else b"\x01")
                    if cmd_val_off != cmd_pend_off + 1:
                        self._write_u8(cmd + cmd_val_off, ival)
                    self._write_u8(car_addr + car_off, ival)
        if need_drs_flag_check:
            flags = self._read_u32(mgr + MGR_RACE_EVENT_FLAGS) or 0
            if not (flags & EVENT_FLAGS["DRSEnabled"]):
                self._write_u32(mgr + MGR_RACE_EVENT_FLAGS, flags | EVENT_FLAGS["DRSEnabled"])

    def _apply_pit_orders_unlocked(self, cars_blob: Optional[bytes] = None, car_count_hint: Optional[int] = None) -> None:
        if not self.pit_orders or not self.mgr_addr:
            return
        mgr = self.mgr_addr
        car_count = car_count_hint if car_count_hint is not None else self._read_session_meta_unlocked(mgr)[0]
        for ci, order in list(self.pit_orders.items()):
            if ci < 0 or ci >= car_count:
                self.pit_orders.pop(ci, None)
                continue
            base = ci * CAR_STRIDE
            car = mgr + MGR_CARS_ARRAY + base
            if cars_blob is not None and base + CAR_STRIDE <= len(cars_blob):
                comp_state = cars_blob[base + CAR_COMPLETE_STATE]
                pit_state = cars_blob[base + CAR_PIT_STATE]
                cur_new_tyre = cars_blob[base + CAR_PIT_NEW_TYRE_ID]
            else:
                comp_state = self._read_u8(car + CAR_COMPLETE_STATE) or 0
                pit_state = self._read_u8(car + CAR_PIT_STATE) or 0
                cur_new_tyre = self._read_u8(car + CAR_PIT_NEW_TYRE_ID)
            # Once car enters pit lane (2=Entering..12) or finishes/DNFs, release control back to game!
            if comp_state != 0 or pit_state >= 2:
                self.pit_orders.pop(ci, None)
                self._invalidate_live_caches_unlocked()
                continue
            # If AI strategist cancelled our pit request (pit_state==0) or swapped tyre set, re-assert!
            want_tid = int(order["tyre_set_id"])
            if pit_state == 0 or (pit_state == 1 and cur_new_tyre is not None and cur_new_tyre != want_tid):
                self._send_pit_cmd_unlocked(
                    mgr,
                    ci,
                    request=True,
                    tyre_set_id=want_tid,
                    replace_front_wing=bool(order.get("replace_front_wing", False)),
                    serve_penalty=bool(order.get("serve_penalty", False)),
                )

    # ------------------------------------------------------------------
    # Live Value Freeze (Low-Overhead Delta-Write Daemon — Zero Cache Thrash!)
    # ------------------------------------------------------------------
    def set_freeze(self, car_index: int, field: str, enabled: bool, value: Optional[float] = None) -> Dict[str, Any]:
        valid_fields = {"fuel", "tyre_pct", "tyre_temp", "ers_pct", "no_damage"}
        if field not in valid_fields:
            raise ValueError(f"不支持锁定的字段: {field}")
        with self.lock:
            key = (int(car_index), field)
            if not enabled:
                self.freezes.pop(key, None)
                self._invalidate_live_caches_unlocked()
                return {
                    "ok": True,
                    "message": self._t(
                        f"已取消 Car #{car_index} 的 {field} 锁定",
                        f"Unfroze {field} for Car #{car_index}",
                    ),
                    "freeze_count": len(self.freezes),
                }

            if value is None:
                defaults = {"fuel": 100.0, "tyre_pct": 100.0, "tyre_temp": 95.0, "ers_pct": 100.0, "no_damage": 1.0}
                value = defaults[field]
            self.freezes[key] = float(value)
            if self._validate_manager_unlocked():
                self._apply_freezes_once_unlocked()
            self._invalidate_live_caches_unlocked()
            self._freeze_wake.set()
            return {
                "ok": True,
                "message": self._t(
                    f"🔒 已开启 Car #{car_index} 的实时锁定 ({field}={value})",
                    f"🔒 Froze Car #{car_index} {field}={value}",
                ),
                "freeze_count": len(self.freezes),
            }

    def _apply_freezes_once_unlocked(self, cars_blob: Optional[bytes] = None, car_count_hint: Optional[int] = None) -> None:
        """Delta-checked freeze writer: ONLY calls WriteProcessMemory when a frozen field actually drifted!"""
        if not self.freezes or not self.mgr_addr:
            return
        mgr = self.mgr_addr
        car_count = car_count_hint if car_count_hint is not None else self._read_session_meta_unlocked(mgr)[0]

        # Group freezes per car so contiguous tyre/damage fields combine into single writes
        by_car: Dict[int, Dict[str, float]] = {}
        for (ci, field), val in list(self.freezes.items()):
            if 0 <= ci < car_count:
                by_car.setdefault(ci, {})[field] = val

        for ci, fmap in by_car.items():
            base = ci * CAR_STRIDE
            car = mgr + MGR_CARS_ARRAY + base
            has_blob = cars_blob is not None and base + CAR_STRIDE <= len(cars_blob)

            if "fuel" in fmap:
                want_f = max(0.0, min(115.0, fmap["fuel"]))
                if not has_blob or abs(struct.unpack_from("<f", cars_blob, base + CAR_FUEL)[0] - want_f) > 0.05:
                    self._write_f32(car + CAR_FUEL, want_f)

            has_tpct = "tyre_pct" in fmap
            has_ttmp = "tyre_temp" in fmap
            if has_tpct and has_ttmp:
                cond = max(0.0, min(1.0, fmap["tyre_pct"] / 100.0))
                t = max(20.0, min(180.0, fmap["tyre_temp"]))
                need_w = not has_blob
                if has_blob:
                    for surf_o, _carc_o, cond_o in CAR_TYRE_OFFSETS:
                        cs, cc = struct.unpack_from("<ff", cars_blob, base + surf_o)[0], struct.unpack_from("<f", cars_blob, base + cond_o)[0]
                        if abs(cs - t) > 0.4 or abs(cc - cond) > 0.002:
                            need_w = True
                            break
                if need_w:
                    # All 4 wheels (0x97C..0x9AC = 48 contiguous bytes!) written in ONE single syscall!
                    self._write_bytes(car + CAR_TYRE_OFFSETS[0][0], struct.pack("<fff", t, t, cond) * 4)
            elif has_tpct:
                cond = max(0.0, min(1.0, fmap["tyre_pct"] / 100.0))
                for _s, _c, cond_o in CAR_TYRE_OFFSETS:
                    if not has_blob or abs(struct.unpack_from("<f", cars_blob, base + cond_o)[0] - cond) > 0.002:
                        self._write_f32(car + cond_o, cond)
            elif has_ttmp:
                t = max(20.0, min(180.0, fmap["tyre_temp"]))
                pair = struct.pack("<ff", t, t)
                for surf_o, _carc_o, _cond_o in CAR_TYRE_OFFSETS:
                    if not has_blob or abs(struct.unpack_from("<f", cars_blob, base + surf_o)[0] - t) > 0.4:
                        self._write_bytes(car + surf_o, pair)

            if "ers_pct" in fmap:
                want_e = max(0.0, min(1.0, fmap["ers_pct"] / 100.0))
                if not has_blob or abs(struct.unpack_from("<f", cars_blob, base + CAR_ERS_CHARGE)[0] - want_e) > 0.004:
                    self._write_f32(car + CAR_ERS_CHARGE, want_e)

            if "no_damage" in fmap:
                # All 6 aero damage bytes (0x9C8..0x9CD) are contiguous -> 0 writes unless damaged, 1 write if damaged!
                if not has_blob or cars_blob[base + 0x9C8 : base + 0x9CE] != b"\x00\x00\x00\x00\x00\x00":
                    self._write_bytes(car + 0x9C8, b"\x00\x00\x00\x00\x00\x00")

    def _freeze_loop(self) -> None:
        while not self._stop_event.is_set():
            if not self.freezes and not self.strategy_overrides and not self.pit_orders:
                # Completely idle: sleep passively (0 syscalls, 0% CPU) until woken or stopped!
                self._freeze_wake.wait(timeout=2.0)
                self._freeze_wake.clear()
                continue

            has_drs_override = any("drs_mode" in ov for ov in self.strategy_overrides.values())
            interval = 0.20 if (has_drs_override or self.pit_orders) else 0.30
            if self._stop_event.wait(interval):
                break

            with self.lock:
                if not self.mgr_addr or not self._is_process_alive_unlocked():
                    continue
                try:
                    mgr = self.mgr_addr
                    car_count = self._read_session_meta_unlocked(mgr)[0]
                    # ONE single bulk read of all cars (~95KB) serves validation + delta checks!
                    cars_blob = self._read_bytes(mgr + MGR_CARS_ARRAY, car_count * CAR_STRIDE)
                    if not cars_blob or len(cars_blob) < 2 * CAR_STRIDE:
                        continue
                    vt0 = struct.unpack_from("<Q", cars_blob, CAR_VTABLE)[0]
                    vt1 = struct.unpack_from("<Q", cars_blob, CAR_STRIDE + CAR_VTABLE)[0]
                    if vt0 != self.expected_vtable or cars_blob[CAR_INDEX] != 0 or vt1 != self.expected_vtable:
                        self.mgr_addr = None
                        continue
                    if self.freezes:
                        self._apply_freezes_once_unlocked(cars_blob=cars_blob, car_count_hint=car_count)
                    if self.strategy_overrides:
                        self._apply_strategy_overrides_unlocked(cars_blob=cars_blob, car_count_hint=car_count)
                    if self.pit_orders:
                        self._apply_pit_orders_unlocked(cars_blob=cars_blob, car_count_hint=car_count)
                except Exception:
                    pass
