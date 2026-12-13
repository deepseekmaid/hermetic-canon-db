"""基于 Swiss Ephemeris 的古典星体魔法择时引擎（v3.8.2 / 0.10.2）：整宫制角宫、太阳日缓存、两级月空亡与双语归一化。"""
import datetime as dt, json, math, os, sqlite3
from pathlib import Path
from typing import Any

try:
    import swisseph as swe
    HAS_SWISSEPH = True
except ImportError:
    swe = None
    HAS_SWISSEPH = False

CHALDEAN_ORDER = ["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"]
WEEKDAY_TO_PLANET = {0: "moon", 1: "mars", 2: "mercury", 3: "jupiter", 4: "venus", 5: "saturn", 6: "sun"}
ZODIAC_SIGNS = ["aries", "taurus", "gemini", "cancer", "leo", "virgo", "libra", "scorpio", "sagittarius", "capricorn", "aquarius", "pisces"]
SIGN_DOMICILE_RULER = ["mars", "venus", "mercury", "moon", "sun", "mercury", "venus", "mars", "jupiter", "saturn", "saturn", "jupiter"]
DOMICILES = {"sun": {4}, "moon": {3}, "mercury": {2, 5}, "venus": {1, 6}, "mars": {0, 7}, "jupiter": {8, 11}, "saturn": {9, 10}}
EXALTATIONS = {"sun": 0, "moon": 1, "mercury": 5, "venus": 11, "mars": 9, "jupiter": 3, "saturn": 6}
HOUSE_SCORING = {1: ("angular_primary", 20), 10: ("angular_primary", 20), 4: ("angular_secondary", 10), 7: ("angular_secondary", 10), 11: ("succedent_benefic", 8), 5: ("succedent_benefic", 8), 9: ("favorable_other", 4), 2: ("favorable_other", 4), 3: ("cadent_neutral", 0), 6: ("malefic_cadent", -20), 8: ("malefic_cadent", -20), 12: ("malefic_cadent", -20)}
BILINGUAL_PURPOSE_MAP = {
    "防护": ["protection", "defense", "safety"], "保护": ["protection", "defense", "safety"], "护身": ["protection", "defense"],
    "镇宅": ["fortifying_buildings", "building_stability", "protection"], "边界": ["protection", "stability", "defense"], "稳固": ["stability", "building_stability"],
    "财富": ["gain", "trade", "merchandise", "finding_treasures"], "招财": ["gain", "trade", "merchandise", "finding_treasures"],
    "贸易": ["trade", "merchandise"], "商业": ["trade", "merchandise", "gain"], "事业": ["gain", "favor_of_rulers", "victory"],
    "丰收": ["harvest", "harvests"], "婚姻": ["marriage", "union_of_men"], "结婚": ["marriage"],
    "恋爱": ["love", "harmony", "friendship"], "爱情": ["love", "harmony"], "和合": ["love", "harmony", "reconciliation", "friendship"],
    "友谊": ["friendship", "goodwill"], "疗愈": ["healing", "health"], "健康": ["health", "healing"], "治病": ["healing"],
    "旅行": ["travel", "journeys", "safe_passage"], "出行": ["travel", "journeys", "safe_travel"], "航海": ["voyages", "safe_navigation", "sea_voyages"],
    "学习": ["learning", "wisdom"], "智慧": ["learning", "wisdom"], "思考": ["learning", "wisdom"],
    "胜利": ["victory", "strength"], "勇气": ["victory", "strength"], "力量": ["strength", "victory"],
    "平静": ["peace", "harmony", "calm"], "安宁": ["peace", "harmony", "calm"], "和解": ["reconciliation", "harmony"],
    "炼金": ["alchemy"], "合作": ["partnerships", "union_of_men"], "借贷": ["lending_money"], "建造": ["construction", "building_stability"],
}

if HAS_SWISSEPH:
    _EPHE_PATH = os.getenv("SWISSEPH_PATH", "").strip()
    if _EPHE_PATH and Path(_EPHE_PATH).exists():
        swe.set_ephe_path(_EPHE_PATH)
        EPHE_FLAG, EPHE_ONLY_FLAG, EPHE_MODE = swe.FLG_SWIEPH | swe.FLG_SPEED, swe.FLG_SWIEPH, f"SWIEPH ({_EPHE_PATH})"
    else:
        EPHE_FLAG, EPHE_ONLY_FLAG, EPHE_MODE = swe.FLG_MOSEPH | swe.FLG_SPEED, swe.FLG_MOSEPH, "MOSEPH (built-in fallback)"
    PLANET_TO_SWE = {"sun": swe.SUN, "moon": swe.MOON, "mercury": swe.MERCURY, "venus": swe.VENUS, "mars": swe.MARS, "jupiter": swe.JUPITER, "saturn": swe.SATURN}
