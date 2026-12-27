"""Binary-verified enums and constants extracted from F1Manager24.exe (v1.11.0 / UE5.1)."""

# EEventFlags (bitmask stored in Save_RaceSimManager.RaceEventFlags)
EVENT_FLAGS = {
    "None": 0,
    "SafetyCarRequested": 1,       # 0x0001
    "SafetyCarOnTrack": 2,         # 0x0002
    "VirtualSafetyCar": 4,         # 0x0004
    "WaitingForLightsOut": 8,      # 0x0008
    "StillYellowFlag": 16,         # 0x0010
    "WavedYellowFlag": 32,         # 0x0020
    "DoubleYellowFlag": 64,        # 0x0040
    "YellowRedFlag": 128,          # 0x0080
    "RedFlag": 256,                # 0x0100
    "ChequeredFlag": 512,          # 0x0200
    "DRSEnabled": 1024,            # 0x0400
    "SafetyCarOut": 2048,          # 0x0800
    "WaitingForPitLaneStart": 4096 # 0x1000
}

EVENT_FLAGS_ZH = {
    1: "已请求安全车 (SC Requested)",
    2: "安全车出动中 (SC On Track)",
    4: "虚拟安全车 (VSC)",
    8: "等待红灯熄灭 (Lights Out)",
    16: "静态黄旗 (Still Yellow)",
    32: "挥动黄旗 (Waved Yellow)",
    64: "双黄旗 (Double Yellow)",
    128: "黄红旗 (Surface Flag)",
    256: "红旗 (Red Flag)",
    512: "格子旗 (Chequered Flag)",
    1024: "DRS 已启用",
    2048: "安全车驶出维修区 (SC Out)",
    4096: "等待维修区发车",
}

EVENT_FLAGS_EN = {
    1: "SC Requested",
    2: "SC On Track",
    4: "VSC Active",
    8: "Waiting Lights Out",
    16: "Still Yellow",
    32: "Waved Yellow",
    64: "Double Yellow",
    128: "Surface Flag",
    256: "Red Flag",
    512: "Chequered Flag",
    1024: "DRS Enabled",
    2048: "SC Out",
    4096: "Pit Lane Start",
}

# ESafetyCarState (Save_RaceSimManager.SafetyCarState)
SAFETY_CAR_STATE = {
    0: ("None", "无安全车"),
    1: ("WaitingInPits", "维修区待命 (即将出动)"),
    2: ("GatheringLeader", "领跑车手集结中"),
    3: ("GatheringPack", "车阵收拢中"),
    4: ("AllowingLappedCarsThrough", "允许被套圈车手解套"),
    5: ("CarsGrouped", "车阵集结完毕"),
    6: ("ReadyToEnd", "准备撤回安全车"),
    7: ("Ending", "安全车本圈进站"),
    8: ("EndUnderSafetyCar", "安全车带领完赛"),
}

# ERacingIncident (Save_RaceSimCars_Incident.WantedRacingIncident / ActiveRacingIncident)
RACING_INCIDENT = {
    0: ("None", "无事故"),
    1: ("Spin", "打滑旋转 (Spin)"),
    2: ("Lockup", "刹车锁死 (Lockup)"),
    3: ("RunWide", "冲出赛道 (Run Wide)"),
    4: ("Crash", "撞车事故 (Crash)"),
    5: ("DebugCrash", "强制严重撞车 (DebugCrash)"),
    6: ("CornerExitOutsideCollision", "出弯外侧碰撞"),
    7: ("CornerEntryInsideCollision", "入弯内侧碰撞"),
    8: ("CornerExitSqueezePushWide", "出弯挤压冲出"),
    9: ("CornerExitSqueezeBackOut", "出弯挤压退让"),
}

# ERaceControlIncidentResponse (Save_RaceControl_Incidents.Response)
RACE_CONTROL_RESPONSE = {
    0: ("None", "无响应"),
    1: ("WavedYellow", "单黄旗"),
    2: ("DoubleYellow", "双黄旗"),
    3: ("MinorVirtualSafetyCar", "轻度虚拟安全车 (Minor VSC)"),
    4: ("MajorVirtualSafetyCar", "重度虚拟安全车 (Major VSC)"),
    5: ("MinorSafetyCar", "普通安全车 (Minor SC)"),
    6: ("MajorSafetyCar", "重度安全车 (Major SC)"),
    7: ("MinorRedFlag", "常规红旗 (Minor Red Flag)"),
    8: ("MajorRedFlag", "严重红旗 (Major Red Flag)"),
}

# ERaceControlIncidentSeverity (Save_RaceControl_Incidents.Severity)
RACE_CONTROL_SEVERITY = {
    0: ("None", "无"),
    1: ("Trivial", "极轻"),
    2: ("Minor", "轻度"),
    3: ("Major", "重度"),
    4: ("Critical", "严重"),
    5: ("Stuck", "滞留赛道"),
}

