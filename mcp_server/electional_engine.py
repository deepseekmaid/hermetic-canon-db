#!/usr/bin/env python3
"""古典星体魔法与贝赫尼恒星择时引擎（v6.0.0 / 3.0.0）。

特性：
  1. 去 AGPL-3.0 多后端星历架构：
     - 默认主引擎 `astronomy_engine`（`astronomy-engine>=2.1.19`，纯 Python MIT 许可，零外部星历数据文件）；
     - 可选高精度后端 `skyfield_jpl`（`skyfield` MIT + `HERMETIC_JPL_BSP_PATH` 公有领域 NASA/JPL `.bsp`）；
     - 可选对照后端 `swisseph`（`pyswisseph`，严格隔离在可选 extra `[swisseph]`，`auto` 模式绝不自动加载）；
  2. 三种古典宫位制：`whole_sign`（整宫制）、`alcabitius`（阿卡比特赤道半弧三分制）、`regiomontanus`（雷乔蒙塔努斯天赤道十二分投影制），含极圈（`|lat| > 66.5°`）象限宫退化显式拦截；
  3. 完整五级本质尊贵（入庙 +5、擢升 +4、多罗修斯昼夜三分主星 +3、埃及界 60 区间 +2、迦勒底三十六分度面 +1；落陷 -5、失势 -4）、严格古典游走（Peregrine：五级正尊贵全零）与五生命点（Sun/Moon/ASC/Lot of Fortune/Prenatal Syzygy）Almuten 胜出星计算；
  4. 昼夜反转阿拉伯点（福点 Lot of Fortune、精神点 Lot of Spirit）与映点/反映点（Antiscia / Contra-Antiscia，巨蟹-摩羯至点轴镜像，1.5° 容许度接触检测）；
  5. 15 颗贝赫尼恒星双通道择时：`ecliptic_longitude`（黄道投影合 ASC/MC）与 `true_mundane_horizon`（真实地平高度角升起 / 上中天过子午线），含极昼不落星/永不升起星判别、周日四轴精确时刻、偕日升伏可见性（Arcus Visionis）与七曜同轴共升/共中天（Mundane Parans）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import math
import os
import sqlite3
from pathlib import Path
from typing import Any

try:
    import astronomy as _astronomy
    HAS_ASTRONOMY_ENGINE = True
except ImportError:
    _astronomy = None
    HAS_ASTRONOMY_ENGINE = False

HAS_SKYFIELD = importlib.util.find_spec("skyfield") is not None
HAS_SWISSEPH = importlib.util.find_spec("swisseph") is not None

DEFAULT_EPHEMERIS_BACKEND = "astronomy_engine"
EPHE_LICENSE = "MIT"
HAS_EPHEMERIS = bool(HAS_ASTRONOMY_ENGINE or HAS_SKYFIELD or HAS_SWISSEPH)
EPHE_MODE = (
    "astronomy_engine (MIT VSOP87/ELP2000)"
    if HAS_ASTRONOMY_ENGINE
    else ("swisseph_optional" if HAS_SWISSEPH else "UNAVAILABLE")
)

VALID_EPHEMERIS_BACKENDS = ("auto", "astronomy_engine", "skyfield_jpl", "swisseph")
VALID_HOUSE_SYSTEMS = ("whole_sign", "alcabitius", "regiomontanus")
VALID_ANGLE_MODES = ("ecliptic_longitude", "true_mundane_horizon", "either")

CLASSICAL_PLANETS = ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn")
CHALDEAN_ORDER = ["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"]
WEEKDAY_TO_PLANET = {
    0: "moon",
    1: "mars",
    2: "mercury",
    3: "jupiter",
    4: "venus",
    5: "saturn",
    6: "sun",
}
ZODIAC_SIGNS = [
    "aries",
    "taurus",
    "gemini",
    "cancer",
    "leo",
    "virgo",
    "libra",
    "scorpio",
    "sagittarius",
    "capricorn",
    "aquarius",
    "pisces",
]
SIGN_DOMICILE_RULER = [
    "mars",
    "venus",
    "mercury",
    "moon",
    "sun",
    "mercury",
    "venus",
    "mars",
    "jupiter",
    "saturn",
    "saturn",
    "jupiter",
]
DOMICILES = {
    "sun": {4},
    "moon": {3},
    "mercury": {2, 5},
    "venus": {1, 6},
    "mars": {0, 7},
    "jupiter": {8, 11},
    "saturn": {9, 10},
}
EXALTATIONS = {
    "sun": 0,
    "moon": 1,
    "mercury": 5,
    "venus": 11,
    "mars": 9,
    "jupiter": 3,
    "saturn": 6,
}

# Dorothean Triplicity Rulers by Element: (day_ruler, night_ruler, participating_ruler)
SIGN_ELEMENTS = (
    "fire", "earth", "air", "water",
    "fire", "earth", "air", "water",
    "fire", "earth", "air", "water",
)
DOROTHEAN_TRIPLICITY: dict[str, tuple[str, str, str]] = {
    "fire": ("sun", "jupiter", "saturn"),
    "earth": ("venus", "moon", "mars"),
    "air": ("saturn", "mercury", "jupiter"),
    "water": ("venus", "mars", "moon"),
}

# Classical Egyptian Terms / Bounds (Ptolemy / Paulus Alexandrinus / Dorotheus)
# Each sign: tuple of (upper_bound_deg_in_sign, ruler_planet), summing strictly to 30 deg/sign (360 deg total)
# Planet totals: Saturn=57, Jupiter=79, Mars=66, Venus=82, Mercury=76 (sum=360)
EGYPTIAN_TERMS: tuple[tuple[tuple[int, str], ...], ...] = (
    # 0 Aries: Jup 6, Ven 6, Mer 8, Mar 5, Sat 5
    ((6, "jupiter"), (12, "venus"), (20, "mercury"), (25, "mars"), (30, "saturn")),
    # 1 Taurus: Ven 8, Mer 6, Jup 8, Sat 5, Mar 3
    ((8, "venus"), (14, "mercury"), (22, "jupiter"), (27, "saturn"), (30, "mars")),
    # 2 Gemini: Mer 6, Jup 6, Ven 5, Mar 7, Sat 6
    ((6, "mercury"), (12, "jupiter"), (17, "venus"), (24, "mars"), (30, "saturn")),
    # 3 Cancer: Mar 7, Ven 6, Mer 6, Jup 7, Sat 4
    ((7, "mars"), (13, "venus"), (19, "mercury"), (26, "jupiter"), (30, "saturn")),
    # 4 Leo: Jup 6, Ven 5, Sat 7, Mer 6, Mar 6
    ((6, "jupiter"), (11, "venus"), (18, "saturn"), (24, "mercury"), (30, "mars")),
    # 5 Virgo: Mer 7, Ven 10, Jup 4, Mar 7, Sat 2
    ((7, "mercury"), (17, "venus"), (21, "jupiter"), (28, "mars"), (30, "saturn")),
    # 6 Libra: Sat 6, Mer 8, Jup 7, Ven 7, Mar 2
    ((6, "saturn"), (14, "mercury"), (21, "jupiter"), (28, "venus"), (30, "mars")),
    # 7 Scorpio: Mar 7, Ven 4, Mer 8, Jup 5, Sat 6
    ((7, "mars"), (11, "venus"), (19, "mercury"), (24, "jupiter"), (30, "saturn")),
    # 8 Sagittarius: Jup 12, Ven 5, Mer 4, Sat 5, Mar 4
    ((12, "jupiter"), (17, "venus"), (21, "mercury"), (26, "saturn"), (30, "mars")),
    # 9 Capricorn: Mer 7, Jup 7, Ven 8, Sat 4, Mar 4
    ((7, "mercury"), (14, "jupiter"), (22, "venus"), (26, "saturn"), (30, "mars")),
    # 10 Aquarius: Mer 7, Ven 6, Jup 7, Mar 5, Sat 5
    ((7, "mercury"), (13, "venus"), (20, "jupiter"), (25, "mars"), (30, "saturn")),
    # 11 Pisces: Ven 12, Jup 4, Mer 3, Mar 9, Sat 2
    ((12, "venus"), (16, "jupiter"), (19, "mercury"), (28, "mars"), (30, "saturn")),
)

# Hipparcos visual magnitudes (Vmag) for the 15 Behenian Fixed Stars (used for Arcus Visionis heliacal visibility)
BEHENIAN_VMAG_BY_ENTITY: dict[str, float] = {
    "picatrix:behenian:01": 2.12,   # Algol (HIP 14576)
    "picatrix:behenian:02": 2.87,   # Alcyone (HIP 17702)
    "picatrix:behenian:03": 0.87,   # Aldebaran (HIP 21421)
    "picatrix:behenian:04": 0.08,   # Capella (HIP 24608)
    "picatrix:behenian:05": -1.46,  # Sirius (HIP 32349)
    "picatrix:behenian:06": 0.38,   # Procyon (HIP 37279)
    "picatrix:behenian:07": 1.36,   # Regulus (HIP 49669)
    "picatrix:behenian:08": 1.86,   # Alkaid (HIP 67301)
    "picatrix:behenian:09": 2.94,   # Algorab (HIP 60965)
    "picatrix:behenian:10": 0.98,   # Spica (HIP 65474)
    "picatrix:behenian:11": -0.05,  # Arcturus (HIP 69673)
    "picatrix:behenian:12": 2.22,   # Alphecca (HIP 76267)
    "picatrix:behenian:13": 1.06,   # Antares (HIP 80763)
    "picatrix:behenian:14": 0.03,   # Vega (HIP 91262)
    "picatrix:behenian:15": 2.85,   # Deneb Algedi (HIP 107556)
}

HOUSE_SCORING = {
    1: ("angular_primary", 20),
    10: ("angular_primary", 20),
    4: ("angular_secondary", 10),
    7: ("angular_secondary", 10),
    11: ("succedent_benefic", 8),
    5: ("succedent_benefic", 8),
    9: ("favorable_other", 4),
    2: ("favorable_other", 4),
    3: ("cadent_neutral", 0),
    6: ("malefic_cadent", -20),
    8: ("malefic_cadent", -20),
    12: ("malefic_cadent", -20),
}

BILINGUAL_PURPOSE_MAP = {
    "防护": ["protection", "defense", "safety"],
    "保护": ["protection", "defense", "safety"],
    "护身": ["protection", "defense"],
    "镇宅": ["fortifying_buildings", "building_stability", "protection"],
    "边界": ["protection", "stability", "defense"],
    "稳固": ["stability", "building_stability"],
    "财富": ["gain", "trade", "merchandise", "finding_treasures"],
    "招财": ["gain", "trade", "merchandise", "finding_treasures"],
    "贸易": ["trade", "merchandise"],
    "商业": ["trade", "merchandise", "gain"],
    "事业": ["gain", "favor_of_rulers", "victory"],
    "丰收": ["harvest", "harvests"],
    "婚姻": ["marriage", "union_of_men"],
    "结婚": ["marriage"],
    "恋爱": ["love", "harmony", "friendship"],
    "爱情": ["love", "harmony"],
    "和合": ["love", "harmony", "reconciliation", "friendship"],
    "友谊": ["friendship", "goodwill"],
    "疗愈": ["healing", "health"],
    "健康": ["health", "healing"],
    "治病": ["healing"],
    "旅行": ["travel", "journeys", "safe_passage"],
    "出行": ["travel", "journeys", "safe_travel"],
    "航海": ["voyages", "safe_navigation", "sea_voyages"],
    "学习": ["learning", "wisdom"],
    "智慧": ["learning", "wisdom"],
    "思考": ["learning", "wisdom"],
    "胜利": ["victory", "strength"],
    "勇气": ["victory", "strength"],
    "力量": ["strength", "victory"],
    "平静": ["peace", "harmony", "calm"],
    "安宁": ["peace", "harmony", "calm"],
    "和解": ["reconciliation", "harmony"],
    "炼金": ["alchemy"],
    "合作": ["partnerships", "union_of_men"],
    "借贷": ["lending_money"],
    "建造": ["construction", "building_stability"],
}

_J2000_UTC = dt.datetime(2000, 1, 1, 12, 0, 0, tzinfo=dt.timezone.utc)
_SKYFIELD_CACHE: dict[str, tuple[Any, Any]] = {}


def _verify_egyptian_terms_invariants() -> dict[str, int]:
    if len(EGYPTIAN_TERMS) != 12:
        raise AssertionError("EGYPTIAN_TERMS 必须覆盖 12 星座")
    totals: dict[str, int] = {"saturn": 0, "jupiter": 0, "mars": 0, "venus": 0, "mercury": 0}
    for s_idx, sign_terms in enumerate(EGYPTIAN_TERMS):
        prev = 0
        for end_deg, ruler in sign_terms:
            if end_deg <= prev or ruler not in totals:
                raise AssertionError(f"非法埃及界定义 sign={s_idx}: {sign_terms}")
            totals[ruler] += end_deg - prev
            prev = end_deg
        if prev != 30:
            raise AssertionError(f"星座 {ZODIAC_SIGNS[s_idx]} 埃及界总度数不为 30°: {prev}")
    expected = {"saturn": 57, "jupiter": 79, "mars": 66, "venus": 82, "mercury": 76}
    if totals != expected or sum(totals.values()) != 360:
        raise AssertionError(f"埃及界五行星总度数不满足古典不变量: got={totals}, expected={expected}")
    return totals


_EGYPTIAN_TERM_TOTALS = _verify_egyptian_terms_invariants()


# =============================================================================
# Backend Resolution & Low-Level Ephemeris Adapters
# =============================================================================

def _resolve_ephemeris_backend(ephemeris_backend: str = "auto") -> tuple[str, str, str]:
    """Resolve ephemeris backend to (backend_id, license_id, engine_label).

    CRITICAL LICENSE GATE: `auto` NEVER resolves to `swisseph` (AGPL-3.0), even when
    `pyswisseph` happens to be installed in the Python environment.
    """
    if not isinstance(ephemeris_backend, str) or ephemeris_backend not in VALID_EPHEMERIS_BACKENDS:
        raise ValueError(
            f"非法 ephemeris_backend: {ephemeris_backend!r}（允许值: {list(VALID_EPHEMERIS_BACKENDS)}）"
        )
    if ephemeris_backend == "auto":
        bsp_env = os.getenv("HERMETIC_JPL_BSP_PATH", "").strip()
        if bsp_env and Path(bsp_env).is_file() and HAS_SKYFIELD:
            return ("skyfield_jpl", "MIT+PD-JPL", f"skyfield_jpl ({Path(bsp_env).name})")
        if HAS_ASTRONOMY_ENGINE:
            return ("astronomy_engine", "MIT", "astronomy_engine (MIT VSOP87/ELP2000)")
        raise RuntimeError(
            "未安装默认 MIT 星历主引擎 astronomy-engine，请运行: pip install 'astronomy-engine>=2.1.19'"
        )
    if ephemeris_backend == "astronomy_engine":
        if not HAS_ASTRONOMY_ENGINE:
            raise RuntimeError(
                "未安装 astronomy-engine，请运行: pip install 'astronomy-engine>=2.1.19'"
            )
        return ("astronomy_engine", "MIT", "astronomy_engine (MIT VSOP87/ELP2000)")
    if ephemeris_backend == "skyfield_jpl":
        if not HAS_SKYFIELD:
            raise RuntimeError(
                "未安装可选后端 skyfield，请运行: pip install 'hermetic-canon-db[skyfield]'"
            )
        bsp_env = os.getenv("HERMETIC_JPL_BSP_PATH", "").strip()
        if not bsp_env or not Path(bsp_env).is_file():
            raise RuntimeError(
                "使用 skyfield_jpl 后端必须通过环境变量 HERMETIC_JPL_BSP_PATH 指定真实存在的 NASA/JPL .bsp 星历文件"
            )
        return ("skyfield_jpl", "MIT+PD-JPL", f"skyfield_jpl ({Path(bsp_env).name})")
    # Explicit `swisseph` opt-in only
    if not HAS_SWISSEPH:
        raise RuntimeError(
            "未安装可选对照后端 pyswisseph，请运行: pip install 'hermetic-canon-db[swisseph]'"
        )
    swe = _load_swisseph()
    ephe_path = os.getenv("SWISSEPH_PATH", "").strip()
    if ephe_path and Path(ephe_path).exists():
        swe.set_ephe_path(ephe_path)
        return ("swisseph", "AGPL-3.0-optional", f"swisseph SWIEPH ({ephe_path})")
    return ("swisseph", "AGPL-3.0-optional", "swisseph MOSEPH (optional cross-check)")


def _load_swisseph() -> Any:
    import swisseph as swe  # Lazy import strictly gated behind explicit `ephemeris_backend="swisseph"`
    return swe


def _load_skyfield_ephemeris() -> tuple[Any, Any]:
    bsp_env = os.getenv("HERMETIC_JPL_BSP_PATH", "").strip()
    bsp_path = str(Path(bsp_env).resolve())
    if bsp_path not in _SKYFIELD_CACHE:
        from skyfield.api import load, load_file
        ts = load.timescale(builtin=True)
        eph = load_file(bsp_path)
        _SKYFIELD_CACHE[bsp_path] = (ts, eph)
    return _SKYFIELD_CACHE[bsp_path]


def _validate_lat_lon(lat: float, lon: float) -> None:
    if isinstance(lat, bool) or isinstance(lon, bool):
        raise ValueError(f"经纬度不可为布尔值: lat={lat!r}, lon={lon!r}")
    if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError(f"经纬度必须为有限实数: lat={lat!r}, lon={lon!r}")
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"纬度越界（必须在 [-90.0, 90.0] 内）: lat={lat}")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"经度越界（必须在 [-180.0, 180.0] 内）: lon={lon}")


def _validate_house_system(house_system: str) -> str:
    if not isinstance(house_system, str) or house_system not in VALID_HOUSE_SYSTEMS:
        raise ValueError(
            f"非法 house_system: {house_system!r}（允许值: {list(VALID_HOUSE_SYSTEMS)}）"
        )
    return house_system


def _validate_angle_mode(angle_mode: str) -> str:
    if not isinstance(angle_mode, str) or angle_mode not in VALID_ANGLE_MODES:
        raise ValueError(
            f"非法 angle_mode: {angle_mode!r}（允许值: {list(VALID_ANGLE_MODES)}）"
        )
    return angle_mode


def _ensure_utc(dt_obj: dt.datetime | None) -> dt.datetime:
    if dt_obj is None:
        return dt.datetime.now(dt.timezone.utc)
    return dt_obj.replace(tzinfo=dt.timezone.utc) if dt_obj.tzinfo is None else dt_obj.astimezone(dt.timezone.utc)


def utc_to_jd(utc_dt: dt.datetime | None) -> float:
    """Pure-Python proleptic Gregorian UTC datetime -> Julian Day (UT), matching J2000.0 = 2451545.0."""
    u = _ensure_utc(utc_dt)
    return 2451545.0 + (u - _J2000_UTC).total_seconds() / 86400.0


def jd_to_utc(jd: float) -> dt.datetime:
    """Pure-Python Julian Day (UT) -> UTC datetime rounded to nearest second (matching isoformat precision)."""
    sec_offset = round((float(jd) - 2451545.0) * 86400.0)
    return _J2000_UTC + dt.timedelta(seconds=sec_offset)


def angular_sep(lon1: float, lon2: float) -> float:
    diff = abs((lon1 - lon2) % 360.0)
    return min(diff, 360.0 - diff)


def _signed_delta_deg(a: float, b: float) -> float:
    d = (a - b + 180.0) % 360.0 - 180.0
    return 180.0 if d == -180.0 else d


def normalize_purpose_keywords(purpose_keyword: str | None = None, purpose_keywords: list[str] | None = None) -> list[str]:
    raw = ([purpose_keyword] if purpose_keyword else []) + (list(purpose_keywords) if purpose_keywords else [])
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        s = str(item).strip()
        if not s:
            continue
        low, matched_cn = s.lower(), False
        for cn_key, en_list in BILINGUAL_PURPOSE_MAP.items():
            if cn_key in s:
                matched_cn = True
                for en in en_list:
                    if en not in seen:
                        seen.add(en)
                        out.append(en)
        if any("a" <= ch <= "z" for ch in low) or not matched_cn:
            if low not in seen:
                seen.add(low)
                out.append(low)
    return out


_ASTRO_BODY_MAP: dict[str, Any] = (
    {
        "sun": _astronomy.Body.Sun,
        "moon": _astronomy.Body.Moon,
        "mercury": _astronomy.Body.Mercury,
        "venus": _astronomy.Body.Venus,
        "mars": _astronomy.Body.Mars,
        "jupiter": _astronomy.Body.Jupiter,
        "saturn": _astronomy.Body.Saturn,
    }
    if HAS_ASTRONOMY_ENGINE
    else {}
)

_SKYFIELD_BODY_KEYS: dict[str, tuple[str, ...]] = {
    "sun": ("sun",),
    "moon": ("moon",),
    "mercury": ("mercury", "mercury barycenter"),
    "venus": ("venus", "venus barycenter"),
    "mars": ("mars", "mars barycenter"),
    "jupiter": ("jupiter barycenter", "jupiter"),
    "saturn": ("saturn barycenter", "saturn"),
}


def _calc_planet_lon_lat_once(jd: float, planet: str, backend: str) -> tuple[float, float]:
    """Apparent geocentric true ecliptic longitude & latitude of date (degrees)."""
    if backend == "astronomy_engine":
        t = _astronomy.Time(float(jd) - 2451545.0)
        gv = _astronomy.GeoVector(_ASTRO_BODY_MAP[planet], t, True)
        ev = _astronomy.RotateVector(_astronomy.Rotation_EQJ_ECT(t), gv)
        sph = _astronomy.SphereFromVector(ev)
        return (float(sph.lon) % 360.0, float(sph.lat))
    if backend == "skyfield_jpl":
        ts, eph = _load_skyfield_ephemeris()
        t = ts.ut1_jd(float(jd))
        earth = eph["earth"]
        target = None
        for key in _SKYFIELD_BODY_KEYS[planet]:
            if key in eph:
                target = eph[key]
                break
        if target is None:
            raise RuntimeError(f"JPL BSP 文件缺少天体 {planet!r}")
        lat_ang, lon_ang, _ = earth.at(t).observe(target).apparent().ecliptic_latlon(epoch="date")
        return (float(lon_ang.degrees) % 360.0, float(lat_ang.degrees))
    if backend == "swisseph":
        swe = _load_swisseph()
        ephe_path = os.getenv("SWISSEPH_PATH", "").strip()
        flg = swe.FLG_SWIEPH if (ephe_path and Path(ephe_path).exists()) else swe.FLG_MOSEPH
        p_map = {
            "sun": swe.SUN,
            "moon": swe.MOON,
            "mercury": swe.MERCURY,
            "venus": swe.VENUS,
            "mars": swe.MARS,
            "jupiter": swe.JUPITER,
            "saturn": swe.SATURN,
        }
        xx, _ = swe.calc_ut(float(jd), p_map[planet], flg)
        return (float(xx[0]) % 360.0, float(xx[1]))
    raise ValueError(f"Unsupported backend: {backend}")


def _calc_planet_lon_speed(jd: float, planet: str, ephemeris_backend: str = "auto") -> tuple[float, float]:
    """Return (apparent_ecliptic_lon_deg, daily_speed_deg_per_day)."""
    backend, _, _ = _resolve_ephemeris_backend(ephemeris_backend)
    if backend == "swisseph":
        swe = _load_swisseph()
        ephe_path = os.getenv("SWISSEPH_PATH", "").strip()
        flg = (swe.FLG_SWIEPH if (ephe_path and Path(ephe_path).exists()) else swe.FLG_MOSEPH) | swe.FLG_SPEED
        p_map = {
            "sun": swe.SUN,
            "moon": swe.MOON,
            "mercury": swe.MERCURY,
            "venus": swe.VENUS,
            "mars": swe.MARS,
            "jupiter": swe.JUPITER,
            "saturn": swe.SATURN,
        }
        xx, _ = swe.calc_ut(float(jd), p_map[planet], flg)
        return (float(xx[0]) % 360.0, float(xx[3]))
    lon0, _ = _calc_planet_lon_lat_once(jd, planet, backend)
    dt_d = 1.0 / 48.0  # +/- 30 min central finite difference -> < 1e-5 deg/day truncation error
    lon_m, _ = _calc_planet_lon_lat_once(jd - dt_d, planet, backend)
    lon_p, _ = _calc_planet_lon_lat_once(jd + dt_d, planet, backend)
    speed = _signed_delta_deg(lon_p, lon_m) / (2.0 * dt_d)
    return (lon0, float(speed))


def _calc_planet_equatorial_of_date(jd: float, planet: str, backend: str) -> tuple[float, float]:
    """Return apparent geocentric (ra_deg_of_date, dec_deg_of_date) for Parans computation."""
    if backend == "astronomy_engine":
        t = _astronomy.Time(float(jd) - 2451545.0)
        gv = _astronomy.GeoVector(_ASTRO_BODY_MAP[planet], t, True)
        eqd = _astronomy.RotateVector(_astronomy.Rotation_EQJ_EQD(t), gv)
        ra_rad = math.atan2(eqd.y, eqd.x) % (2.0 * math.pi)
        r_norm = math.sqrt(eqd.x * eqd.x + eqd.y * eqd.y + eqd.z * eqd.z)
        dec_rad = math.asin(max(-1.0, min(1.0, eqd.z / max(1e-12, r_norm))))
        return (math.degrees(ra_rad) % 360.0, math.degrees(dec_rad))
    # Convert ecliptic of date -> equatorial of date via true obliquity eps
    lon_deg, lat_deg = _calc_planet_lon_lat_once(jd, planet, backend)
    eps_rad, _ = _true_obliquity_and_gast(jd, backend)
    lam, bet = math.radians(lon_deg), math.radians(lat_deg)
    xe = math.cos(bet) * math.cos(lam)
    ye = math.cos(bet) * math.sin(lam)
    ze = math.sin(bet)
    ce, se = math.cos(eps_rad), math.sin(eps_rad)
    xq = xe
    yq = ye * ce - ze * se
    zq = ye * se + ze * ce
    ra_deg = math.degrees(math.atan2(yq, xq)) % 360.0
    dec_deg = math.degrees(math.asin(max(-1.0, min(1.0, zq))))
    return (ra_deg, dec_deg)


def _true_obliquity_and_gast(jd: float, backend: str) -> tuple[float, float]:
    """Return (true_obliquity_eps_rad, gast_deg) at Julian Day `jd`."""
    if backend == "astronomy_engine":
        t = _astronomy.Time(float(jd) - 2451545.0)
        rm = _astronomy.Rotation_EQD_ECT(t).rot
        eps_rad = math.atan2(float(rm[2][1]), float(rm[2][2]))
        gast_deg = (float(_astronomy.SiderealTime(t)) * 15.0) % 360.0
        return (eps_rad, gast_deg)
    if backend == "skyfield_jpl":
        ts, _ = _load_skyfield_ephemeris()
        t = ts.ut1_jd(float(jd))
        gast_deg = (float(t.gast) * 15.0) % 360.0
        if HAS_ASTRONOMY_ENGINE:
            ta = _astronomy.Time(float(jd) - 2451545.0)
            rm = _astronomy.Rotation_EQD_ECT(ta).rot
            eps_rad = math.atan2(float(rm[2][1]), float(rm[2][2]))
        else:
            T = (float(jd) - 2451545.0) / 36525.0
            eps_rad = math.radians((84381.448 - 46.8150 * T - 0.00059 * T * T + 0.001813 * T * T * T) / 3600.0)
        return (eps_rad, gast_deg)
    if backend == "swisseph":
        swe = _load_swisseph()
        xx, _ = swe.calc_ut(float(jd), swe.ECL_NUT, 0)
        eps_rad = math.radians(float(xx[0]))
        gast_deg = (float(swe.sidtime(float(jd))) * 15.0) % 360.0
        return (eps_rad, gast_deg)
    raise ValueError(f"Unsupported backend: {backend}")


# =============================================================================
# Sun Rise/Set & Classical Planetary Hours
# =============================================================================

def _sun_apparent_disc_center_alt_deg(jd: float, lat: float, lon: float, alt_m: float, backend: str) -> float:
    """Apparent disc-center altitude of the Sun with standard atmospheric refraction."""
    if backend == "astronomy_engine" or HAS_ASTRONOMY_ENGINE:
        obs = _astronomy.Observer(float(lat), float(lon), float(alt_m))
        t = _astronomy.Time(float(jd) - 2451545.0)
        eq = _astronomy.Equator(_astronomy.Body.Sun, t, obs, True, True)
        hor = _astronomy.Horizon(t, obs, eq.ra, eq.dec, _astronomy.Refraction.Normal)
        return float(hor.altitude)
    # Analytic geometric fallback + Bennett standard refraction at horizon (~34')
    ra_deg, dec_deg = _calc_planet_equatorial_of_date(jd, "sun", backend)
    _, gast_deg = _true_obliquity_and_gast(jd, backend)
    ramc_deg = (gast_deg + float(lon)) % 360.0
    H = math.radians((ramc_deg - ra_deg + 180.0) % 360.0 - 180.0)
    phi, dec = math.radians(lat), math.radians(dec_deg)
    sin_h = math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(H)
    h_geom = math.degrees(math.asin(max(-1.0, min(1.0, sin_h))))
    return h_geom + (34.0 / 60.0)


def _next_sun_event(jd_start: float, lon: float, lat: float, alt: float, is_rise: bool, backend: str = "astronomy_engine") -> float:
    """Find next Sun disc-center rise (`is_rise=True`) or set (`is_rise=False`) after `jd_start`."""
    if backend == "swisseph":
        swe = _load_swisseph()
        ephe_path = os.getenv("SWISSEPH_PATH", "").strip()
        eflg = swe.FLG_SWIEPH if (ephe_path and Path(ephe_path).exists()) else swe.FLG_MOSEPH
        rsmi = (swe.CALC_RISE if is_rise else swe.CALC_SET) | swe.BIT_DISC_CENTER
        res, tret = swe.rise_trans(float(jd_start), swe.SUN, rsmi=rsmi, geopos=(float(lon), float(lat), float(alt)), flags=eflg)
        if res < 0 or tret[0] == 0.0:
            raise ValueError(f"无法计算纬度 {lat} 的日出/日落（可能处于极昼/极夜）")
        return float(tret[0])

    if HAS_ASTRONOMY_ENGINE:
        obs = _astronomy.Observer(float(lat), float(lon), float(alt))
        t0 = _astronomy.Time(float(jd_start) - 2451545.0)
        direction = _astronomy.Direction.Rise if is_rise else _astronomy.Direction.Set
        # SearchAltitude searches airless geometric altitude; -0.583 deg (~ -35') brackets refracted disc-center = 0.0 deg
        approx = _astronomy.SearchAltitude(_astronomy.Body.Sun, obs, direction, t0, 3.0, -0.583333)
        if approx is None:
            raise ValueError(f"无法计算纬度 {lat} 的日出/日落（可能处于极昼/极夜）")
        jd_guess = float(approx.ut) + 2451545.0
        # Refine apparent refracted disc-center altitude == 0.0 via bisection/secant within +/- 6 min
        a = max(float(jd_start), jd_guess - 0.005)
        b = jd_guess + 0.005
        fa = _sun_apparent_disc_center_alt_deg(a, lat, lon, alt, backend)
        fb = _sun_apparent_disc_center_alt_deg(b, lat, lon, alt, backend)
        if fa * fb <= 0.0:
            for _ in range(16):
                mid = 0.5 * (a + b)
                fm = _sun_apparent_disc_center_alt_deg(mid, lat, lon, alt, backend)
                if abs(fm) < 1e-6 or (b - a) < 1e-8:
                    return mid
                if (is_rise and fm < 0.0) or ((not is_rise) and fm > 0.0):
                    a, fa = mid, fm
                else:
                    b, fb = mid, fm
            return 0.5 * (a + b)
        return jd_guess

    # Pure scan fallback when only skyfield_jpl is installed
    step = 1.0 / 96.0  # 15 minutes
    prev_t = float(jd_start)
    prev_f = _sun_apparent_disc_center_alt_deg(prev_t, lat, lon, alt, backend)
    for k in range(1, 290):
        cur_t = float(jd_start) + k * step
        cur_f = _sun_apparent_disc_center_alt_deg(cur_t, lat, lon, alt, backend)
        crossed = (prev_f <= 0.0 < cur_f) if is_rise else (prev_f >= 0.0 > cur_f)
        if crossed:
            a, b = prev_t, cur_t
            for _ in range(18):
                mid = 0.5 * (a + b)
                fm = _sun_apparent_disc_center_alt_deg(mid, lat, lon, alt, backend)
                if (is_rise and fm <= 0.0) or ((not is_rise) and fm >= 0.0):
                    a = mid
                else:
                    b = mid
            return 0.5 * (a + b)
        prev_t, prev_f = cur_t, cur_f
    raise ValueError(f"无法计算纬度 {lat} 的日出/日落（可能处于极昼/极夜）")


def _compute_solar_day_brackets(
    jd_ut: float,
    lat: float,
    lon: float,
    alt: float = 0.0,
    backend: str = "astronomy_engine",
) -> tuple[float, float, float, str]:
    sr_prev = _next_sun_event(jd_ut - 1.5, lon, lat, alt, True, backend)
    while True:
        sr_next = _next_sun_event(sr_prev + 0.25, lon, lat, alt, True, backend)
        if sr_next > jd_ut:
            break
        sr_prev = sr_next
    ss_curr = _next_sun_event(sr_prev + 0.05, lon, lat, alt, False, backend)
    if not (sr_prev < ss_curr < sr_next):
        raise ValueError("日出/日落序列异常")
    return sr_prev, ss_curr, sr_next, WEEKDAY_TO_PLANET[jd_to_utc(sr_prev + lon / 360.0).weekday()]


def _hour_from_brackets(jd_ut: float, sr_prev: float, ss_curr: float, sr_next: float, day_ruler: str) -> dict[str, Any]:
    day_start_idx = CHALDEAN_ORDER.index(day_ruler)
    if jd_ut < ss_curr:
        is_day, hour_len_days = True, (ss_curr - sr_prev) / 12.0
        hour_in_half = min(11, max(0, int((jd_ut - sr_prev) / hour_len_days)))
        hour_index_24, h_start = hour_in_half, sr_prev + hour_in_half * hour_len_days
    else:
        is_day, hour_len_days = False, (sr_next - ss_curr) / 12.0
        hour_in_half = min(11, max(0, int((jd_ut - ss_curr) / hour_len_days)))
        hour_index_24, h_start = 12 + hour_in_half, ss_curr + hour_in_half * hour_len_days
    h_end = h_start + hour_len_days
    return {
        "planetary_day_ruler": day_ruler,
        "planetary_hour_ruler": CHALDEAN_ORDER[(day_start_idx + hour_index_24) % 7],
        "is_daytime": is_day,
        "hour_number_in_half": hour_in_half + 1,
        "hour_number_in_day": hour_index_24 + 1,
        "hour_duration_minutes": round(hour_len_days * 1440.0, 2),
        "hour_start_utc": jd_to_utc(h_start).isoformat(),
        "hour_end_utc": jd_to_utc(h_end).isoformat(),
        "hour_start_jd": h_start,
        "hour_end_jd": h_end,
        "sunrise_utc": jd_to_utc(sr_prev).isoformat(),
        "sunset_utc": jd_to_utc(ss_curr).isoformat(),
        "next_sunrise_utc": jd_to_utc(sr_next).isoformat(),
    }


def compute_planetary_hour(
    jd_ut: float,
    lat: float,
    lon: float,
    alt: float = 0.0,
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    _validate_lat_lon(lat, lon)
    backend, _, _ = _resolve_ephemeris_backend(ephemeris_backend)
    res = _hour_from_brackets(jd_ut, *_compute_solar_day_brackets(jd_ut, lat, lon, alt, backend))
    res.pop("hour_start_jd", None)
    res.pop("hour_end_jd", None)
    return res


# =============================================================================
# 5-Level Classical Essential Dignities, Almuten, Arabic Lots & Antiscia
# =============================================================================

def lookup_egyptian_term_ruler(lon_deg: float) -> tuple[str, int, int]:
    """Return (term_ruler, bound_start_deg, bound_end_deg) within the sign for `lon_deg`."""
    lon = float(lon_deg) % 360.0
    sign_idx = int(lon // 30.0) % 12
    deg_in_sign = lon - sign_idx * 30.0
    prev = 0
    for end_deg, ruler in EGYPTIAN_TERMS[sign_idx]:
        if deg_in_sign < end_deg or end_deg == 30:
            return (ruler, prev, end_deg)
        prev = end_deg
    return (EGYPTIAN_TERMS[sign_idx][-1][1], 25, 30)


def lookup_chaldean_face_ruler(lon_deg: float) -> tuple[str, int]:
    """Return (face_ruler, decan_index_1_to_36) matching Picatrix 36-decan Chaldean order starting Mars at Aries 0°."""
    lon = float(lon_deg) % 360.0
    decan_idx0 = min(35, int(lon // 10.0))
    # Aries 1st decan = Mars (index 2 in CHALDEAN_ORDER = [saturn, jupiter, mars, sun, venus, mercury, moon])
    return (CHALDEAN_ORDER[(2 + decan_idx0) % 7], decan_idx0 + 1)


def score_degree_dignities(lon_deg: float, is_daytime: bool = True) -> dict[str, Any]:
    """Evaluate all 5 positive classical essential dignity rulers & points at an ecliptic longitude."""
    lon = float(lon_deg) % 360.0
    sign_idx = int(lon // 30.0) % 12
    sign_name = ZODIAC_SIGNS[sign_idx]
    dom_ruler = SIGN_DOMICILE_RULER[sign_idx]
    exalt_ruler = next((p for p, s in EXALTATIONS.items() if s == sign_idx), None)
    elem = SIGN_ELEMENTS[sign_idx]
    trip_day, trip_night, trip_part = DOROTHEAN_TRIPLICITY[elem]
    trip_active = trip_day if is_daytime else trip_night
    term_ruler, term_start, term_end = lookup_egyptian_term_ruler(lon)
    face_ruler, decan_index = lookup_chaldean_face_ruler(lon)

    points: dict[str, int] = {p: 0 for p in CLASSICAL_PLANETS}
    reasons: dict[str, list[str]] = {p: [] for p in CLASSICAL_PLANETS}

    points[dom_ruler] += 5
    reasons[dom_ruler].append(f"domicile_{sign_name}(+5)")
    if exalt_ruler is not None:
        points[exalt_ruler] += 4
        reasons[exalt_ruler].append(f"exaltation_{sign_name}(+4)")
    points[trip_active] += 3
    reasons[trip_active].append(f"triplicity_{elem}_{'day' if is_daytime else 'night'}(+3)")
    points[term_ruler] += 2
    reasons[term_ruler].append(f"term_{sign_name}_{term_start}_{term_end}(+2)")
    points[face_ruler] += 1
    reasons[face_ruler].append(f"face_decan_{decan_index}(+1)")

    return {
        "longitude_deg": round(lon, 4),
        "sign": sign_name,
        "degree_in_sign": round(lon % 30.0, 4),
        "element": elem,
        "domicile_ruler": dom_ruler,
        "exaltation_ruler": exalt_ruler,
        "triplicity_ruler_active": trip_active,
        "triplicity_rulers": {"day": trip_day, "night": trip_night, "participating": trip_part},
        "term_ruler": term_ruler,
        "term_bounds_deg": [term_start, term_end],
        "face_ruler": face_ruler,
        "decan_index": decan_index,
        "points_by_planet": points,
        "reasons_by_planet": {p: r for p, r in reasons.items() if r},
    }


def evaluate_planet_dignity(
    jd_ut: float,
    planet: str,
    sun_lon_cache: float | None = None,
    is_daytime: bool = True,
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    lon, speed = _calc_planet_lon_speed(jd_ut, planet, ephemeris_backend=ephemeris_backend)
    sign_idx = int(lon // 30.0) % 12
    sign_name = ZODIAC_SIGNS[sign_idx]
    deg_info = score_degree_dignities(lon, is_daytime=is_daytime)

    dignities: list[str] = []
    positive_5level: list[str] = []
    debilities: list[str] = []
    breakdown = {
        "domicile": 0,
        "exaltation": 0,
        "triplicity": 0,
        "term": 0,
        "face": 0,
        "detriment": 0,
        "fall": 0,
    }

    if sign_idx in DOMICILES[planet]:
        tag = f"domicile_{sign_name}"
        dignities.append(tag)
        positive_5level.append(tag)
        breakdown["domicile"] = 5
    if sign_idx == EXALTATIONS[planet]:
        tag = f"exaltation_{sign_name}"
        dignities.append(tag)
        positive_5level.append(tag)
        breakdown["exaltation"] = 4
    if deg_info["triplicity_ruler_active"] == planet:
        tag = f"triplicity_{deg_info['element']}_{'day' if is_daytime else 'night'}"
        dignities.append(tag)
        positive_5level.append(tag)
        breakdown["triplicity"] = 3
    if deg_info["term_ruler"] == planet:
        b0, b1 = deg_info["term_bounds_deg"]
        tag = f"term_{sign_name}_{b0}_{b1}"
        dignities.append(tag)
        positive_5level.append(tag)
        breakdown["term"] = 2
    if deg_info["face_ruler"] == planet:
        tag = f"face_decan_{deg_info['decan_index']}"
        dignities.append(tag)
        positive_5level.append(tag)
        breakdown["face"] = 1

    if any((d + 6) % 12 == sign_idx for d in DOMICILES[planet]):
        debilities.append(f"detriment_{sign_name}")
        breakdown["detriment"] = -5
    if (EXALTATIONS[planet] + 6) % 12 == sign_idx:
        debilities.append(f"fall_{sign_name}")
        breakdown["fall"] = -4

    dignity_score = sum(breakdown.values())
    # Strict classical Peregrine: zero positive 5-level essential dignities (even if in detriment/fall)
    is_peregrine = len(positive_5level) == 0

    is_retrograde = (planet not in ("sun", "moon")) and (speed < 0.0)
    solar_condition, sun_sep = "n/a", 0.0
    if planet != "sun":
        sun_lon = (
            sun_lon_cache
            if sun_lon_cache is not None
            else _calc_planet_lon_speed(jd_ut, "sun", ephemeris_backend=ephemeris_backend)[0]
        )
        sun_sep = round(angular_sep(lon, sun_lon), 4)
        if sun_sep <= 0.2833:
            solar_condition = "cazimi"
            dignities.append("cazimi")
        elif sun_sep <= 8.5:
            solar_condition = "combust"
            debilities.append("combust")
        elif sun_sep <= 17.0:
            solar_condition = "under_the_beams"
            debilities.append("under_the_beams")
        else:
            solar_condition = "free_from_beams"

    return {
        "planet": planet,
        "longitude_deg": round(lon, 4),
        "sign": sign_name,
        "degree_in_sign": round(lon % 30.0, 4),
        "speed_deg_per_day": round(speed, 5),
        "is_retrograde": is_retrograde,
        "sun_separation_deg": sun_sep,
        "solar_condition": solar_condition,
        "essential_dignities": dignities,
        "positive_5level_dignities": positive_5level,
        "essential_debilities": debilities,
        "dignity_breakdown": breakdown,
        "dignity_score": dignity_score,
        "is_peregrine": is_peregrine,
        "domicile_ruler": deg_info["domicile_ruler"],
        "exaltation_ruler": deg_info["exaltation_ruler"],
        "triplicity_ruler_active": deg_info["triplicity_ruler_active"],
        "term_ruler": deg_info["term_ruler"],
        "face_ruler": deg_info["face_ruler"],
    }


# =============================================================================
# 3 Classical House Systems: Whole-Sign, Alcabitius & Regiomontanus
# =============================================================================

def compute_classical_house_cusps(
    jd_ut: float,
    lat: float,
    lon: float,
    house_system: str = "whole_sign",
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    """Compute ASC, MC, and 12 house cusps for `whole_sign`, `alcabitius`, or `regiomontanus`."""
    _validate_lat_lon(lat, lon)
    hsys = _validate_house_system(house_system)
    if hsys in ("alcabitius", "regiomontanus") and abs(float(lat)) > 66.5:
        raise ValueError(
            f"象限宫位制 {hsys} 在极圈高纬度退化（|lat|={abs(float(lat)):.4f}° > 66.5°），请改用 whole_sign 整宫制"
        )
    backend, _, _ = _resolve_ephemeris_backend(ephemeris_backend)

    if backend == "swisseph":
        swe = _load_swisseph()
        code = {"whole_sign": b"W", "alcabitius": b"B", "regiomontanus": b"R"}[hsys]
        cusps_raw, ascmc = swe.houses(float(jd_ut), float(lat), float(lon), code)
        asc_deg = float(ascmc[0]) % 360.0
        mc_deg = float(ascmc[1]) % 360.0
        cusps = [float(c) % 360.0 for c in cusps_raw[:12]]
        return {
            "system": hsys,
            "ascendant_deg": asc_deg,
            "mc_deg": mc_deg,
            "descendant_deg": (asc_deg + 180.0) % 360.0,
            "ic_deg": (mc_deg + 180.0) % 360.0,
            "cusps_deg": cusps,
        }

    eps, gast_deg = _true_obliquity_and_gast(jd_ut, backend)
    ramc_deg = (gast_deg + float(lon)) % 360.0
    ramc = math.radians(ramc_deg)
    phi = math.radians(float(lat))

    mc_deg = math.degrees(math.atan2(math.sin(ramc), math.cos(ramc) * math.cos(eps))) % 360.0
    asc_deg = math.degrees(
        math.atan2(math.cos(ramc), -(math.sin(ramc) * math.cos(eps) + math.tan(phi) * math.sin(eps)))
    ) % 360.0
    dsc_deg = (asc_deg + 180.0) % 360.0
    ic_deg = (mc_deg + 180.0) % 360.0

    if hsys == "whole_sign":
        asc_sign_idx = int(asc_deg // 30.0) % 12
        cusps = [float(((asc_sign_idx + i) % 12) * 30.0) for i in range(12)]
    elif hsys == "alcabitius":
        asc_rad = math.radians(asc_deg)
        ra_asc = math.atan2(math.sin(asc_rad) * math.cos(eps), math.cos(asc_rad)) % (2.0 * math.pi)
        dsa = (ra_asc - ramc) % (2.0 * math.pi)
        nsa_half = math.pi - dsa  # RA arc from ASC eastward to IC (ramc + pi)

        def _ra_to_ecl(ra_r: float) -> float:
            return math.degrees(math.atan2(math.sin(ra_r), math.cos(ra_r) * math.cos(eps))) % 360.0

        c11 = _ra_to_ecl(ramc + dsa / 3.0)
        c12 = _ra_to_ecl(ramc + 2.0 * dsa / 3.0)
        c2 = _ra_to_ecl(ra_asc + nsa_half / 3.0)
        c3 = _ra_to_ecl(ra_asc + 2.0 * nsa_half / 3.0)
        cusps = [
            asc_deg,
            c2,
            c3,
            ic_deg,
            (c11 + 180.0) % 360.0,
            (c12 + 180.0) % 360.0,
            dsc_deg,
            (c2 + 180.0) % 360.0,
            (c3 + 180.0) % 360.0,
            mc_deg,
            c11,
            c12,
        ]
    else:
        # Regiomontanus: great circles through North/South horizon points & 30-deg trisections of Celestial Equator
        N = (-math.sin(phi) * math.cos(ramc), -math.sin(phi) * math.sin(ramc), math.cos(phi))

        def _reg_cusp(F_deg: float) -> float:
            F = math.radians(F_deg)
            Q = (math.cos(ramc + F), math.sin(ramc + F), 0.0)
            nx = N[1] * Q[2] - N[2] * Q[1]
            ny = N[2] * Q[0] - N[0] * Q[2]
            nz = N[0] * Q[1] - N[1] * Q[0]
            a_coef = nx
            b_coef = ny * math.cos(eps) + nz * math.sin(eps)
            lam = math.atan2(-a_coef, b_coef)
            v_eq = (math.cos(lam), math.sin(lam) * math.cos(eps), math.sin(lam) * math.sin(eps))
            if (v_eq[0] * Q[0] + v_eq[1] * Q[1] + v_eq[2] * Q[2]) < 0.0:
                lam += math.pi
            return math.degrees(lam) % 360.0

        c11 = _reg_cusp(30.0)
        c12 = _reg_cusp(60.0)
        c2 = _reg_cusp(120.0)
        c3 = _reg_cusp(150.0)
        cusps = [
            asc_deg,
            c2,
            c3,
            ic_deg,
            (c11 + 180.0) % 360.0,
            (c12 + 180.0) % 360.0,
            dsc_deg,
            (c2 + 180.0) % 360.0,
            (c3 + 180.0) % 360.0,
            mc_deg,
            c11,
            c12,
        ]

    return {
        "system": hsys,
        "ascendant_deg": asc_deg,
        "mc_deg": mc_deg,
        "descendant_deg": dsc_deg,
        "ic_deg": ic_deg,
        "cusps_deg": cusps,
    }


def locate_longitude_in_houses(lon_deg: float, cusps_deg: list[float]) -> int:
    """Return 1-indexed house number (1..12) containing `lon_deg` given 12 CCW house cusps."""
    lon = float(lon_deg) % 360.0
    for idx in range(12):
        c_cur = cusps_deg[idx] % 360.0
        c_nxt = cusps_deg[(idx + 1) % 12] % 360.0
        span = (c_nxt - c_cur) % 360.0
        if span <= 0.0:
            continue
        offset = (lon - c_cur) % 360.0
        if offset < span:
            return idx + 1
    return 1


def evaluate_houses(
    jd_ut: float,
    lat: float,
    lon: float,
    target_planet: str,
    target_lon: float,
    moon_lon: float,
    sun_lon_cache: float | None = None,
    house_system: str = "whole_sign",
    is_daytime: bool = True,
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    _validate_lat_lon(lat, lon)
    hsys = _validate_house_system(house_system)
    cusp_data = compute_classical_house_cusps(
        jd_ut, lat, lon, house_system=hsys, ephemeris_backend=ephemeris_backend
    )
    asc_deg = cusp_data["ascendant_deg"]
    mc_deg = cusp_data["mc_deg"]
    cusps = cusp_data["cusps_deg"]

    asc_sign_idx = int(asc_deg // 30.0) % 12
    mc_sign_idx = int(mc_deg // 30.0) % 12
    asc_sign = ZODIAC_SIGNS[asc_sign_idx]
    asc_ruler = SIGN_DOMICILE_RULER[asc_sign_idx]

    target_house = locate_longitude_in_houses(target_lon, cusps)
    moon_house = locate_longitude_in_houses(moon_lon, cusps)
    house_class, house_score_delta = HOUSE_SCORING[target_house]

    asc_ruler_state = evaluate_planet_dignity(
        jd_ut,
        asc_ruler,
        sun_lon_cache=sun_lon_cache,
        is_daytime=is_daytime,
        ephemeris_backend=ephemeris_backend,
    )
    asc_ruler_house = locate_longitude_in_houses(asc_ruler_state["longitude_deg"], cusps)

    return {
        "available": True,
        "system": hsys,
        "ascendant_deg": round(asc_deg, 4),
        "ascendant_sign": asc_sign,
        "mc_deg": round(mc_deg, 4),
        "mc_sign": ZODIAC_SIGNS[mc_sign_idx],
        "descendant_deg": round(cusp_data["descendant_deg"], 4),
        "ic_deg": round(cusp_data["ic_deg"], 4),
        "cusps_deg": [round(c, 4) for c in cusps],
        "ascendant_ruler": asc_ruler,
        "ascendant_ruler_house": asc_ruler_house,
        "ascendant_ruler_afflicted": asc_ruler_state["is_retrograde"] or (asc_ruler_state["solar_condition"] == "combust"),
        "ascendant_ruler_state": {
            "sign": asc_ruler_state["sign"],
            "is_retrograde": asc_ruler_state["is_retrograde"],
            "solar_condition": asc_ruler_state["solar_condition"],
            "essential_dignities": asc_ruler_state["essential_dignities"],
            "dignity_score": asc_ruler_state["dignity_score"],
            "is_peregrine": asc_ruler_state["is_peregrine"],
        },
        "target_planet_house": target_house,
        "target_planet_house_class": house_class,
        "house_score_delta": house_score_delta,
        "is_angular": target_house in (1, 4, 7, 10),
        "is_malefic_house": target_house in (6, 8, 12),
        "moon_house": moon_house,
    }


def evaluate_whole_sign_houses(
    jd_ut: float,
    lat: float,
    lon: float,
    target_planet: str,
    target_lon: float,
    moon_lon: float,
    sun_lon_cache: float | None = None,
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    """Backward-compatible wrapper for Whole-Sign houses."""
    return evaluate_houses(
        jd_ut,
        lat,
        lon,
        target_planet,
        target_lon,
        moon_lon,
        sun_lon_cache=sun_lon_cache,
        house_system="whole_sign",
        ephemeris_backend=ephemeris_backend,
    )


def compute_arabic_lots(
    asc_deg: float,
    sun_lon: float,
    moon_lon: float,
    is_daytime: bool,
    cusps_deg: list[float],
) -> dict[str, Any]:
    """Compute sect-reversed classical Arabic Lots of Fortune & Spirit."""
    if is_daytime:
        fortune_lon = (asc_deg + moon_lon - sun_lon) % 360.0
        spirit_lon = (asc_deg + sun_lon - moon_lon) % 360.0
        f_formula = "ASC + Moon - Sun (day)"
        s_formula = "ASC + Sun - Moon (day)"
    else:
        fortune_lon = (asc_deg + sun_lon - moon_lon) % 360.0
        spirit_lon = (asc_deg + moon_lon - sun_lon) % 360.0
        f_formula = "ASC + Sun - Moon (night)"
        s_formula = "ASC + Moon - Sun (night)"

    def _pack_lot(lon_val: float, formula: str) -> dict[str, Any]:
        s_idx = int(lon_val // 30.0) % 12
        term_r, _, _ = lookup_egyptian_term_ruler(lon_val)
        face_r, _ = lookup_chaldean_face_ruler(lon_val)
        return {
            "longitude_deg": round(lon_val, 4),
            "sign": ZODIAC_SIGNS[s_idx],
            "degree_in_sign": round(lon_val % 30.0, 4),
            "house": locate_longitude_in_houses(lon_val, cusps_deg),
            "domicile_ruler": SIGN_DOMICILE_RULER[s_idx],
            "term_ruler": term_r,
            "face_ruler": face_r,
            "formula": formula,
        }

    return {
        "is_daytime": bool(is_daytime),
        "lot_of_fortune": _pack_lot(fortune_lon, f_formula),
        "lot_of_spirit": _pack_lot(spirit_lon, s_formula),
    }


def compute_antiscia_contacts(
    planet_lons: dict[str, float],
    target_planet: str,
    asc_deg: float | None = None,
    mc_deg: float | None = None,
    orb_deg: float = 1.5,
) -> dict[str, Any]:
    """Compute Cancer-Capricorn solstitial Antiscia (180 - lambda) & Contra-Antiscia (360 - lambda)."""
    by_planet: dict[str, dict[str, Any]] = {}
    for p, plon in planet_lons.items():
        ant = (180.0 - float(plon)) % 360.0
        cnt = (360.0 - float(plon)) % 360.0
        by_planet[p] = {
            "planet_longitude_deg": round(float(plon) % 360.0, 4),
            "antiscion_deg": round(ant, 4),
            "antiscion_sign": ZODIAC_SIGNS[int(ant // 30.0) % 12],
            "contra_antiscion_deg": round(cnt, 4),
            "contra_antiscion_sign": ZODIAC_SIGNS[int(cnt // 30.0) % 12],
        }

    ref_points: list[tuple[str, float]] = [(p, float(lon) % 360.0) for p, lon in planet_lons.items()]
    if asc_deg is not None:
        ref_points.append(("ascendant", float(asc_deg) % 360.0))
    if mc_deg is not None:
        ref_points.append(("mc", float(mc_deg) % 360.0))

    contacts: list[dict[str, Any]] = []
    for p, info in by_planet.items():
        for ref_name, ref_lon in ref_points:
            if ref_name == p:
                continue
            sep_a = angular_sep(info["antiscion_deg"], ref_lon)
            if sep_a <= orb_deg:
                contacts.append({
                    "source_planet": p,
                    "reflection_type": "antiscion",
                    "reflection_deg": info["antiscion_deg"],
                    "contact_point": ref_name,
                    "contact_deg": round(ref_lon, 4),
                    "orb_deg": round(sep_a, 4),
                })
            sep_c = angular_sep(info["contra_antiscion_deg"], ref_lon)
            if sep_c <= orb_deg:
                contacts.append({
                    "source_planet": p,
                    "reflection_type": "contra_antiscion",
                    "reflection_deg": info["contra_antiscion_deg"],
                    "contact_point": ref_name,
                    "contact_deg": round(ref_lon, 4),
                    "orb_deg": round(sep_c, 4),
                })
    contacts.sort(key=lambda x: (x["source_planet"] != target_planet, x["orb_deg"]))
    return {
        "orb_deg": orb_deg,
        "target_planet": by_planet[target_planet],
        "by_planet": by_planet,
        "active_contacts": contacts,
    }


def find_prenatal_syzygy(jd_ut: float, ephemeris_backend: str = "auto") -> dict[str, Any]:
    """Find the most recent New Moon or Full Moon strictly at or prior to `jd_ut`."""
    backend, _, _ = _resolve_ephemeris_backend(ephemeris_backend)

    def _elong_mod180(t_jd: float) -> tuple[float, float, float]:
        s_lon, _ = _calc_planet_lon_lat_once(t_jd, "sun", backend)
        m_lon, _ = _calc_planet_lon_lat_once(t_jd, "moon", backend)
        diff = (m_lon - s_lon) % 360.0
        # Signed distance to nearest multiple of 180 deg: wraps cleanly around 0 (New Moon) or 180 (Full Moon)
        folded = (diff + 90.0) % 180.0 - 90.0
        return (folded, s_lon, m_lon)

    step = 0.25  # 6-hour backward scan (~3 deg lunar elongation step)
    cur_t = float(jd_ut)
    cur_f, _, _ = _elong_mod180(cur_t)
    bracket_a = bracket_b = None
    for _ in range(72):  # 18 days max (> half synodic month 14.77d)
        prv_t = cur_t - step
        prv_f, _, _ = _elong_mod180(prv_t)
        # Moon moves faster than Sun so folded increases with time (prv_f <= 0 <= cur_f across syzygy)
        if prv_f <= 0.0 <= cur_f and abs(cur_f - prv_f) < 60.0:
            bracket_a, bracket_b = prv_t, cur_t
            break
        cur_t, cur_f = prv_t, prv_f

    if bracket_a is None or bracket_b is None:
        bracket_a, bracket_b = float(jd_ut) - 15.0, float(jd_ut)

    a, b = bracket_a, bracket_b
    for _ in range(24):
        mid = 0.5 * (a + b)
        fm, _, _ = _elong_mod180(mid)
        if abs(fm) < 1e-6 or (b - a) < 1e-7:
            a = b = mid
            break
        if fm <= 0.0:
            a = mid
        else:
            b = mid
    syz_jd = 0.5 * (a + b)
    _, s_lon, m_lon = _elong_mod180(syz_jd)
    is_new = angular_sep(m_lon, s_lon) < 90.0
    syz_lon = m_lon % 360.0
    s_idx = int(syz_lon // 30.0) % 12
    return {
        "type": "new_moon_conjunction" if is_new else "full_moon_opposition",
        "utc": jd_to_utc(syz_jd).isoformat(),
        "longitude_deg": round(syz_lon, 4),
        "sign": ZODIAC_SIGNS[s_idx],
        "degree_in_sign": round(syz_lon % 30.0, 4),
    }


def compute_almuten_summary(
    jd_ut: float,
    sun_lon: float,
    moon_lon: float,
    asc_deg: float,
    fortune_lon: float,
    is_daytime: bool,
    day_ruler: str,
    hour_ruler: str,
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    """Compute classical 5-Hyleg Electional Almuten (Sun, Moon, ASC, Lot of Fortune, Prenatal Syzygy)."""
    syzygy = find_prenatal_syzygy(jd_ut, ephemeris_backend=ephemeris_backend)
    hyleg_inputs = {
        "sun": sun_lon,
        "moon": moon_lon,
        "ascendant": asc_deg,
        "lot_of_fortune": fortune_lon,
        "prenatal_syzygy": syzygy["longitude_deg"],
    }
    essential_totals: dict[str, int] = {p: 0 for p in CLASSICAL_PLANETS}
    hyleg_details: dict[str, Any] = {}
    for name, deg in hyleg_inputs.items():
        sc = score_degree_dignities(deg, is_daytime=is_daytime)
        for p, pts in sc["points_by_planet"].items():
            essential_totals[p] += pts
        hyleg_details[name] = {
            "longitude_deg": sc["longitude_deg"],
            "sign": sc["sign"],
            "degree_in_sign": sc["degree_in_sign"],
            "points_by_planet": {p: v for p, v in sc["points_by_planet"].items() if v > 0},
        }

    day_hour_bonus: dict[str, int] = {p: 0 for p in CLASSICAL_PLANETS}
    day_hour_bonus[day_ruler] += 7
    day_hour_bonus[hour_ruler] += 6
    total_scores = {p: essential_totals[p] + day_hour_bonus[p] for p in CLASSICAL_PLANETS}

    max_ess = max(essential_totals.values())
    ess_winners = [p for p in CLASSICAL_PLANETS if essential_totals[p] == max_ess]
    max_tot = max(total_scores.values())
    tot_winners = [p for p in CLASSICAL_PLANETS if total_scores[p] == max_tot]

    return {
        "prenatal_syzygy": syzygy,
        "hyleg_points": hyleg_details,
        "essential_scores_by_planet": essential_totals,
        "day_hour_bonus_by_planet": day_hour_bonus,
        "total_scores_by_planet": total_scores,
        "essential_almuten_planet": ess_winners[0],
        "essential_tied_planets": ess_winners,
        "almuten_planet": tot_winners[0],
        "top_score": max_tot,
        "tied_planets": tot_winners,
    }


# =============================================================================
# Moon Void of Course & Lunar Mansions
# =============================================================================

def _detect_exact_aspect_crossing(prv_s: float, cur_s: float, prv_o: float, cur_o: float) -> int | None:
    if abs(prv_s) < 10.0 and abs(cur_s) < 10.0 and ((prv_s < 0.0 <= cur_s) or (prv_s > 0.0 >= cur_s)):
        return 0
    if abs(prv_o) < 10.0 and abs(cur_o) < 10.0 and ((prv_o < 0.0 <= cur_o) or (prv_o > 0.0 >= cur_o)):
        return 180
    abs_prv, abs_cur = abs(prv_s), abs(cur_s)
    if abs(abs_cur - abs_prv) < 6.0:
        for asp in (60, 90, 120):
            if (abs_prv - asp < 0.0 <= abs_cur - asp) or (abs_prv - asp > 0.0 >= abs_cur - asp):
                return asp
    return None


def check_moon_void_of_course(jd_ut: float, ephemeris_backend: str = "auto") -> dict[str, Any]:
    backend, _, _ = _resolve_ephemeris_backend(ephemeris_backend)
    m_lon0, _ = _calc_planet_lon_lat_once(jd_ut, "moon", backend)
    start_sign = int(m_lon0 // 30.0) % 12
    others = [p for p in CLASSICAL_PLANETS if p != "moon"]
    coarse_step, fine_step, prev_jd = 1.0 / 48.0, 1.0 / 240.0, jd_ut

    init_lons = {p: _calc_planet_lon_lat_once(jd_ut, p, backend)[0] for p in others}
    prev_signed = {p: _signed_delta_deg(m_lon0, init_lons[p]) for p in others}
    prev_opp = {p: ((m_lon0 - init_lons[p]) % 360.0) - 180.0 for p in others}

    for k in range(1, 160):
        t_jd = jd_ut + k * coarse_step
        m_lon, _ = _calc_planet_lon_lat_once(t_jd, "moon", backend)
        if int(m_lon // 30.0) % 12 != start_sign:
            f_prev_s, f_prev_o = dict(prev_signed), dict(prev_opp)
            for fk in range(1, 6):
                f_jd = prev_jd + fk * fine_step
                fm_lon, _ = _calc_planet_lon_lat_once(f_jd, "moon", backend)
                if int(fm_lon // 30.0) % 12 != start_sign:
                    return {
                        "is_void_of_course": True,
                        "moon_sign": ZODIAC_SIGNS[start_sign],
                        "next_aspect": None,
                        "leaves_sign_approx_utc": jd_to_utc(f_jd).isoformat(),
                    }
                for p in others:
                    fp_lon, _ = _calc_planet_lon_lat_once(f_jd, p, backend)
                    cs = _signed_delta_deg(fm_lon, fp_lon)
                    co = ((fm_lon - fp_lon) % 360.0) - 180.0
                    asp = _detect_exact_aspect_crossing(f_prev_s[p], cs, f_prev_o[p], co)
                    if asp is not None:
                        return {
                            "is_void_of_course": False,
                            "moon_sign": ZODIAC_SIGNS[start_sign],
                            "next_aspect": {
                                "target_planet": p,
                                "aspect_deg": asp,
                                "approx_exact_utc": jd_to_utc(f_jd).isoformat(),
                            },
                        }
                    f_prev_s[p], f_prev_o[p] = cs, co
            return {
                "is_void_of_course": True,
                "moon_sign": ZODIAC_SIGNS[start_sign],
                "next_aspect": None,
                "leaves_sign_approx_utc": jd_to_utc(t_jd).isoformat(),
            }
        for p in others:
            p_lon, _ = _calc_planet_lon_lat_once(t_jd, p, backend)
            cur_s = _signed_delta_deg(m_lon, p_lon)
            cur_o = ((m_lon - p_lon) % 360.0) - 180.0
            asp = _detect_exact_aspect_crossing(prev_signed[p], cur_s, prev_opp[p], cur_o)
            if asp is not None:
                return {
                    "is_void_of_course": False,
                    "moon_sign": ZODIAC_SIGNS[start_sign],
                    "next_aspect": {
                        "target_planet": p,
                        "aspect_deg": asp,
                        "approx_exact_utc": jd_to_utc(t_jd).isoformat(),
                    },
                }
            prev_signed[p], prev_opp[p] = cur_s, cur_o
        prev_jd = t_jd
    return {"is_void_of_course": False, "moon_sign": ZODIAC_SIGNS[start_sign], "next_aspect": None}


def lookup_lunar_mansion_from_db(sqlite_path: Path, moon_lon: float, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    mansion_idx, own_conn = min(28, int((moon_lon % 360.0) / (360.0 / 28.0)) + 1), conn is None
    db = conn or sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        row = db.execute(
            """SELECT entity_id, mansion_index, arabic_name_translit, latin_name, start_deg, end_deg,
                      primary_purposes_json, prohibited_purposes_json, manuscript_folio,
                      talismanic_image_json, suffumigation_json, correspondences_json, witness_id, locator
               FROM lunar_mansions WHERE mansion_index = ?""",
            (mansion_idx,),
        ).fetchone()
        if not row:
            return {"mansion_index": mansion_idx, "error": "not_found_in_canon_db"}
        return {
            "entity_id": row[0],
            "mansion_index": row[1],
            "arabic_name": row[2],
            "latin_name": row[3],
            "bounds_deg": [row[4], row[5]],
            "primary_purposes": json.loads(row[6]),
            "prohibited_purposes": json.loads(row[7]),
            "manuscript_folio": row[8],
            "talismanic_image": json.loads(row[9]),
            "suffumigation": json.loads(row[10]),
            "correspondences": json.loads(row[11]),
            "witness_id": row[12],
            "locator": row[13],
        }
    finally:
        if own_conn:
            db.close()


# =============================================================================
# Primary Classical Planetary Election Evaluation & Window Search
# =============================================================================

def evaluate_election(
    sqlite_path: Path,
    target_planet: str,
    lat: float,
    lon: float,
    utc_dt: dt.datetime | None = None,
    alt: float = 0.0,
    purpose_keyword: str | None = None,
    purpose_keywords: list[str] | None = None,
    forbid_malefic_houses: bool = False,
    house_system: str = "whole_sign",
    ephemeris_backend: str = "auto",
    _precomputed_hour: dict[str, Any] | None = None,
    _db_conn: sqlite3.Connection | None = None,
    _skip_voc_on_hard_fail: bool = False,
    _lightweight_window_scan: bool = False,
) -> dict[str, Any]:
    _validate_lat_lon(lat, lon)
    hsys = _validate_house_system(house_system)
    if hsys in ("alcabitius", "regiomontanus") and abs(float(lat)) > 66.5:
        raise ValueError(
            f"象限宫位制 {hsys} 在极圈高纬度退化（|lat|={abs(float(lat)):.4f}° > 66.5°），请改用 whole_sign 整宫制"
        )
    backend, ephe_lic, ephe_label = _resolve_ephemeris_backend(ephemeris_backend)
    planet = target_planet.lower().strip()
    if planet not in CLASSICAL_PLANETS:
        raise ValueError(f"非法古典行星名: {target_planet}")

    now_utc = _ensure_utc(utc_dt)
    jd = utc_to_jd(now_utc)
    norm_keywords = normalize_purpose_keywords(purpose_keyword, purpose_keywords)
    p_hour = (
        {k: v for k, v in _precomputed_hour.items() if k not in ("hour_start_jd", "hour_end_jd")}
        if _precomputed_hour is not None
        else compute_planetary_hour(jd, lat, lon, alt, ephemeris_backend=backend)
    )
    is_day = bool(p_hour["is_daytime"])

    sun_lon, _ = _calc_planet_lon_lat_once(jd, "sun", backend)
    p_state = evaluate_planet_dignity(jd, planet, sun_lon_cache=sun_lon, is_daytime=is_day, ephemeris_backend=backend)
    moon_state = evaluate_planet_dignity(jd, "moon", sun_lon_cache=sun_lon, is_daytime=is_day, ephemeris_backend=backend)
    mansion = lookup_lunar_mansion_from_db(sqlite_path, moon_state["longitude_deg"], conn=_db_conn)
    houses = evaluate_houses(
        jd,
        lat,
        lon,
        planet,
        p_state["longitude_deg"],
        moon_state["longitude_deg"],
        sun_lon_cache=sun_lon,
        house_system=hsys,
        is_daytime=is_day,
        ephemeris_backend=backend,
    )

    violations: list[str] = []
    warnings: list[str] = []
    score = 0
    if p_hour["planetary_hour_ruler"] == planet:
        score += 40
    else:
        violations.append(f"当前为 {p_hour['planetary_hour_ruler']} 时，非目标 {planet} 时")
    if p_hour["planetary_day_ruler"] == planet:
        score += 20
    else:
        warnings.append(f"当前为 {p_hour['planetary_day_ruler']} 日，非目标 {planet} 日")

    # Classical dignity scoring: full +25 for major (domicile/exaltation/cazimi), scaled bonus for minor (triplicity/term/face)
    if any(d.startswith(("domicile_", "exaltation_")) or d == "cazimi" for d in p_state["essential_dignities"]):
        score += 25
    elif p_state["positive_5level_dignities"]:
        score += min(18, max(5, p_state["dignity_score"] * 3))
    elif p_state["is_peregrine"]:
        warnings.append(f"{planet} 游走无依（Peregrine）")
        score -= 5

    if p_state["is_retrograde"]:
        violations.append(f"{planet} 逆行")
        score -= 35
    if p_state["solar_condition"] == "combust":
        violations.append(f"{planet} 焦伤")
        score -= 35
    elif p_state["solar_condition"] == "under_the_beams":
        warnings.append(f"{planet} 日光下")
        score -= 10
    if any(d.startswith(("detriment_", "fall_")) for d in p_state["essential_debilities"]):
        warnings.append(f"{planet} 陷/落")
        score -= 15

    if houses.get("available"):
        score += houses["house_score_delta"]
        if houses["is_malefic_house"]:
            (violations if forbid_malefic_houses else warnings).append(
                f"{planet} 落入 {hsys} 凶宫第 {houses['target_planet_house']} 宫"
            )
        if houses["ascendant_ruler_afflicted"]:
            warnings.append(f"上升主星 {houses['ascendant_ruler']} 受克")
            score -= 10

    if norm_keywords and isinstance(mansion.get("prohibited_purposes"), list):
        proh_hits = [kw for kw in norm_keywords if any(kw in p.lower() for p in mansion["prohibited_purposes"])]
        prim_hits = [
            kw for kw in norm_keywords if kw not in proh_hits and any(kw in p.lower() for p in mansion.get("primary_purposes", []))
        ]
        if proh_hits:
            violations.append(f"月宿 {mansion['latin_name']} 禁忌意图 {proh_hits}")
            score -= 25
        elif prim_hits:
            score += 15

    if _skip_voc_on_hard_fail and violations:
        voc = {"is_void_of_course": None, "skipped_due_to_prior_violation": True, "moon_sign": moon_state["sign"], "next_aspect": None}
    else:
        voc = check_moon_void_of_course(jd, ephemeris_backend=backend)
        if voc["is_void_of_course"]:
            violations.append("月亮空亡")
            score -= 30

    arabic_lots = compute_arabic_lots(
        houses["ascendant_deg"],
        sun_lon,
        moon_state["longitude_deg"],
        is_daytime=is_day,
        cusps_deg=houses["cusps_deg"],
    )

    if _lightweight_window_scan and violations:
        antiscia = None
        almuten_summary = None
    else:
        planet_lons = {
            p: (
                sun_lon
                if p == "sun"
                else (
                    moon_state["longitude_deg"]
                    if p == "moon"
                    else (
                        p_state["longitude_deg"]
                        if p == planet
                        else _calc_planet_lon_lat_once(jd, p, backend)[0]
                    )
                )
            )
            for p in CLASSICAL_PLANETS
        }
        antiscia = compute_antiscia_contacts(
            planet_lons,
            target_planet=planet,
            asc_deg=houses["ascendant_deg"],
            mc_deg=houses["mc_deg"],
            orb_deg=1.5,
        )
        almuten_summary = compute_almuten_summary(
            jd_ut=jd,
            sun_lon=sun_lon,
            moon_lon=moon_state["longitude_deg"],
            asc_deg=houses["ascendant_deg"],
            fortune_lon=arabic_lots["lot_of_fortune"]["longitude_deg"],
            is_daytime=is_day,
            day_ruler=p_hour["planetary_day_ruler"],
            hour_ruler=p_hour["planetary_hour_ruler"],
            ephemeris_backend=backend,
        )

    return {
        "verdict": "COMPLIANT" if not violations else "NON_COMPLIANT",
        "election_score": score,
        "ephemeris_engine": ephe_label,
        "ephemeris_backend": backend,
        "ephemeris_license": ephe_lic,
        "evaluated_utc": now_utc.isoformat(),
        "location": {"latitude": lat, "longitude": lon, "altitude_m": alt},
        "target_planet": planet,
        "house_system": hsys,
        "normalized_purpose_keywords": norm_keywords,
        "violations": violations,
        "warnings": warnings,
        "planetary_hour": p_hour,
        "houses": houses,
        "target_planet_state": p_state,
        "moon_state": {
            "longitude_deg": moon_state["longitude_deg"],
            "sign": moon_state["sign"],
            "dignity_score": moon_state["dignity_score"],
            "is_peregrine": moon_state["is_peregrine"],
            "void_of_course": voc,
        },
        "arabic_lots": arabic_lots,
        "antiscia": antiscia,
        "almuten_summary": almuten_summary,
        "lunar_mansion": mansion,
    }


def search_next_windows(
    sqlite_path: Path,
    target_planet: str,
    lat: float,
    lon: float,
    start_utc: dt.datetime | None = None,
    horizon_days: int = 14,
    require_planetary_day: bool = False,
    max_results: int = 5,
    purpose_keyword: str | None = None,
    purpose_keywords: list[str] | None = None,
    forbid_malefic_houses: bool = False,
    house_system: str = "whole_sign",
    ephemeris_backend: str = "auto",
) -> list[dict[str, Any]]:
    _validate_lat_lon(lat, lon)
    hsys = _validate_house_system(house_system)
    backend, _, _ = _resolve_ephemeris_backend(ephemeris_backend)
    planet = target_planet.lower().strip()
    if planet not in CLASSICAL_PLANETS:
        raise ValueError(f"非法古典行星名: {target_planet}")
    if isinstance(horizon_days, bool) or not (1 <= horizon_days <= 60):
        raise ValueError(f"horizon_days 越界（必须在 1..60 内）: {horizon_days}")
    if isinstance(max_results, bool) or not (1 <= max_results <= 50):
        raise ValueError(f"max_results 越界（必须在 1..50 内）: {max_results}")

    # Validate polar guard up front for quadrant house systems
    if hsys in ("alcabitius", "regiomontanus") and abs(float(lat)) > 66.5:
        raise ValueError(
            f"象限宫位制 {hsys} 在极圈高纬度退化（|lat|={abs(float(lat)):.4f}° > 66.5°），请改用 whole_sign 整宫制"
        )

    start_dt = _ensure_utc(start_utc)
    end_dt = start_dt + dt.timedelta(days=horizon_days)
    cur_jd, end_jd = utc_to_jd(start_dt), utc_to_jd(end_dt)
    found: list[dict[str, Any]] = []
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        while cur_jd < end_jd:
            sr_prev, ss_curr, sr_next, day_ruler = _compute_solar_day_brackets(cur_jd, lat, lon, 0.0, backend)
            if require_planetary_day and day_ruler != planet:
                cur_jd = sr_next + 30.0 / 86400.0
                continue
            day_len = (ss_curr - sr_prev) / 12.0
            night_len = (sr_next - ss_curr) / 12.0
            day_start_idx = CHALDEAN_ORDER.index(day_ruler)
            for h24 in range(24):
                if CHALDEAN_ORDER[(day_start_idx + h24) % 7] != planet:
                    continue
                h_start = (sr_prev + h24 * day_len) if h24 < 12 else (ss_curr + (h24 - 12) * night_len)
                h_end = h_start + (day_len if h24 < 12 else night_len)
                if h_end <= cur_jd or h_start >= end_jd:
                    continue
                mid_jd = 0.5 * (h_start + h_end)
                ph = _hour_from_brackets(mid_jd, sr_prev, ss_curr, sr_next, day_ruler)
                ev = evaluate_election(
                    sqlite_path,
                    planet,
                    lat,
                    lon,
                    jd_to_utc(mid_jd),
                    purpose_keyword=purpose_keyword,
                    purpose_keywords=purpose_keywords,
                    forbid_malefic_houses=forbid_malefic_houses,
                    house_system=hsys,
                    ephemeris_backend=backend,
                    _precomputed_hour=ph,
                    _db_conn=conn,
                    _skip_voc_on_hard_fail=True,
                    _lightweight_window_scan=True,
                )
                if ev["verdict"] == "COMPLIANT":
                    h_info = ev["houses"]
                    found.append({
                        "window_start_utc": ph["hour_start_utc"],
                        "window_end_utc": ph["hour_end_utc"],
                        "planetary_day": ph["planetary_day_ruler"],
                        "hour_number_in_day": ph["hour_number_in_day"],
                        "is_daytime": ph["is_daytime"],
                        "election_score": ev["election_score"],
                        "house_system": hsys,
                        "ephemeris_backend": backend,
                        "ascendant_sign": h_info.get("ascendant_sign"),
                        "target_house": h_info.get("target_planet_house"),
                        "target_house_class": h_info.get("target_planet_house_class"),
                        "dignities": ev["target_planet_state"]["essential_dignities"],
                        "dignity_score": ev["target_planet_state"]["dignity_score"],
                        "almuten_planet": ev["almuten_summary"]["almuten_planet"] if ev.get("almuten_summary") else None,
                        "lot_of_fortune_sign": ev["arabic_lots"]["lot_of_fortune"]["sign"],
                        "warnings": ev["warnings"],
                        "lunar_mansion": f"#{ev['lunar_mansion'].get('mansion_index')} {ev['lunar_mansion'].get('latin_name')}",
                    })
            cur_jd = sr_next + 30.0 / 86400.0
    finally:
        conn.close()
    found.sort(key=lambda x: (-x["election_score"], x["window_start_utc"]))
    return found[:max_results]


# =============================================================================
# 15 Behenian Fixed Stars: Ecliptic, True Mundane Horizon, Heliacal & Parans
# =============================================================================

def _ang_sep_deg(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d


def _validate_orb_deg(orb_deg: float, name: str = "orb_deg", max_v: float = 3.0) -> float:
    if isinstance(orb_deg, bool) or not isinstance(orb_deg, (int, float)):
        raise ValueError(f"{name} 必须为数值（禁止布尔值）: {orb_deg!r}")
    val = float(orb_deg)
    if not (0.1 <= val <= max_v):
        raise ValueError(f"{name} 越界（必须在 0.1..{max_v} 内）: {val}")
    return val


def compute_fixed_star_ecliptic(
    star_row: dict[str, Any],
    jd_ut: float,
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    """Compute ecliptic & equatorial coordinates of date for a Behenian fixed star.

    Uses deterministic IAU 1976 Lieske precession + Hipparcos proper motion by default
    (zero AGPL dependency); uses `swisseph_fixstar2` ONLY when `ephemeris_backend="swisseph"`
    is explicitly passed AND `sefstars.txt` is present in `SWISSEPH_PATH`.
    """
    if ephemeris_backend == "swisseph" and HAS_SWISSEPH:
        ephe_dir = os.environ.get("SWISSEPH_PATH", "")
        if ephe_dir and (Path(ephe_dir) / "sefstars.txt").is_file():
            try:
                swe = _load_swisseph()
                star_key = star_row["traditional_name"].split("(")[0].strip()
                xx, _stname, _ret = swe.fixstar2_ut(star_key, float(jd_ut), swe.FLG_SWIEPH)
                lon_deg = float(xx[0]) % 360.0
                lat_deg = float(xx[1])
                eq_xx, _, _ = swe.fixstar2_ut(star_key, float(jd_ut), swe.FLG_SWIEPH | swe.FLG_EQUATORIAL)
                sign_idx = int(lon_deg // 30.0) % 12
                return {
                    "longitude_deg": round(lon_deg, 6),
                    "latitude_deg": round(lat_deg, 6),
                    "ra_deg_of_date": round(float(eq_xx[0]) % 360.0, 6),
                    "dec_deg_of_date": round(float(eq_xx[1]), 6),
                    "sign": ZODIAC_SIGNS[sign_idx],
                    "deg_in_sign": round(lon_deg % 30.0, 4),
                    "ephemeris_source": "swisseph_fixstar2",
                }
            except Exception:
                pass

    T = (float(jd_ut) - 2451545.0) / 36525.0
    years = T * 100.0

    ra0 = math.radians(float(star_row["ra_deg_j2000"]))
    dec0 = math.radians(float(star_row["dec_deg_j2000"]))
    pm_ra_mas = float(star_row.get("pm_ra_mas_yr", 0.0))
    pm_dec_mas = float(star_row.get("pm_dec_mas_yr", 0.0))

    cos_dec0 = max(1e-9, math.cos(dec0))
    d_ra_rad = math.radians((pm_ra_mas * years) / 3600000.0) / cos_dec0
    d_dec_rad = math.radians((pm_dec_mas * years) / 3600000.0)
    ra_pm = ra0 + d_ra_rad
    dec_pm = max(-math.pi / 2.0, min(math.pi / 2.0, dec0 + d_dec_rad))

    x0 = math.cos(dec_pm) * math.cos(ra_pm)
    y0 = math.cos(dec_pm) * math.sin(ra_pm)
    z0 = math.sin(dec_pm)

    arcsec_to_rad = math.pi / (180.0 * 3600.0)
    zeta = (2306.2181 * T + 0.30188 * T * T + 0.017998 * T * T * T) * arcsec_to_rad
    z_ang = (2306.2181 * T + 1.09468 * T * T + 0.018203 * T * T * T) * arcsec_to_rad
    theta = (2004.3109 * T - 0.42665 * T * T - 0.041833 * T * T * T) * arcsec_to_rad

    cz, sz = math.cos(zeta), math.sin(zeta)
    ct, st = math.cos(theta), math.sin(theta)
    cZ, sZ = math.cos(z_ang), math.sin(z_ang)

    p11 = cz * ct * cZ - sz * sZ
    p12 = -sz * ct * cZ - cz * sZ
    p13 = -st * cZ
    p21 = cz * ct * sZ + sz * cZ
    p22 = -sz * ct * sZ + cz * cZ
    p23 = -st * sZ
    p31 = cz * st
    p32 = -sz * st
    p33 = ct

    x1 = p11 * x0 + p12 * y0 + p13 * z0
    y1 = p21 * x0 + p22 * y0 + p23 * z0
    z1 = p31 * x0 + p32 * y0 + p33 * z0

    ra_of_date_deg = math.degrees(math.atan2(y1, x1)) % 360.0
    dec_of_date_deg = math.degrees(math.asin(max(-1.0, min(1.0, z1))))

    eps_arcsec = 84381.448 - 46.8150 * T - 0.00059 * T * T + 0.001813 * T * T * T
    eps = eps_arcsec * arcsec_to_rad
    ce, se = math.cos(eps), math.sin(eps)

    xe = x1
    ye = y1 * ce + z1 * se
    ze = -y1 * se + z1 * ce

    lon_deg = math.degrees(math.atan2(ye, xe)) % 360.0
    lat_deg = math.degrees(math.asin(max(-1.0, min(1.0, ze))))
    sign_idx = int(lon_deg // 30.0) % 12
    return {
        "longitude_deg": round(lon_deg, 6),
        "latitude_deg": round(lat_deg, 6),
        "ra_deg_of_date": round(ra_of_date_deg, 6),
        "dec_deg_of_date": round(dec_of_date_deg, 6),
        "sign": ZODIAC_SIGNS[sign_idx],
        "deg_in_sign": round(lon_deg % 30.0, 4),
        "ephemeris_source": "iau1976_j2000_precession",
    }


def _horizontal_from_eq(ra_deg: float, dec_deg: float, ramc_deg: float, lat_deg: float) -> tuple[float, float, float]:
    """Return (altitude_deg, azimuth_deg, signed_hour_angle_deg in [-180, 180))."""
    ha_deg = (ramc_deg - ra_deg + 180.0) % 360.0 - 180.0
    H = math.radians(ha_deg)
    phi = math.radians(lat_deg)
    dec = math.radians(dec_deg)
    sin_h = math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(H)
    alt_deg = math.degrees(math.asin(max(-1.0, min(1.0, sin_h))))
    az_deg = math.degrees(
        math.atan2(-math.sin(H) * math.cos(dec), math.cos(phi) * math.sin(dec) - math.sin(phi) * math.cos(dec) * math.cos(H))
    ) % 360.0
    return (alt_deg, az_deg, ha_deg)


def _solve_sidereal_ha_jd(jd_ref: float, lon_deg: float, ra_star_deg: float, target_ha_deg: float, backend: str) -> float:
    """Solve for JD nearest to `jd_ref` (within +/- 0.5 sidereal day) where star Hour Angle == `target_ha_deg`."""
    sidereal_rate = 360.985647366  # deg / solar day
    t_jd = float(jd_ref)
    for _ in range(5):
        _, gast_deg = _true_obliquity_and_gast(t_jd, backend)
        ramc_deg = (gast_deg + float(lon_deg)) % 360.0
        cur_ha = (ramc_deg - ra_star_deg + 180.0) % 360.0 - 180.0
        err_deg = _signed_delta_deg(target_ha_deg, cur_ha)
        t_jd += err_deg / sidereal_rate
    return t_jd


def compute_fixed_star_mundane_and_parans(
    star_row: dict[str, Any],
    star_pos: dict[str, Any],
    jd_ut: float,
    lat: float,
    lon: float,
    orb_deg: float,
    paran_orb_deg: float,
    backend: str,
    include_parans_and_heliacal: bool = True,
) -> dict[str, Any]:
    """Compute true mundane horizon altitude/azimuth, diurnal class, 4 diurnal crossings, heliacal visibility & Parans."""
    ra_s = float(star_pos["ra_deg_of_date"])
    dec_s = float(star_pos["dec_deg_of_date"])
    _, gast_deg = _true_obliquity_and_gast(jd_ut, backend)
    ramc_deg = (gast_deg + float(lon)) % 360.0

    alt_deg, az_deg, ha_deg = _horizontal_from_eq(ra_s, dec_s, ramc_deg, lat)
    phi_r = math.radians(lat)
    dec_r = math.radians(dec_s)

    if abs(lat) >= 89.999:
        cos_h0 = -2.0 if (lat * dec_s > 0) else 2.0
    else:
        cos_h0 = -math.tan(phi_r) * math.tan(dec_r)

    if cos_h0 <= -1.0:
        diurnal_class = "circumpolar_never_sets"
        h0_deg = None
    elif cos_h0 >= 1.0:
        diurnal_class = "never_rises"
        h0_deg = None
    else:
        diurnal_class = "rises_and_sets"
        h0_deg = math.degrees(math.acos(cos_h0))

    jd_culm = _solve_sidereal_ha_jd(jd_ut, lon, ra_s, 0.0, backend)
    jd_anti = _solve_sidereal_ha_jd(jd_ut, lon, ra_s, 180.0, backend)
    jd_rise = _solve_sidereal_ha_jd(jd_ut, lon, ra_s, -h0_deg, backend) if h0_deg is not None else None
    jd_set = _solve_sidereal_ha_jd(jd_ut, lon, ra_s, +h0_deg, backend) if h0_deg is not None else None

    alt_culm, _, _ = _horizontal_from_eq(ra_s, dec_s, (ra_s) % 360.0, lat)
    alt_anti, _, _ = _horizontal_from_eq(ra_s, dec_s, (ra_s + 180.0) % 360.0, lat)

    on_mundane_rising = bool(diurnal_class == "rises_and_sets" and ha_deg < 0.0 and abs(alt_deg) <= orb_deg)
    on_mundane_setting = bool(diurnal_class == "rises_and_sets" and ha_deg > 0.0 and abs(alt_deg) <= orb_deg)
    on_mundane_culminating = bool(alt_culm > 0.0 and abs(ha_deg) <= orb_deg)
    anti_ha_sep = min(abs(ha_deg - 180.0), abs(ha_deg + 180.0))
    on_mundane_anti_culminating = bool(anti_ha_sep <= orb_deg)

    mundane_state = {
        "altitude_deg": round(alt_deg, 4),
        "azimuth_deg": round(az_deg, 4),
        "hour_angle_deg": round(ha_deg, 4),
        "semi_diurnal_arc_deg": round(h0_deg, 4) if h0_deg is not None else None,
        "diurnal_class": diurnal_class,
        "upper_culmination_alt_deg": round(alt_culm, 4),
        "lower_culmination_alt_deg": round(alt_anti, 4),
        "on_mundane_rising": on_mundane_rising,
        "on_mundane_upper_culmination": on_mundane_culminating,
        "on_mundane_setting": on_mundane_setting,
        "on_mundane_lower_culmination": on_mundane_anti_culminating,
        "diurnal_events_utc": {
            "rising_utc": jd_to_utc(jd_rise).isoformat() if jd_rise is not None else None,
            "upper_culmination_utc": jd_to_utc(jd_culm).isoformat(),
            "setting_utc": jd_to_utc(jd_set).isoformat() if jd_set is not None else None,
            "lower_culmination_utc": jd_to_utc(jd_anti).isoformat(),
        },
    }

    if not include_parans_and_heliacal:
        return {"mundane_state": mundane_state, "heliacal_visibility": None, "active_parans": [], "diurnal_day_parans": []}

    # Heliacal Visibility (Arcus Visionis)
    vmag = BEHENIAN_VMAG_BY_ENTITY.get(star_row["entity_id"], 1.5)
    av_deg = 10.5 + 1.4 * max(-1.5, vmag)
    sun_ra0, sun_dec0 = _calc_planet_equatorial_of_date(jd_ut, "sun", backend)
    # 3D angular separation between Sun and star
    s_r, s_d = math.radians(sun_ra0), math.radians(sun_dec0)
    cos_elong = math.sin(s_d) * math.sin(dec_r) + math.cos(s_d) * math.cos(dec_r) * math.cos(s_r - math.radians(ra_s))
    sun_elong_deg = math.degrees(math.acos(max(-1.0, min(1.0, cos_elong))))

    dep_rise = dep_set = None
    if diurnal_class == "never_rises":
        hel_phase = "below_horizon_latitude_invisible"
        is_vis = False
    elif diurnal_class == "circumpolar_never_sets":
        # Check Sun altitude at midnight / star lower culmination
        _, gast_a = _true_obliquity_and_gast(jd_anti, backend)
        s_ra_a, s_dec_a = _calc_planet_equatorial_of_date(jd_anti, "sun", backend)
        s_alt_a, _, _ = _horizontal_from_eq(s_ra_a, s_dec_a, (gast_a + lon) % 360.0, lat)
        is_vis = (-s_alt_a) >= min(av_deg, 12.0)
        hel_phase = "circumpolar_always_visible" if is_vis else "twilight_polar_summer_glare"
    else:
        assert jd_rise is not None and jd_set is not None
        _, gast_r = _true_obliquity_and_gast(jd_rise, backend)
        sr_r, sd_r = _calc_planet_equatorial_of_date(jd_rise, "sun", backend)
        s_alt_r, _, _ = _horizontal_from_eq(sr_r, sd_r, (gast_r + lon) % 360.0, lat)
        dep_rise = round(-s_alt_r, 3)

        _, gast_s = _true_obliquity_and_gast(jd_set, backend)
        sr_s, sd_s = _calc_planet_equatorial_of_date(jd_set, "sun", backend)
        s_alt_s, _, _ = _horizontal_from_eq(sr_s, sd_s, (gast_s + lon) % 360.0, lat)
        dep_set = round(-s_alt_s, 3)

        if max(dep_rise, dep_set) < av_deg or sun_elong_deg < av_deg:
            hel_phase = "combust_invisible_under_sunbeams"
            is_vis = False
        elif av_deg <= dep_rise <= av_deg + 6.0 and dep_rise >= dep_set - 4.0:
            hel_phase = "heliacal_morning_rising"
            is_vis = True
        elif av_deg <= dep_set <= av_deg + 6.0:
            hel_phase = "heliacal_evening_setting"
            is_vis = True
        else:
            hel_phase = "visible_night_sky"
            is_vis = True

    heliacal_visibility = {
        "phase": hel_phase,
        "is_visible": is_vis,
        "visual_magnitude": vmag,
        "arcus_visionis_deg": round(av_deg, 2),
        "sun_elongation_deg": round(sun_elong_deg, 3),
        "sun_depression_at_star_rise_deg": dep_rise,
        "sun_depression_at_star_set_deg": dep_set,
    }

    # Mundane Parans (co-rising / co-culminating / co-setting / co-anti-culminating with the 7 classical planets)
    def _planet_mundane_angles_at(t_jd: float) -> list[tuple[str, str, float]]:
        _, g_t = _true_obliquity_and_gast(t_jd, backend)
        rm_t = (g_t + float(lon)) % 360.0
        hits: list[tuple[str, str, float]] = []
        for pl in CLASSICAL_PLANETS:
            pra, pdec = _calc_planet_equatorial_of_date(t_jd, pl, backend)
            palt, _, pha = _horizontal_from_eq(pra, pdec, rm_t, lat)
            if pha < 0.0 and abs(palt) <= paran_orb_deg:
                hits.append((pl, "rising", abs(palt)))
            elif pha > 0.0 and abs(palt) <= paran_orb_deg:
                hits.append((pl, "setting", abs(palt)))
            if abs(pha) <= paran_orb_deg:
                hits.append((pl, "upper_culmination", abs(pha)))
            p_anti = min(abs(pha - 180.0), abs(pha + 180.0))
            if p_anti <= paran_orb_deg:
                hits.append((pl, "lower_culmination", p_anti))
        return hits

    # 1. Instantaneous active parans at `jd_ut`
    active_parans: list[dict[str, Any]] = []
    star_now_angles: list[tuple[str, float]] = []
    if diurnal_class == "rises_and_sets" and ha_deg < 0.0 and abs(alt_deg) <= paran_orb_deg:
        star_now_angles.append(("rising", abs(alt_deg)))
    if diurnal_class == "rises_and_sets" and ha_deg > 0.0 and abs(alt_deg) <= paran_orb_deg:
        star_now_angles.append(("setting", abs(alt_deg)))
    if abs(ha_deg) <= paran_orb_deg:
        star_now_angles.append(("upper_culmination", abs(ha_deg)))
    if anti_ha_sep <= paran_orb_deg:
        star_now_angles.append(("lower_culmination", anti_ha_sep))

    if star_now_angles:
        p_now = _planet_mundane_angles_at(jd_ut)
        for s_ang, s_err in star_now_angles:
            for pl, p_ang, p_err in p_now:
                active_parans.append({
                    "star_angle": s_ang,
                    "planet": pl,
                    "planet_angle": p_ang,
                    "max_orb_deg": round(max(s_err, p_err), 4),
                    "exact_utc": jd_to_utc(jd_ut).isoformat(),
                })

    # 2. Same-sidereal-day diurnal Parans across the star's 4 diurnal angle crossings
    diurnal_day_parans: list[dict[str, Any]] = []
    event_jds: list[tuple[str, float | None]] = [
        ("rising", jd_rise),
        ("upper_culmination", jd_culm),
        ("setting", jd_set),
        ("lower_culmination", jd_anti),
    ]
    for s_ang, ev_jd in event_jds:
        if ev_jd is None:
            continue
        for pl, p_ang, p_err in _planet_mundane_angles_at(ev_jd):
            diurnal_day_parans.append({
                "star_angle": s_ang,
                "planet": pl,
                "planet_angle": p_ang,
                "orb_deg": round(p_err, 4),
                "event_utc": jd_to_utc(ev_jd).isoformat(),
            })

    return {
        "mundane_state": mundane_state,
        "heliacal_visibility": heliacal_visibility,
        "active_parans": active_parans,
        "diurnal_day_parans": diurnal_day_parans,
    }


def _resolve_behenian_star(conn: sqlite3.Connection, star_query: str) -> dict[str, Any]:
    q = str(star_query).strip()
    if not q:
        raise ValueError("star_query 不能为空。")
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        """SELECT * FROM behenian_fixed_stars
           WHERE entity_id = ?
              OR lower(traditional_name) LIKE lower(?)
              OR lower(bayer_designation) LIKE lower(?)
              OR CAST(hipparcos_id AS TEXT) = ?
           ORDER BY star_index LIMIT 1""",
        (q, f"%{q}%", f"%{q}%", q),
    ).fetchone()
    if not row:
        raise ValueError(f"未在 15 颗贝赫尼恒星中找到匹配项: {star_query!r}")
    return dict(row)


def evaluate_fixed_star_election(
    sqlite_path: Path,
    star_query: str,
    lat: float,
    lon: float,
    utc_dt: dt.datetime | None = None,
    orb_deg: float = 1.0,
    angle_mode: str = "ecliptic_longitude",
    paran_orb_deg: float = 1.0,
    ephemeris_backend: str = "auto",
) -> dict[str, Any]:
    """Evaluate a Behenian fixed star electional moment (`ecliptic_longitude`, `true_mundane_horizon`, or `either`)."""
    _validate_lat_lon(lat, lon)
    orb = _validate_orb_deg(orb_deg, "orb_deg", 3.0)
    p_orb = _validate_orb_deg(paran_orb_deg, "paran_orb_deg", 3.0)
    amode = _validate_angle_mode(angle_mode)
    backend, ephe_lic, ephe_label = _resolve_ephemeris_backend(ephemeris_backend)

    now_utc = _ensure_utc(utc_dt)
    jd = utc_to_jd(now_utc)

    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        star_row = _resolve_behenian_star(conn, star_query)
        star_pos = compute_fixed_star_ecliptic(star_row, jd, ephemeris_backend=backend)
        star_lon = star_pos["longitude_deg"]

        decan_row = conn.execute(
            "SELECT entity_id, decan_index, zodiac_sign, decan_in_sign, chaldean_ruler, locator FROM picatrix_decans WHERE ? >= start_deg AND ? < end_deg LIMIT 1",
            (star_lon, star_lon),
        ).fetchone()
        decan_info = dict(decan_row) if decan_row else None
    finally:
        conn.close()

    cusp_data = compute_classical_house_cusps(jd, float(lat), float(lon), house_system="whole_sign", ephemeris_backend=backend)
    asc_deg = cusp_data["ascendant_deg"]
    mc_deg = cusp_data["mc_deg"]
    asc_sep = round(_ang_sep_deg(star_lon, asc_deg), 4)
    mc_sep = round(_ang_sep_deg(star_lon, mc_deg), 4)
    on_asc = asc_sep <= orb
    on_mc = mc_sep <= orb
    on_ecliptic_angle = on_asc or on_mc

    mundane_bundle = compute_fixed_star_mundane_and_parans(
        star_row=star_row,
        star_pos=star_pos,
        jd_ut=jd,
        lat=float(lat),
        lon=float(lon),
        orb_deg=orb,
        paran_orb_deg=p_orb,
        backend=backend,
        include_parans_and_heliacal=True,
    )
    m_state = mundane_bundle["mundane_state"]
    on_mundane_angle = bool(m_state["on_mundane_rising"] or m_state["on_mundane_upper_culmination"])

    if amode == "ecliptic_longitude":
        angle_ok = on_ecliptic_angle
    elif amode == "true_mundane_horizon":
        angle_ok = on_mundane_angle
    else:
        angle_ok = on_ecliptic_angle or on_mundane_angle

    moon_state = evaluate_planet_dignity(jd, "moon", ephemeris_backend=backend)
    moon_lon = moon_state["longitude_deg"]
    moon_star_sep = round(_ang_sep_deg(moon_lon, star_lon), 4)
    moon_aspect = None
    for asp_name, asp_deg, asp_orb in [
        ("conjunction", 0.0, max(orb, 3.0)),
        ("sextile", 60.0, 3.0),
        ("trine", 120.0, 3.0),
    ]:
        if abs(moon_star_sep - asp_deg) <= asp_orb:
            moon_aspect = asp_name
            break
    voc = check_moon_void_of_course(jd, ephemeris_backend=backend)

    violations: list[str] = []
    warnings: list[str] = []
    score = 0
    if angle_ok:
        score += 45
    else:
        if amode == "ecliptic_longitude":
            violations.append(f"恒星 {star_row['traditional_name']} 距黄道 ASC({asc_sep}°) 与 MC({mc_sep}°) 均超过容许度 {orb}°")
        elif amode == "true_mundane_horizon":
            if m_state["diurnal_class"] == "never_rises":
                violations.append(f"恒星 {star_row['traditional_name']} 在纬度 {lat}° 永不升起（地平线下不可见）")
            else:
                violations.append(
                    f"恒星 {star_row['traditional_name']} 未处于真实地平升起或上中天（当前高度角 {m_state['altitude_deg']}°，时角 {m_state['hour_angle_deg']}°，容许度 {orb}°）"
                )
        else:
            violations.append(
                f"恒星 {star_row['traditional_name']} 未在黄道 ASC/MC 或真实地平升起/上中天容许度 {orb}° 内"
            )

    if not mundane_bundle["heliacal_visibility"]["is_visible"]:
        warnings.append(f"恒星偕日可见性受限: {mundane_bundle['heliacal_visibility']['phase']}")
    if mundane_bundle["active_parans"]:
        score += 10

    if moon_aspect == "conjunction":
        score += 30
    elif moon_aspect in ("trine", "sextile"):
        score += 20
    else:
        warnings.append(f"月亮未与目标恒星形成合相/六合/三合（角距 {moon_star_sep}°）")

    if voc["is_void_of_course"]:
        violations.append("月亮空亡（Void of Course）")
        score -= 30

    return {
        "verdict": "COMPLIANT" if not violations else "NON_COMPLIANT",
        "election_score": score,
        "evaluated_utc": now_utc.isoformat(),
        "ephemeris_engine": ephe_label,
        "ephemeris_backend": backend,
        "ephemeris_license": ephe_lic,
        "angle_mode": amode,
        "location": {"latitude": float(lat), "longitude": float(lon)},
        "orb_deg": orb,
        "paran_orb_deg": p_orb,
        "star": {
            "entity_id": star_row["entity_id"],
            "traditional_name": star_row["traditional_name"],
            "bayer_designation": star_row["bayer_designation"],
            "hipparcos_id": star_row["hipparcos_id"],
            "planetary_nature": json.loads(star_row["planetary_nature_json"]),
            "gemstone": star_row["gemstone"],
            "herb": star_row["herb"],
            "witness_id": star_row["witness_id"],
            "locator": star_row["locator"],
        },
        "star_position": star_pos,
        "ephemeris_source": star_pos["ephemeris_source"],
        "angles": {
            "ascendant_deg": round(asc_deg, 4),
            "mc_deg": round(mc_deg, 4),
            "asc_separation_deg": asc_sep,
            "mc_separation_deg": mc_sep,
            "on_ascendant": on_asc,
            "on_mc": on_mc,
            "on_mundane_rising": m_state["on_mundane_rising"],
            "on_mundane_upper_culmination": m_state["on_mundane_upper_culmination"],
        },
        "mundane_state": m_state,
        "heliacal_visibility": mundane_bundle["heliacal_visibility"],
        "active_parans": mundane_bundle["active_parans"],
        "diurnal_day_parans": mundane_bundle["diurnal_day_parans"],
        "moon_state": {
            "longitude_deg": moon_lon,
            "sign": moon_state["sign"],
            "separation_to_star_deg": moon_star_sep,
            "aspect_to_star": moon_aspect,
            "void_of_course": voc,
        },
        "ruling_decan": decan_info,
        "violations": violations,
        "warnings": warnings,
    }


def search_fixed_star_windows(
    sqlite_path: Path,
    star_query: str,
    lat: float,
    lon: float,
    start_utc: dt.datetime | None = None,
    horizon_days: int = 2,
    orb_deg: float = 1.0,
    max_results: int = 5,
    angle_mode: str = "ecliptic_longitude",
    paran_orb_deg: float = 1.0,
    ephemeris_backend: str = "auto",
) -> list[dict[str, Any]]:
    """Search upcoming UTC windows when the Behenian star culminates on ASC/MC or true mundane rising/meridian."""
    _validate_lat_lon(lat, lon)
    orb = _validate_orb_deg(orb_deg, "orb_deg", 3.0)
    p_orb = _validate_orb_deg(paran_orb_deg, "paran_orb_deg", 3.0)
    amode = _validate_angle_mode(angle_mode)
    backend, _, _ = _resolve_ephemeris_backend(ephemeris_backend)

    if isinstance(horizon_days, bool) or not (1 <= int(horizon_days) <= 14):
        raise ValueError(f"horizon_days 越界（1..14）: {horizon_days!r}")
    if isinstance(max_results, bool) or not (1 <= int(max_results) <= 20):
        raise ValueError(f"max_results 越界（1..20）: {max_results!r}")

    start_dt = _ensure_utc(start_utc)
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        star_row = _resolve_behenian_star(conn, star_query)
    finally:
        conn.close()

    step_min = 3
    total_steps = int(horizon_days * 24 * 60 // step_min)
    found: list[dict[str, Any]] = []
    last_hit_step = -100
    for step in range(total_steps):
        if step - last_hit_step < 20:
            continue
        t = start_dt + dt.timedelta(minutes=step * step_min)
        jd = utc_to_jd(t)
        sp = compute_fixed_star_ecliptic(star_row, jd, ephemeris_backend=backend)

        hit_ecl = False
        hit_mun = False
        if amode in ("ecliptic_longitude", "either"):
            cd = compute_classical_house_cusps(jd, float(lat), float(lon), house_system="whole_sign", ephemeris_backend=backend)
            asc_sep = _ang_sep_deg(sp["longitude_deg"], cd["ascendant_deg"])
            mc_sep = _ang_sep_deg(sp["longitude_deg"], cd["mc_deg"])
            hit_ecl = (asc_sep <= orb) or (mc_sep <= orb)
        if amode in ("true_mundane_horizon", "either"):
            _, gast_d = _true_obliquity_and_gast(jd, backend)
            rm_d = (gast_d + float(lon)) % 360.0
            alt_d, _, ha_d = _horizontal_from_eq(sp["ra_deg_of_date"], sp["dec_deg_of_date"], rm_d, float(lat))
            phi_r, dec_r = math.radians(float(lat)), math.radians(float(sp["dec_deg_of_date"]))
            cos_h0 = -2.0 if abs(float(lat)) >= 89.999 else (-math.tan(phi_r) * math.tan(dec_r))
            rises_sets = -1.0 < cos_h0 < 1.0
            alt_culm = 90.0 - abs(float(lat) - float(sp["dec_deg_of_date"]))
            hit_mun = (rises_sets and ha_d < 0.0 and abs(alt_d) <= orb) or (alt_culm > 0.0 and abs(ha_d) <= orb)

        if hit_ecl or hit_mun:
            ev = evaluate_fixed_star_election(
                sqlite_path,
                star_row["entity_id"],
                lat,
                lon,
                t,
                orb_deg=orb,
                angle_mode=amode,
                paran_orb_deg=p_orb,
                ephemeris_backend=backend,
            )
            if ev["verdict"] == "COMPLIANT":
                if ev["angles"]["on_mundane_rising"] and amode != "ecliptic_longitude":
                    ang_label = "MUNDANE_RISING"
                    sep_val = abs(ev["mundane_state"]["altitude_deg"])
                elif ev["angles"]["on_mundane_upper_culmination"] and amode != "ecliptic_longitude":
                    ang_label = "MUNDANE_CULMINATION"
                    sep_val = abs(ev["mundane_state"]["hour_angle_deg"])
                elif ev["angles"]["on_ascendant"]:
                    ang_label = "ASC"
                    sep_val = ev["angles"]["asc_separation_deg"]
                else:
                    ang_label = "MC"
                    sep_val = ev["angles"]["mc_separation_deg"]
                found.append({
                    "utc_time": ev["evaluated_utc"],
                    "angle": ang_label,
                    "angle_mode": amode,
                    "separation_deg": round(sep_val, 4),
                    "altitude_deg": ev["mundane_state"]["altitude_deg"],
                    "heliacal_phase": ev["heliacal_visibility"]["phase"],
                    "active_parans_count": len(ev["active_parans"]),
                    "election_score": ev["election_score"],
                    "moon_aspect": ev["moon_state"]["aspect_to_star"],
                    "ephemeris_backend": backend,
                    "ephemeris_source": ev["ephemeris_source"],
                })
                last_hit_step = step
                if len(found) >= max_results:
                    break
    return found


# =============================================================================
# CLI Self-Test
# =============================================================================

def run_self_test(sqlite_path: Path) -> None:
    assert HAS_ASTRONOMY_ENGINE, "astronomy-engine (MIT) must be installed"
    assert DEFAULT_EPHEMERIS_BACKEND == "astronomy_engine" and EPHE_LICENSE == "MIT"
    assert _EGYPTIAN_TERM_TOTALS == {"saturn": 57, "jupiter": 79, "mars": 66, "venus": 82, "mercury": 76}

    # 1. Verify 36/36 Chaldean Face rulers match picatrix_decans in canon.sqlite
    if sqlite_path.is_file():
        conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            rows = conn.execute("SELECT decan_index, start_deg, chaldean_ruler FROM picatrix_decans ORDER BY decan_index").fetchall()
            assert len(rows) == 36
            for d_idx, start_d, db_ruler in rows:
                f_ruler, f_idx = lookup_chaldean_face_ruler(float(start_d) + 5.0)
                assert f_idx == d_idx and f_ruler == db_ruler, f"Decan #{d_idx} mismatch: {f_ruler} vs {db_ruler}"
        finally:
            conn.close()

    # 2. Verify 3 house systems + polar guard on quadrant systems
    t_test = dt.datetime(2026, 12, 8, 18, 0, 0, tzinfo=dt.timezone.utc)
    jd_test = utc_to_jd(t_test)
    ws = compute_classical_house_cusps(jd_test, 51.5074, -0.1278, "whole_sign", "astronomy_engine")
    alc = compute_classical_house_cusps(jd_test, 51.5074, -0.1278, "alcabitius", "astronomy_engine")
    reg = compute_classical_house_cusps(jd_test, 51.5074, -0.1278, "regiomontanus", "astronomy_engine")
    assert len(ws["cusps_deg"]) == 12 and len(alc["cusps_deg"]) == 12 and len(reg["cusps_deg"]) == 12
    assert abs(alc["cusps_deg"][10] - reg["cusps_deg"][10]) > 0.05  # 11th house cusp differs at London 51.5N
    for q_sys in ("alcabitius", "regiomontanus"):
        try:
            compute_classical_house_cusps(jd_test, 70.0, 25.0, q_sys, "astronomy_engine")
            raise AssertionError(f"Expected polar guard ValueError for {q_sys}")
        except ValueError:
            pass

    # 3. Optional cross-check against swisseph ONLY if happens to be installed (never required!)
    if HAS_SWISSEPH:
        for y, m, d, h in [(1582, 3, 20, 12), (1651, 1, 1, 0), (2026, 6, 15, 12), (2026, 12, 8, 18)]:
            jd_e = utc_to_jd(dt.datetime(y, m, d, h, 0, 0, tzinfo=dt.timezone.utc))
            for pl in CLASSICAL_PLANETS:
                lon_a, _ = _calc_planet_lon_speed(jd_e, pl, "astronomy_engine")
                lon_s, _ = _calc_planet_lon_speed(jd_e, pl, "swisseph")
                assert angular_sep(lon_a, lon_s) < 0.03, f"Epoch {y} {pl} diff={angular_sep(lon_a, lon_s)}"

    if sqlite_path.is_file():
        ev_day = evaluate_election(sqlite_path, "jupiter", 35.6762, 139.6503, dt.datetime(2026, 12, 8, 3, 0, tzinfo=dt.timezone.utc), house_system="alcabitius")
        ev_night = evaluate_election(sqlite_path, "jupiter", 35.6762, 139.6503, dt.datetime(2026, 12, 8, 15, 0, tzinfo=dt.timezone.utc), house_system="regiomontanus")
        assert ev_day["ephemeris_backend"] == "astronomy_engine" and ev_day["ephemeris_license"] == "MIT"
        assert ev_day["planetary_hour"]["is_daytime"] is True and ev_night["planetary_hour"]["is_daytime"] is False
        assert ev_day["almuten_summary"]["almuten_planet"] in CLASSICAL_PLANETS
        assert len(ev_day["antiscia"]["by_planet"]) == 7

        # Behenian circumpolar Alkaid at London (51.5074N): circumpolar_never_sets -> never rises on mundane horizon!
        ev_alk = evaluate_fixed_star_election(
            sqlite_path, "Alkaid", 51.5074, -0.1278, dt.datetime(2026, 6, 15, 12, 0, tzinfo=dt.timezone.utc),
            orb_deg=1.5, angle_mode="true_mundane_horizon",
        )
        assert ev_alk["mundane_state"]["diurnal_class"] == "circumpolar_never_sets"
        assert ev_alk["mundane_state"]["diurnal_events_utc"]["rising_utc"] is None

    print(
        "[PASS] electional_engine v6.0.0 自检通过: MIT astronomy-engine 主引擎 + 3 宫位制(Whole-Sign/Alcabitius/Regiomontanus) + "
        "5 级尊贵/埃及界(360°)/Picatrix 36分度面 + 5-Hyleg Almuten + 昼夜福点/精神点 + 映点/反映点 + 贝赫尼真实地平/偕日/Parans"
    )


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Hermetic Canon Classical Electional & Fixed-Star Engine (v6.0.0)")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sqlite", type=Path, default=root / "dist" / "canon.sqlite")
    args = parser.parse_args()
    if args.self_test:
        run_self_test(args.sqlite)
        return
    run_self_test(args.sqlite)


if __name__ == "__main__":
    main()