else:
    EPHE_FLAG = EPHE_ONLY_FLAG = 0
    EPHE_MODE = "UNAVAILABLE (pyswisseph not installed)"
    PLANET_TO_SWE = {p: i for i, p in enumerate(["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn"])}

def _require_swisseph():
    if not HAS_SWISSEPH: raise RuntimeError("未安装 pyswisseph，请先运行: pip install pyswisseph")

def _validate_lat_lon(lat: float, lon: float):
    if isinstance(lat, bool) or isinstance(lon, bool):
        raise ValueError(f"经纬度不可为布尔值: lat={lat!r}, lon={lon!r}")
    if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError(f"经纬度必须为有限实数: lat={lat!r}, lon={lon!r}")
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"纬度越界（必须在 [-90.0, 90.0] 内）: lat={lat}")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"经度越界（必须在 [-180.0, 180.0] 内）: lon={lon}")

def _ensure_utc(dt_obj):
    if dt_obj is None: return dt.datetime.now(dt.timezone.utc)
    return dt_obj.replace(tzinfo=dt.timezone.utc) if dt_obj.tzinfo is None else dt_obj.astimezone(dt.timezone.utc)

def normalize_purpose_keywords(purpose_keyword=None, purpose_keywords=None) -> list[str]:
    raw = ([purpose_keyword] if purpose_keyword else []) + (list(purpose_keywords) if purpose_keywords else [])
    out, seen = [], set()
    for item in raw:
        s = str(item).strip()
        if not s: continue
        low, matched_cn = s.lower(), False
        for cn_key, en_list in BILINGUAL_PURPOSE_MAP.items():
            if cn_key in s:
                matched_cn = True
                for en in en_list:
                    if en not in seen: seen.add(en); out.append(en)
        if any("a" <= ch <= "z" for ch in low) or not matched_cn:
            if low not in seen: seen.add(low); out.append(low)
    return out

def utc_to_jd(utc_dt) -> float:
    _require_swisseph(); u = _ensure_utc(utc_dt)
    return swe.julday(u.year, u.month, u.day, u.hour + u.minute / 60.0 + (u.second + u.microsecond / 1e6) / 3600.0)

def jd_to_utc(jd: float) -> dt.datetime:
    _require_swisseph(); y, m, d, hour_dec = swe.revjul(jd)
    return dt.datetime(y, m, d, tzinfo=dt.timezone.utc) + dt.timedelta(seconds=round(hour_dec * 3600.0))

def angular_sep(lon1: float, lon2: float) -> float:
    diff = abs((lon1 - lon2) % 360.0); return min(diff, 360.0 - diff)

def _signed_delta_deg(a: float, b: float) -> float:
    d = (a - b + 180.0) % 360.0 - 180.0; return 180.0 if d == -180.0 else d

def _calc_planet_lon_speed(jd: float, planet: str):
    _require_swisseph(); xx, _ = swe.calc_ut(jd, PLANET_TO_SWE[planet], EPHE_FLAG); return xx[0] % 360.0, xx[3]

def _next_sun_event(jd_start: float, lon: float, lat: float, alt: float, rsmi: int) -> float:
    _require_swisseph(); rsmi_flags = rsmi | swe.BIT_DISC_CENTER
    try: res, tret = swe.rise_trans(jd_start, swe.SUN, rsmi=rsmi_flags, geopos=(lon, lat, alt), flags=EPHE_ONLY_FLAG)
    except TypeError: res, tret = swe.rise_trans(jd_start, swe.SUN, "", EPHE_ONLY_FLAG, rsmi_flags, (lon, lat, alt), 0.0, 0.0)
    if res < 0 or tret[0] == 0.0: raise ValueError(f"无法计算纬度 {lat} 的日出/日落")
    return tret[0]

def _compute_solar_day_brackets(jd_ut: float, lat: float, lon: float, alt: float = 0.0):
    sr_prev = _next_sun_event(jd_ut - 1.5, lon, lat, alt, swe.CALC_RISE)
    while True:
        sr_next = _next_sun_event(sr_prev + 0.25, lon, lat, alt, swe.CALC_RISE)
        if sr_next > jd_ut: break
        sr_prev = sr_next
    ss_curr = _next_sun_event(sr_prev + 0.05, lon, lat, alt, swe.CALC_SET)
    if not (sr_prev < ss_curr < sr_next): raise ValueError("日出/日落序列异常")
    return sr_prev, ss_curr, sr_next, WEEKDAY_TO_PLANET[jd_to_utc(sr_prev + lon / 360.0).weekday()]