# ECarTrackLocation (Save_RaceControl_Incidents.Location)
CAR_TRACK_LOCATION = {
    0: ("None", "无"),
    1: ("OnRacingLine", "赛车线上"),
    2: ("OffRacingLine", "赛车线外"),
    3: ("OffTrack", "冲出赛道"),
}

# EWeekendStage (Save_Weekend.WeekendStage)
WEEKEND_STAGE = {
    0: ("WeekendIntro", "比赛周末开场"),
    1: ("P1", "一练 (FP1)"),
    2: ("P2", "二练 (FP2)"),
    3: ("QualifyingIntro", "排位赛前准备"),
    4: ("P3", "三练 (FP3)"),
    5: ("Q1", "排位赛 Q1"),
    6: ("Q2", "排位赛 Q2"),
    7: ("Q3", "排位赛 Q3"),
    8: ("RaceIntro", "正赛赛前准备"),
    9: ("Race", "正赛 (Race)"),
    10: ("PostRace", "赛后总结"),
    11: ("Exit", "退出周末"),
    12: ("Sprint", "冲刺赛 (Sprint)"),
    13: ("SprintRaceIntro", "冲刺赛前准备"),
    14: ("SQ1", "冲刺排位 SQ1"),
    15: ("SQ2", "冲刺排位 SQ2"),
    16: ("SQ3", "冲刺排位 SQ3"),
    17: ("SprintShootoutsIntro", "冲刺排位赛前"),
}

# EWeatherStates (bitmask in Races.WeatherState* & Save_WeatherHistory.WeatherState)
WEATHER_STATES = {
    1: ("Sunny", "晴朗", 0.0),
    2: ("PartlySunny", "多云转晴", 0.0),
    4: ("Cloudy", "阴天", 0.0),
    8: ("LightRain", "小雨", 0.35),
    16: ("ModerateRain", "中雨", 0.70),
    32: ("HeavyRain", "暴雨", 1.00),
}

# ERaceCompleteState (Save_RaceSimCars.RaceCompleteState)
RACE_COMPLETE_STATE = {
    0: ("None", "比赛中"),
    1: ("Normal", "已完赛"),
    2: ("Lapped", "被套圈完赛"),
    3: ("DNF", "已退赛 (DNF)"),
}

# EPartDamageLevel / EWheelDamageLevel
PART_DAMAGE_LEVEL = {
    0: ("Pristine", "完好 (0)"),
    1: ("MinorDamage", "轻微损伤 (1)"),
    2: ("MajorDamage", "严重损伤 (2)"),
    3: ("Destroyed", "彻底损毁 (3)"),
}

# WeekendTyreType
WEEKEND_TYRE_TYPE = {
    0: ("Hard", "硬胎 (H)", "#f0f2f5"),
    1: ("Medium", "中性胎 (M)", "#f5c518"),
    2: ("Soft", "软胎 (S)", "#e10600"),
    3: ("Inter", "半雨胎 (I)", "#39b54a"),
    4: ("Wet", "全雨胎 (W)", "#0090ff"),
}

# ETyreWearSavingStrategy (FRaceSimCar + 0xEF1)
TYRE_WEAR_STRATEGY = {
    0: ("Attack", "全力推胎"),
    1: ("Aggressive", "激进"),
    2: ("Standard", "标准"),
    3: ("Light", "轻踩"),
    4: ("Conserve", "省胎"),
}

# ELiftAndCoastStrategy (FRaceSimCar + 0xEF0)
FUEL_STRATEGY = {
    0: ("Push", "推油"),
    1: ("Balanced", "标准"),
    2: ("Conserve", "省油"),
}

# ERSStrategyType (FRaceSimCar + 0xEF2)
ERS_STRATEGY = {
    0: ("Neutral", "中性"),
    1: ("Harvest", "回收"),
    2: ("Deploy", "部署"),
    3: ("TopUp", "保电"),
}

# EOvertakeRiskStrategy (FRaceSimCar + 0xEF4)
OVERTAKE_STRATEGY = {
    0: ("High", "高风险"),
    1: ("Medium", "标准"),
    2: ("Low", "低风险"),
}

# EDefenceStrategy (FRaceSimCar + 0xEF5)
DEFENCE_STRATEGY = {
    0: ("HoldCarBehind", "压车阻挡"),
    1: ("Block", "强硬防守"),
    2: ("HoldRacingLine", "守线"),
}

# EDRSState (FRaceSimCar + 0x86D)
DRS_STATE = {
    0: ("Disabled", "关闭"),
    1: ("Detected", "探测"),
    2: ("Enabled", "可用"),
    3: ("Active", "开启"),
}