def _hour_from_brackets(jd_ut: float, sr_prev: float, ss_curr: float, sr_next: float, day_ruler: str) -> dict:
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
    return {"planetary_day_ruler": day_ruler, "planetary_hour_ruler": CHALDEAN_ORDER[(day_start_idx + hour_index_24) % 7], "is_daytime": is_day, "hour_number_in_half": hour_in_half + 1, "hour_number_in_day": hour_index_24 + 1, "hour_duration_minutes": round(hour_len_days * 1440.0, 2), "hour_start_utc": jd_to_utc(h_start).isoformat(), "hour_end_utc": jd_to_utc(h_end).isoformat(), "hour_start_jd": h_start, "hour_end_jd": h_end, "sunrise_utc": jd_to_utc(sr_prev).isoformat(), "sunset_utc": jd_to_utc(ss_curr).isoformat(), "next_sunrise_utc": jd_to_utc(sr_next).isoformat()}

def compute_planetary_hour(jd_ut: float, lat: float, lon: float, alt: float = 0.0) -> dict:
    _validate_lat_lon(lat, lon)
    res = _hour_from_brackets(jd_ut, *_compute_solar_day_brackets(jd_ut, lat, lon, alt))
    res.pop("hour_start_jd", None); res.pop("hour_end_jd", None); return res