# EPitStopState (FRaceSimCar + 0x8A8)
PIT_STOP_STATE = {
    0: ("None", "赛道行驶"),
    1: ("Requested", "本圈进站"),
    2: ("Entering", "进入维修区"),
    3: ("Queuing", "维修区排队"),
    4: ("Stopped", "停站换胎中"),
    5: ("Exiting", "驶出维修区"),
    6: ("InGarage", "在车库中"),
    7: ("JackUp", "顶车中"),
    8: ("Releasing", "放行中"),
    9: ("CarSetup", "调校中"),
    10: ("PitStopApproach", "驶向车位"),
    11: ("PitStopPenalty", "执行罚时"),
    12: ("WaitingForRelease", "等待放行"),
}

# EMechanicalFaultType (Save_RaceSimCar_MechancialIssues.FaultType)
MECHANICAL_FAULTS = {
    0: ("EngineDamage", "引擎损伤"),
    1: ("EnginePowerReduction", "引擎动力下降"),
    2: ("EngineWearIncrease", "引擎磨损加剧"),
    3: ("EngineTemperatureIncrease", "引擎过热"),
    4: ("EngineDrivabilityIssue", "引擎操控异常"),
    5: ("EngineImpendingFailure", "引擎濒临报废"),
    6: ("EngineTotalFailure", "引擎彻底爆缸 (退赛)"),
    7: ("ERSDamage", "ERS 损伤"),
    8: ("ERSReducedChargeRate", "ERS 充电变慢"),
    9: ("ERSReducedOutput", "ERS 输出减弱"),
    10: ("ERSShutdown", "ERS 停机"),
    11: ("ERSImpendingFailure", "ERS 濒临失效"),
    12: ("ERSTotalFailure", "ERS 彻底报废 (退赛)"),
    13: ("GearboxDamage", "变速箱损伤"),
    14: ("GearboxAccelerationReduction", "变速箱加速变慢"),
    15: ("GearboxWearIncrease", "变速箱磨损加剧"),
    16: ("GearboxTemperatureIncrease", "变速箱过热"),
    17: ("GearboxDrivabilityIssue", "变速箱换挡异常"),
    18: ("GearboxImpendingFailure", "变速箱濒临报废"),
    19: ("GearboxTotalFailure", "变速箱彻底报废 (退赛)"),
}

# Driver performance stat IDs (Staff_Enum_PerformanceStatTypes)
DRIVER_STATS = [
    (2, "Cornering", "过弯"),
    (3, "Braking", "刹车"),
    (4, "Control", "控车"),
    (5, "Smoothness", "平稳"),
    (6, "Adaptability", "适应"),
    (7, "Overtaking", "超车"),
    (8, "Defence", "防守"),
    (9, "Acceleration", "反应/加速"),
    (10, "Accuracy", "精准"),
]

# Official F1 2024 team display names & broadcast colors
TEAM_META = {
    1: {"label": "Ferrari 法拉利", "label_en": "Ferrari", "short": "FER", "color": "#e80020"},
    2: {"label": "McLaren 迈凯伦", "label_en": "McLaren", "short": "MCL", "color": "#ff8000"},
    3: {"label": "Red Bull 红牛", "label_en": "Red Bull", "short": "RBR", "color": "#3671c6"},
    4: {"label": "Mercedes 梅赛德斯", "label_en": "Mercedes", "short": "MER", "color": "#27f4d2"},
    5: {"label": "Alpine 阿尔派", "label_en": "Alpine", "short": "ALP", "color": "#ff87bc"},
    6: {"label": "Williams 威廉姆斯", "label_en": "Williams", "short": "WIL", "color": "#64c4ff"},
    7: {"label": "Haas 哈斯", "label_en": "Haas", "short": "HAA", "color": "#b6babd"},
    8: {"label": "RB (VCARB) 小红牛", "label_en": "RB (VCARB)", "short": "RB", "color": "#6692ff"},
    9: {"label": "Kick Sauber 索伯", "label_en": "Kick Sauber", "short": "SAU", "color": "#52e252"},
    10: {"label": "Aston Martin 阿斯顿马丁", "label_en": "Aston Martin", "short": "AST", "color": "#229971"},
    32: {"label": "自定义车队", "label_en": "Custom Team", "short": "CUS", "color": "#d4af37"},
}