def evaluate_planet_dignity(jd_ut: float, planet: str, sun_lon_cache=None) -> dict:
    lon, speed = _calc_planet_lon_speed(jd_ut, planet); sign_idx = int(lon // 30.0); sign_name = ZODIAC_SIGNS[sign_idx]
    dignities, debilities = [], []
    if sign_idx in DOMICILES[planet]: dignities.append(f"domicile_{sign_name}")
    if sign_idx == EXALTATIONS[planet]: dignities.append(f"exaltation_{sign_name}")
    if any((d + 6) % 12 == sign_idx for d in DOMICILES[planet]): debilities.append(f"detriment_{sign_name}")
    if (EXALTATIONS[planet] + 6) % 12 == sign_idx: debilities.append(f"fall_{sign_name}")
    is_retrograde = (planet not in ("sun", "moon")) and (speed < 0.0)
    solar_condition, sun_sep = "n/a", 0.0
    if planet != "sun":
        sun_lon = sun_lon_cache if sun_lon_cache is not None else _calc_planet_lon_speed(jd_ut, "sun")[0]
        sun_sep = round(angular_sep(lon, sun_lon), 4)
        if sun_sep <= 0.2833: solar_condition = "cazimi"; dignities.append("cazimi")
        elif sun_sep <= 8.5: solar_condition = "combust"; debilities.append("combust")
        elif sun_sep <= 17.0: solar_condition = "under_the_beams"; debilities.append("under_the_beams")
        else: solar_condition = "free_from_beams"
    return {"planet": planet, "longitude_deg": round(lon, 4), "sign": sign_name, "degree_in_sign": round(lon % 30.0, 4), "speed_deg_per_day": round(speed, 5), "is_retrograde": is_retrograde, "sun_separation_deg": sun_sep, "solar_condition": solar_condition, "essential_dignities": dignities, "essential_debilities": debilities, "is_peregrine": (not dignities and not debilities)}

def evaluate_whole_sign_houses(jd_ut: float, lat: float, lon: float, target_planet: str, target_lon: float, moon_lon: float, sun_lon_cache=None) -> dict:
    _validate_lat_lon(lat, lon)
    _require_swisseph()
    try: _, ascmc = swe.houses(jd_ut, lat, lon, b"W")
    except Exception as exc: return {"available": False, "system": "whole_sign", "error": str(exc)}
    asc_deg, mc_deg = ascmc[0] % 360.0, ascmc[1] % 360.0
    asc_sign_idx, mc_sign_idx = int(asc_deg // 30.0), int(mc_deg // 30.0)
    asc_sign, asc_ruler = ZODIAC_SIGNS[asc_sign_idx], SIGN_DOMICILE_RULER[asc_sign_idx]
    target_house = ((int((target_lon % 360.0) // 30.0) - asc_sign_idx) % 12) + 1
    moon_house = ((int((moon_lon % 360.0) // 30.0) - asc_sign_idx) % 12) + 1
    house_class, house_score_delta = HOUSE_SCORING[target_house]
    asc_ruler_state = evaluate_planet_dignity(jd_ut, asc_ruler, sun_lon_cache=sun_lon_cache)
    asc_ruler_house = ((int((asc_ruler_state["longitude_deg"] % 360.0) // 30.0) - asc_sign_idx) % 12) + 1
    return {"available": True, "system": "whole_sign", "ascendant_deg": round(asc_deg, 4), "ascendant_sign": asc_sign, "mc_deg": round(mc_deg, 4), "mc_sign": ZODIAC_SIGNS[mc_sign_idx], "ascendant_ruler": asc_ruler, "ascendant_ruler_house": asc_ruler_house, "ascendant_ruler_afflicted": asc_ruler_state["is_retrograde"] or (asc_ruler_state["solar_condition"] == "combust"), "ascendant_ruler_state": {"sign": asc_ruler_state["sign"], "is_retrograde": asc_ruler_state["is_retrograde"], "solar_condition": asc_ruler_state["solar_condition"], "essential_dignities": asc_ruler_state["essential_dignities"]}, "target_planet_house": target_house, "target_planet_house_class": house_class, "house_score_delta": house_score_delta, "is_angular": target_house in (1, 4, 7, 10), "is_malefic_house": target_house in (6, 8, 12), "moon_house": moon_house}

def _detect_exact_aspect_crossing(prv_s: float, cur_s: float, prv_o: float, cur_o: float):
    if abs(prv_s) < 10.0 and abs(cur_s) < 10.0 and ((prv_s < 0.0 <= cur_s) or (prv_s > 0.0 >= cur_s)): return 0
    if abs(prv_o) < 10.0 and abs(cur_o) < 10.0 and ((prv_o < 0.0 <= cur_o) or (prv_o > 0.0 >= cur_o)): return 180
    abs_prv, abs_cur = abs(prv_s), abs(cur_s)
    if abs(abs_cur - abs_prv) < 6.0:
        for asp in (60, 90, 120):
            if (abs_prv - asp < 0.0 <= abs_cur - asp) or (abs_prv - asp > 0.0 >= abs_cur - asp): return asp
    return None

def check_moon_void_of_course(jd_ut: float) -> dict:
    m_lon0, _ = _calc_planet_lon_speed(jd_ut, "moon"); start_sign, others = int(m_lon0 // 30.0), [p for p in PLANET_TO_SWE if p != "moon"]
    coarse_step, fine_step, prev_jd = 1.0 / 48.0, 1.0 / 240.0, jd_ut
    prev_signed = {p: _signed_delta_deg(m_lon0, _calc_planet_lon_speed(jd_ut, p)[0]) for p in others}
    prev_opp = {p: ((m_lon0 - _calc_planet_lon_speed(jd_ut, p)[0]) % 360.0) - 180.0 for p in others}
    for k in range(1, 160):
        t_jd = jd_ut + k * coarse_step; m_lon, _ = _calc_planet_lon_speed(t_jd, "moon")
        if int(m_lon // 30.0) != start_sign:
            f_prev_s, f_prev_o = dict(prev_signed), dict(prev_opp)
            for fk in range(1, 6):
                f_jd = prev_jd + fk * fine_step; fm_lon, _ = _calc_planet_lon_speed(f_jd, "moon")
                if int(fm_lon // 30.0) != start_sign: return {"is_void_of_course": True, "moon_sign": ZODIAC_SIGNS[start_sign], "next_aspect": None, "leaves_sign_approx_utc": jd_to_utc(f_jd).isoformat()}
                for p in others:
                    fp_lon, _ = _calc_planet_lon_speed(f_jd, p); cs, co = _signed_delta_deg(fm_lon, fp_lon), ((fm_lon - fp_lon) % 360.0) - 180.0
                    asp = _detect_exact_aspect_crossing(f_prev_s[p], cs, f_prev_o[p], co)
                    if asp is not None: return {"is_void_of_course": False, "moon_sign": ZODIAC_SIGNS[start_sign], "next_aspect": {"target_planet": p, "aspect_deg": asp, "approx_exact_utc": jd_to_utc(f_jd).isoformat()}}
                    f_prev_s[p], f_prev_o[p] = cs, co
            return {"is_void_of_course": True, "moon_sign": ZODIAC_SIGNS[start_sign], "next_aspect": None, "leaves_sign_approx_utc": jd_to_utc(t_jd).isoformat()}
        for p in others:
            p_lon, _ = _calc_planet_lon_speed(t_jd, p); cur_s, cur_o = _signed_delta_deg(m_lon, p_lon), ((m_lon - p_lon) % 360.0) - 180.0
            asp = _detect_exact_aspect_crossing(prev_signed[p], cur_s, prev_opp[p], cur_o)
            if asp is not None: return {"is_void_of_course": False, "moon_sign": ZODIAC_SIGNS[start_sign], "next_aspect": {"target_planet": p, "aspect_deg": asp, "approx_exact_utc": jd_to_utc(t_jd).isoformat()}}
            prev_signed[p], prev_opp[p] = cur_s, cur_o
        prev_jd = t_jd
    return {"is_void_of_course": False, "moon_sign": ZODIAC_SIGNS[start_sign], "next_aspect": None}

def lookup_lunar_mansion_from_db(sqlite_path: Path, moon_lon: float, conn=None) -> dict:
    mansion_idx, own_conn = min(28, int((moon_lon % 360.0) / (360.0 / 28.0)) + 1), conn is None
    db = conn or sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        row = db.execute("SELECT entity_id, mansion_index, arabic_name_translit, latin_name, start_deg, end_deg, primary_purposes_json, prohibited_purposes_json, manuscript_folio, talismanic_image_json, suffumigation_json, correspondences_json, witness_id, locator FROM lunar_mansions WHERE mansion_index = ?", (mansion_idx,)).fetchone()
        if not row: return {"mansion_index": mansion_idx, "error": "not_found_in_canon_db"}
        return {"entity_id": row[0], "mansion_index": row[1], "arabic_name": row[2], "latin_name": row[3], "bounds_deg": [row[4], row[5]], "primary_purposes": json.loads(row[6]), "prohibited_purposes": json.loads(row[7]), "manuscript_folio": row[8], "talismanic_image": json.loads(row[9]), "suffumigation": json.loads(row[10]), "correspondences": json.loads(row[11]), "witness_id": row[12], "locator": row[13]}
    finally:
        if own_conn: db.close()

def evaluate_election(sqlite_path: Path, target_planet: str, lat: float, lon: float, utc_dt=None, alt: float = 0.0, purpose_keyword=None, purpose_keywords=None, forbid_malefic_houses: bool = False, _precomputed_hour=None, _db_conn=None, _skip_voc_on_hard_fail: bool = False) -> dict:
    _validate_lat_lon(lat, lon)
    _require_swisseph(); planet = target_planet.lower().strip()
    if planet not in PLANET_TO_SWE: raise ValueError(f"非法古典行星名: {target_planet}")
    now_utc = _ensure_utc(utc_dt); jd, norm_keywords = utc_to_jd(now_utc), normalize_purpose_keywords(purpose_keyword, purpose_keywords)
    p_hour = {k: v for k, v in _precomputed_hour.items() if k not in ("hour_start_jd", "hour_end_jd")} if _precomputed_hour is not None else compute_planetary_hour(jd, lat, lon, alt)
    sun_lon = _calc_planet_lon_speed(jd, "sun")[0]
    p_state = evaluate_planet_dignity(jd, planet, sun_lon_cache=sun_lon)
    moon_state = evaluate_planet_dignity(jd, "moon", sun_lon_cache=sun_lon)
    mansion = lookup_lunar_mansion_from_db(sqlite_path, moon_state["longitude_deg"], conn=_db_conn)
    houses = evaluate_whole_sign_houses(jd, lat, lon, planet, p_state["longitude_deg"], moon_state["longitude_deg"], sun_lon_cache=sun_lon)
    violations, warnings, score = [], [], 0
    if p_hour["planetary_hour_ruler"] == planet: score += 40
    else: violations.append(f"当前为 {p_hour['planetary_hour_ruler']} 时，非目标 {planet} 时")
    if p_hour["planetary_day_ruler"] == planet: score += 20
    else: warnings.append(f"当前为 {p_hour['planetary_day_ruler']} 日，非目标 {planet} 日")
    if p_state["essential_dignities"]: score += 25
    if p_state["is_retrograde"]: violations.append(f"{planet} 逆行"); score -= 35
    if p_state["solar_condition"] == "combust": violations.append(f"{planet} 焦伤"); score -= 35
    elif p_state["solar_condition"] == "under_the_beams": warnings.append(f"{planet} 日光下"); score -= 10
    if any(d.startswith(("detriment_", "fall_")) for d in p_state["essential_debilities"]): warnings.append(f"{planet} 陷/落"); score -= 15
    if houses.get("available"):
        score += houses["house_score_delta"]
        if houses["is_malefic_house"]: (violations if forbid_malefic_houses else warnings).append(f"{planet} 落入整宫制凶宫第 {houses['target_planet_house']} 宫")
        if houses["ascendant_ruler_afflicted"]: warnings.append(f"上升主星 {houses['ascendant_ruler']} 受克"); score -= 10
    if norm_keywords and isinstance(mansion.get("prohibited_purposes"), list):
        proh_hits = [kw for kw in norm_keywords if any(kw in p.lower() for p in mansion["prohibited_purposes"])]
        prim_hits = [kw for kw in norm_keywords if kw not in proh_hits and any(kw in p.lower() for p in mansion.get("primary_purposes", []))]
        if proh_hits: violations.append(f"月宿 {mansion['latin_name']} 禁忌意图 {proh_hits}"); score -= 25
        elif prim_hits: score += 15
    if _skip_voc_on_hard_fail and violations:
        voc = {"is_void_of_course": None, "skipped_due_to_prior_violation": True, "moon_sign": moon_state["sign"], "next_aspect": None}
    else:
        voc = check_moon_void_of_course(jd)
        if voc["is_void_of_course"]: violations.append("月亮空亡"); score -= 30
    return {"verdict": "COMPLIANT" if not violations else "NON_COMPLIANT", "election_score": score, "ephemeris_engine": EPHE_MODE, "evaluated_utc": now_utc.isoformat(), "location": {"latitude": lat, "longitude": lon, "altitude_m": alt}, "target_planet": planet, "normalized_purpose_keywords": norm_keywords, "violations": violations, "warnings": warnings, "planetary_hour": p_hour, "houses": houses, "target_planet_state": p_state, "moon_state": {"longitude_deg": moon_state["longitude_deg"], "sign": moon_state["sign"], "void_of_course": voc}, "lunar_mansion": mansion}

def search_next_windows(sqlite_path: Path, target_planet: str, lat: float, lon: float, start_utc=None, horizon_days=14, require_planetary_day=False, max_results=5, purpose_keyword=None, purpose_keywords=None, forbid_malefic_houses=False):
    _validate_lat_lon(lat, lon)
    _require_swisseph(); planet = target_planet.lower().strip()
    if planet not in PLANET_TO_SWE: raise ValueError(f"非法古典行星名: {target_planet}")
    if not (1 <= horizon_days <= 60): raise ValueError(f"horizon_days 越界（必须在 1..60 内）: {horizon_days}")
    if not (1 <= max_results <= 50): raise ValueError(f"max_results 越界（必须在 1..50 内）: {max_results}")
    start_dt = _ensure_utc(start_utc); end_dt = start_dt + dt.timedelta(days=horizon_days)
    cur_jd, end_jd, found = utc_to_jd(start_dt), utc_to_jd(end_dt), []
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        while cur_jd < end_jd:
            sr_prev, ss_curr, sr_next, day_ruler = _compute_solar_day_brackets(cur_jd, lat, lon)
            if require_planetary_day and day_ruler != planet: cur_jd = sr_next + 30.0 / 86400.0; continue
            day_len, night_len, day_start_idx = (ss_curr - sr_prev) / 12.0, (sr_next - ss_curr) / 12.0, CHALDEAN_ORDER.index(day_ruler)
            for h24 in range(24):
                if CHALDEAN_ORDER[(day_start_idx + h24) % 7] != planet: continue
                h_start = (sr_prev + h24 * day_len) if h24 < 12 else (ss_curr + (h24 - 12) * night_len)
                h_end = h_start + (day_len if h24 < 12 else night_len)
                if h_end <= cur_jd or h_start >= end_jd: continue
                mid_jd = 0.5 * (h_start + h_end); ph = _hour_from_brackets(mid_jd, sr_prev, ss_curr, sr_next, day_ruler)
                ev = evaluate_election(sqlite_path, planet, lat, lon, jd_to_utc(mid_jd), purpose_keyword=purpose_keyword, purpose_keywords=purpose_keywords, forbid_malefic_houses=forbid_malefic_houses, _precomputed_hour=ph, _db_conn=conn, _skip_voc_on_hard_fail=True)
                if ev["verdict"] == "COMPLIANT":
                    h_info = ev["houses"]
                    found.append({"window_start_utc": ph["hour_start_utc"], "window_end_utc": ph["hour_end_utc"], "planetary_day": ph["planetary_day_ruler"], "hour_number_in_day": ph["hour_number_in_day"], "is_daytime": ph["is_daytime"], "election_score": ev["election_score"], "ascendant_sign": h_info.get("ascendant_sign"), "target_house": h_info.get("target_planet_house"), "target_house_class": h_info.get("target_planet_house_class"), "dignities": ev["target_planet_state"]["essential_dignities"], "warnings": ev["warnings"], "lunar_mansion": f"#{ev['lunar_mansion'].get('mansion_index')} {ev['lunar_mansion'].get('latin_name')}"})
            cur_jd = sr_next + 30.0 / 86400.0
    finally:
        conn.close()
    found.sort(key=lambda x: (-x["election_score"], x["window_start_utc"]))
    return found[:max_results]


# =============================================================================
# Wave 2: Behenian Fixed Star Ephemeris (Dual-Channel) & Electional Engine
# =============================================================================

def _ang_sep_deg(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d


def _validate_orb_deg(orb_deg: float) -> float:
    if isinstance(orb_deg, bool) or not isinstance(orb_deg, (int, float)):
        raise ValueError(f"orb_deg 必须为数值（禁止布尔值）: {orb_deg!r}")
    val = float(orb_deg)
    if not (0.1 <= val <= 3.0):
        raise ValueError(f"orb_deg 越界（必须在 0.1..3.0 内）: {val}")
    return val


def compute_fixed_star_ecliptic(star_row: dict, jd_ut: float) -> dict:
    """Compute ecliptic longitude/latitude of date for a Behenian fixed star.

    Channel 1: Swiss Ephemeris swe.fixstar2_ut if sefstars.txt is present in SWISSEPH_PATH.
    Channel 2: Deterministic IAU 1976 Lieske precession + proper motion + J2000 equatorial-to-ecliptic fallback.
    """
    import math
    import os

    ephe_dir = os.environ.get("SWISSEPH_PATH", "")
    sefstars_exists = bool(ephe_dir and (Path(ephe_dir) / "sefstars.txt").is_file())
    if sefstars_exists and swe is not None:
        try:
            star_key = star_row["traditional_name"].split("(")[0].strip()
            xx, _stname, _ret = swe.fixstar2_ut(star_key, jd_ut, swe.FLG_SWIEPH)
            lon_deg = float(xx[0]) % 360.0
            lat_deg = float(xx[1])
            sign_idx = int(lon_deg // 30.0) % 12
            return {
                "longitude_deg": round(lon_deg, 6),
                "latitude_deg": round(lat_deg, 6),
                "sign": ZODIAC_SIGNS[sign_idx],
                "deg_in_sign": round(lon_deg % 30.0, 4),
                "ephemeris_source": "swisseph_fixstar2",
            }
        except Exception:
            pass

    # Channel 2: IAU 1976 Lieske precession + proper motion + mean obliquity of date
    T = (float(jd_ut) - 2451545.0) / 36525.0
    years = T * 100.0

    ra0 = math.radians(float(star_row["ra_deg_j2000"]))
    dec0 = math.radians(float(star_row["dec_deg_j2000"]))
    pm_ra_mas = float(star_row.get("pm_ra_mas_yr", 0.0))
    pm_dec_mas = float(star_row.get("pm_dec_mas_yr", 0.0))

    cos_dec0 = max(1e-9, math.cos(dec0))
    # Hipparcos pm_ra is mu_alpha * cos(delta) in mas/yr
    d_ra_rad = math.radians((pm_ra_mas * years) / 3600000.0) / cos_dec0
    d_dec_rad = math.radians((pm_dec_mas * years) / 3600000.0)
    ra_pm = ra0 + d_ra_rad
    dec_pm = max(-math.pi / 2.0, min(math.pi / 2.0, dec0 + d_dec_rad))

    # J2000 unit vector
    x0 = math.cos(dec_pm) * math.cos(ra_pm)
    y0 = math.cos(dec_pm) * math.sin(ra_pm)
    z0 = math.sin(dec_pm)

    # Lieske (1979) / IAU 1976 equatorial precession angles (radians)
    arcsec_to_rad = math.pi / (180.0 * 3600.0)
    zeta = (2306.2181 * T + 0.30188 * T * T + 0.017998 * T * T * T) * arcsec_to_rad
    z_ang = (2306.2181 * T + 1.09468 * T * T + 0.018203 * T * T * T) * arcsec_to_rad
    theta = (2004.3109 * T - 0.42665 * T * T - 0.041833 * T * T * T) * arcsec_to_rad

    cz, sz = math.cos(zeta), math.sin(zeta)
    ct, st = math.cos(theta), math.sin(theta)
    cZ, sZ = math.cos(z_ang), math.sin(z_ang)

    # Matrix P = Rz(-z) * Ry(theta) * Rz(-zeta)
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

    # Mean obliquity of the ecliptic of date (IAU 1976)
    eps_arcsec = 84381.448 - 46.8150 * T - 0.00059 * T * T + 0.001813 * T * T * T
    eps = eps_arcsec * arcsec_to_rad
    ce, se = math.cos(eps), math.sin(eps)

    # Equatorial of date -> Ecliptic of date
    xe = x1
    ye = y1 * ce + z1 * se
    ze = -y1 * se + z1 * ce

    lon_deg = math.degrees(math.atan2(ye, xe)) % 360.0
    lat_deg = math.degrees(math.asin(max(-1.0, min(1.0, ze))))
    sign_idx = int(lon_deg // 30.0) % 12
    return {
        "longitude_deg": round(lon_deg, 6),
        "latitude_deg": round(lat_deg, 6),
        "sign": ZODIAC_SIGNS[sign_idx],
        "deg_in_sign": round(lon_deg % 30.0, 4),
        "ephemeris_source": "iau1976_j2000_precession",
    }


def _resolve_behenian_star(conn: sqlite3.Connection, star_query: str) -> dict:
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
    utc_dt=None,
    orb_deg: float = 1.0,
) -> dict:
    """Evaluate a Behenian fixed star electional moment (ASC/MC conjunction within orb_deg + Moon aspect/VoC + 36-decan)."""
    _validate_lat_lon(lat, lon)
    orb = _validate_orb_deg(orb_deg)
    _require_swisseph()
    now_utc = _ensure_utc(utc_dt)
    jd = utc_to_jd(now_utc)

    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        star_row = _resolve_behenian_star(conn, star_query)
        star_pos = compute_fixed_star_ecliptic(star_row, jd)
        star_lon = star_pos["longitude_deg"]

        # Ruling 36-decan for the star's ecliptic longitude of date
        decan_row = conn.execute(
            "SELECT entity_id, decan_index, zodiac_sign, decan_in_sign, chaldean_ruler, locator FROM picatrix_decans WHERE ? >= start_deg AND ? < end_deg LIMIT 1",
            (star_lon, star_lon),
        ).fetchone()
        decan_info = dict(decan_row) if decan_row else None
    finally:
        conn.close()

    # Real-time ASC & MC via Swiss Ephemeris
    _cusps, ascmc = swe.houses(jd, float(lat), float(lon), b"W")
    asc_deg = float(ascmc[0]) % 360.0
    mc_deg = float(ascmc[1]) % 360.0
    asc_sep = round(_ang_sep_deg(star_lon, asc_deg), 4)
    mc_sep = round(_ang_sep_deg(star_lon, mc_deg), 4)
    on_asc = asc_sep <= orb
    on_mc = mc_sep <= orb
    on_angle = on_asc or on_mc

    # Moon position, aspect to star, and Void of Course
    moon_state = evaluate_planet_dignity(jd, "moon")
    moon_lon = moon_state["longitude_deg"]
    moon_star_sep = round(_ang_sep_deg(moon_lon, star_lon), 4)
    moon_aspect = None
    for asp_name, asp_deg, asp_orb in [("conjunction", 0.0, max(orb, 3.0)), ("sextile", 60.0, 3.0), ("trine", 120.0, 3.0)]:
        if abs(moon_star_sep - asp_deg) <= asp_orb:
            moon_aspect = asp_name
            break
    voc = check_moon_void_of_course(jd)

    violations, warnings = [], []
    score = 0
    if on_asc:
        score += 45
    elif on_mc:
        score += 45
    else:
        violations.append(f"恒星 {star_row['traditional_name']} 距 ASC({asc_sep}°) 与 MC({mc_sep}°) 均超过容许度 {orb}°")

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
        "location": {"latitude": float(lat), "longitude": float(lon)},
        "orb_deg": orb,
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
        },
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
    start_utc=None,
    horizon_days: int = 2,
    orb_deg: float = 1.0,
    max_results: int = 5,
) -> list[dict]:
    """Search upcoming UTC windows when the Behenian star culminates on ASC or MC within orb_deg."""
    _validate_lat_lon(lat, lon)
    orb = _validate_orb_deg(orb_deg)
    if isinstance(horizon_days, bool) or not (1 <= int(horizon_days) <= 14):
        raise ValueError(f"horizon_days 越界（1..14）: {horizon_days!r}")
    if isinstance(max_results, bool) or not (1 <= int(max_results) <= 20):
        raise ValueError(f"max_results 越界（1..20）: {max_results!r}")
    _require_swisseph()

    start_dt = _ensure_utc(start_utc)
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        star_row = _resolve_behenian_star(conn, star_query)
    finally:
        conn.close()

    # Scan in 4-minute steps (~1° of terrestrial rotation) over horizon_days
    step_min = 4
    total_steps = int(horizon_days * 24 * 60 // step_min)
    found: list[dict] = []
    last_hit_step = -100
    for step in range(total_steps):
        if step - last_hit_step < 15:
            continue
        t = start_dt + dt.timedelta(minutes=step * step_min)
        jd = utc_to_jd(t)
        sp = compute_fixed_star_ecliptic(star_row, jd)
        _cusps, ascmc = swe.houses(jd, float(lat), float(lon), b"W")
        asc_sep = _ang_sep_deg(sp["longitude_deg"], float(ascmc[0]) % 360.0)
        mc_sep = _ang_sep_deg(sp["longitude_deg"], float(ascmc[1]) % 360.0)
        if asc_sep <= orb or mc_sep <= orb:
            ev = evaluate_fixed_star_election(sqlite_path, star_row["entity_id"], lat, lon, t, orb_deg=orb)
            if ev["verdict"] == "COMPLIANT":
                found.append({
                    "utc_time": ev["evaluated_utc"],
                    "angle": "ASC" if ev["angles"]["on_ascendant"] else "MC",
                    "separation_deg": ev["angles"]["asc_separation_deg"] if ev["angles"]["on_ascendant"] else ev["angles"]["mc_separation_deg"],
                    "election_score": ev["election_score"],
                    "moon_aspect": ev["moon_state"]["aspect_to_star"],
                    "ephemeris_source": ev["ephemeris_source"],
                })
                last_hit_step = step
                if len(found) >= max_results:
                    break
    return found