TRACK_NAMES_EN = {
    "AlbertPark": "Australia · Albert Park",
    "Bahrain": "Bahrain · Sakhir",
    "Shanghai": "China · Shanghai",
    "Baku": "Azerbaijan · Baku",
    "Barcelona": "Spain · Barcelona",
    "Monaco": "Monaco · Monte Carlo",
    "Montreal": "Canada · Montreal",
    "PaulRicard": "France · Paul Ricard",
    "RedBullRing": "Austria · Red Bull Ring",
    "Silverstone": "UK · Silverstone",
    "Jeddah": "Saudi Arabia · Jeddah",
    "Hungaroring": "Hungary · Hungaroring",
    "SpaFrancorchamps": "Belgium · Spa",
    "Monza": "Italy · Monza",
    "MarinaBay": "Singapore · Marina Bay",
    "Sochi": "Russia · Sochi",
    "Suzuka": "Japan · Suzuka",
    "HermanosRodriguez": "Mexico · Mexico City",
    "CircuitOfTheAmericas": "USA · Austin (COTA)",
    "Interlagos": "Brazil · Interlagos",
    "YasMarina": "Abu Dhabi · Yas Marina",
    "Miami": "USA · Miami",
    "Zandvoort": "Netherlands · Zandvoort",
    "Imola": "Italy · Imola",
    "Vegas": "USA · Las Vegas",
    "Qatar": "Qatar · Lusail",
}

TRACK_NAMES_ZH = {
    "AlbertPark": "澳大利亚 · 阿尔伯特公园",
    "Bahrain": "巴林 · 萨基尔",
    "Shanghai": "中国 · 上海国际赛车场",
    "Baku": "阿塞拜疆 · 巴库街道",
    "Barcelona": "西班牙 · 巴塞罗那",
    "Monaco": "摩纳哥 · 蒙特卡洛",
    "Montreal": "加拿大 · 蒙特利尔",
    "PaulRicard": "法国 · 保罗里卡德",
    "RedBullRing": "奥地利 · 红牛环",
    "Silverstone": "英国 · 银石",
    "Jeddah": "沙特 · 吉达滨海",
    "Hungaroring": "匈牙利 · 亨格罗宁",
    "SpaFrancorchamps": "比利时 · 斯帕",
    "Monza": "意大利 · 蒙扎",
    "MarinaBay": "新加坡 · 滨海湾",
    "Sochi": "俄罗斯 · 索契",
    "Suzuka": "日本 · 铃鹿",
    "HermanosRodriguez": "墨西哥 · 罗德里格斯兄弟",
    "CircuitOfTheAmericas": "美国 · 奥斯汀 COTA",
    "Interlagos": "巴西 · 英特拉格斯",
    "YasMarina": "阿布扎比 · 亚斯码头",
    "Miami": "美国 · 迈阿密",
    "Zandvoort": "荷兰 · 赞德沃特",
    "Imola": "意大利 · 伊莫拉",
    "Vegas": "美国 · 拉斯维加斯",
    "Qatar": "卡塔尔 · 卢赛尔",
}

# Static TrackID -> raw track key (matches SessionSetupData + 0x5D5DF & Races_Tracks.TrackID)
TRACK_ID_MAP = {
    1: "AlbertPark",
    2: "Bahrain",
    3: "Shanghai",
    4: "Baku",
    5: "Barcelona",
    6: "Monaco",
    7: "Montreal",
    8: "PaulRicard",
    9: "RedBullRing",
    10: "Silverstone",
    11: "Jeddah",
    12: "Hungaroring",
    13: "SpaFrancorchamps",
    14: "Monza",
    15: "MarinaBay",
    16: "Sochi",
    17: "Suzuka",
    18: "HermanosRodriguez",
    19: "CircuitOfTheAmericas",
    20: "Interlagos",
    21: "YasMarina",
    22: "Miami",
    23: "Zandvoort",
    24: "Imola",
    25: "Vegas",
    26: "Qatar",
}


def clean_loc_text(val: str) -> str:
    """Decode UE localization keys like '[StaffName_Forename_Male_Max]' or '[TeamName_Ferrari]'
    while passing plain UTF-16 display strings ('Max', 'Cadillac F1 TEAM') straight through."""
    if not val:
        return ""
    s = str(val).strip()
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1]
        for prefix in (
            "StaffName_Forename_Male_",
            "StaffName_Forename_Female_",
            "StaffName_Surname_",
            "TeamName_",
            "DriverCode_",
        ):
            if inner.startswith(prefix):
                return inner[len(prefix):].replace("_", " ").strip()
        if "_" in inner:
            return inner.rsplit("_", 1)[-1].strip()
        return inner.strip()
    return s

PENALTY_TYPES_ZH = {
    0: "超额更换引擎 (+5 / +10)",
    1: "超额更换 ERS (+5 / +10)",
    2: "超额更换变速箱 (+5)",
    3: "引发碰撞 (+3)",
    4: "引发严重碰撞 (+5)",
    5: "违反封闭园区规则 (维修区起步)",
}

PART_TYPES_ZH = {
    0: "引擎 (Engine)",
    1: "ERS 能量回收",
    2: "变速箱 (Gearbox)",
    3: "底盘 (Chassis)",
    4: "前翼 (Front Wing)",
    5: "后翼 (Rear Wing)",
    6: "侧箱 (Sidepods)",
    7: "底板 (Underfloor)",
    8: "悬挂 (Suspension)",
}
