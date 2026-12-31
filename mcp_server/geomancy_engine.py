#!/usr/bin/env python3
"""
确定性中世纪土占术 F_2^4 推演与杰拉德星占土占（Astronomical Geomancy）耦合引擎（medieval_geomancy，v6.0.0 / 3.0.0）。

严格实现：
  - 4 母卦 -> 4 女卦（矩阵转置）-> 4 侄卦 -> 右/左证人 -> 裁判官（数学守恒：sum(judge) % 2 == 0）-> 调解官；
  - 双宫位映射模式：traditional_cattan（Cattan 1591 顺排）与 agrippa_angular（Pseudo-Agrippa 1655 角宫优先）；
  - 128 组合法法庭三联断语（geomancy_court_triads_128）自动挂载至 court_summary.court_triad_judgment；
  - 杰拉德（克雷莫纳的杰拉德 Gerard of Cremona，EEBO A26563/A26564）星占土占真天盘耦合
    （project_astronomical_geomancy_chart）：直连 MIT 星历底座计算真上升点、十二宫头、七曜 + 罗睺/计都真实黄经、
    五级本质尊贵与托勒密五大古典相位（0°/60°/90°/120°/180°），将土占卦象投射至真实天球黄道十二宫。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.ductus_glyphs import GEOMANCY_16_ROWS
from mcp_server import electional_engine as _ephem

_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()
DEFAULT_SQLITE = Path(os.getenv("HERMETIC_CANON_DB", str(_DEFAULT_BASE_DIR / "dist" / "canon.sqlite"))).resolve()

IN_MEMORY_FIGURES_16: dict[str, dict[str, Any]] = {
    'via': {'figure_id': 'geomancy:via', 'latin_name': 'Via', 'english_name': 'The Way', 'chinese_name': '道路', 'rows_fire_air_water_earth': [1, 1, 1, 1], 'bit_code': '1111', 'point_sum': 4, 'can_be_judge': True, 'element': 'water', 'planet': 'Moon', 'zodiac_sign': 'Leo', 'motion_quality': 'mobile', 'auspiciousness': 'common'},
    'populus': {'figure_id': 'geomancy:populus', 'latin_name': 'Populus', 'english_name': 'The People', 'chinese_name': '众民', 'rows_fire_air_water_earth': [2, 2, 2, 2], 'bit_code': '2222', 'point_sum': 8, 'can_be_judge': True, 'element': 'water', 'planet': 'Moon', 'zodiac_sign': 'Aquarius', 'motion_quality': 'stable', 'auspiciousness': 'common'},
    'conjunctio': {'figure_id': 'geomancy:conjunctio', 'latin_name': 'Conjunctio', 'english_name': 'Conjunction', 'chinese_name': '汇合', 'rows_fire_air_water_earth': [2, 1, 1, 2], 'bit_code': '2112', 'point_sum': 6, 'can_be_judge': True, 'element': 'air', 'planet': 'Mercury', 'zodiac_sign': 'Virgo', 'motion_quality': 'mobile', 'auspiciousness': 'mixed'},
    'carcer': {'figure_id': 'geomancy:carcer', 'latin_name': 'Carcer', 'english_name': 'The Prison', 'chinese_name': '牢狱', 'rows_fire_air_water_earth': [1, 2, 2, 1], 'bit_code': '1221', 'point_sum': 6, 'can_be_judge': True, 'element': 'earth', 'planet': 'Saturn', 'zodiac_sign': 'Pisces', 'motion_quality': 'stable', 'auspiciousness': 'evil'},
    'fortuna_major': {'figure_id': 'geomancy:fortuna_major', 'latin_name': 'Fortuna Major', 'english_name': 'Greater Fortune', 'chinese_name': '大吉', 'rows_fire_air_water_earth': [2, 2, 1, 1], 'bit_code': '2211', 'point_sum': 6, 'can_be_judge': True, 'element': 'earth', 'planet': 'Sun', 'zodiac_sign': 'Aquarius', 'motion_quality': 'entering', 'auspiciousness': 'good'},
    'fortuna_minor': {'figure_id': 'geomancy:fortuna_minor', 'latin_name': 'Fortuna Minor', 'english_name': 'Lesser Fortune', 'chinese_name': '小吉', 'rows_fire_air_water_earth': [1, 1, 2, 2], 'bit_code': '1122', 'point_sum': 6, 'can_be_judge': True, 'element': 'fire', 'planet': 'Sun', 'zodiac_sign': 'Taurus', 'motion_quality': 'exiting', 'auspiciousness': 'good'},
    'acquisitio': {'figure_id': 'geomancy:acquisitio', 'latin_name': 'Acquisitio', 'english_name': 'Gain', 'chinese_name': '获得', 'rows_fire_air_water_earth': [2, 1, 2, 1], 'bit_code': '2121', 'point_sum': 6, 'can_be_judge': True, 'element': 'air', 'planet': 'Jupiter', 'zodiac_sign': 'Aries', 'motion_quality': 'entering', 'auspiciousness': 'good'},
    'amissio': {'figure_id': 'geomancy:amissio', 'latin_name': 'Amissio', 'english_name': 'Loss', 'chinese_name': '失落', 'rows_fire_air_water_earth': [1, 2, 1, 2], 'bit_code': '1212', 'point_sum': 6, 'can_be_judge': True, 'element': 'fire', 'planet': 'Venus', 'zodiac_sign': 'Libra', 'motion_quality': 'exiting', 'auspiciousness': 'evil'},
    'laetitia': {'figure_id': 'geomancy:laetitia', 'latin_name': 'Laetitia', 'english_name': 'Joy', 'chinese_name': '喜悦', 'rows_fire_air_water_earth': [1, 2, 2, 2], 'bit_code': '1222', 'point_sum': 7, 'can_be_judge': False, 'element': 'air', 'planet': 'Jupiter', 'zodiac_sign': 'Taurus', 'motion_quality': 'exiting', 'auspiciousness': 'good'},
    'tristitia': {'figure_id': 'geomancy:tristitia', 'latin_name': 'Tristitia', 'english_name': 'Sorrow', 'chinese_name': '忧悲', 'rows_fire_air_water_earth': [2, 2, 2, 1], 'bit_code': '2221', 'point_sum': 7, 'can_be_judge': False, 'element': 'earth', 'planet': 'Saturn', 'zodiac_sign': 'Scorpio', 'motion_quality': 'entering', 'auspiciousness': 'evil'},
    'puella': {'figure_id': 'geomancy:puella', 'latin_name': 'Puella', 'english_name': 'The Girl', 'chinese_name': '少女', 'rows_fire_air_water_earth': [1, 2, 1, 1], 'bit_code': '1211', 'point_sum': 5, 'can_be_judge': False, 'element': 'water', 'planet': 'Venus', 'zodiac_sign': 'Libra', 'motion_quality': 'entering', 'auspiciousness': 'good'},
    'puer': {'figure_id': 'geomancy:puer', 'latin_name': 'Puer', 'english_name': 'The Boy', 'chinese_name': '少年', 'rows_fire_air_water_earth': [1, 1, 2, 1], 'bit_code': '1121', 'point_sum': 5, 'can_be_judge': False, 'element': 'air', 'planet': 'Mars', 'zodiac_sign': 'Aries', 'motion_quality': 'exiting', 'auspiciousness': 'evil'},
    'albus': {'figure_id': 'geomancy:albus', 'latin_name': 'Albus', 'english_name': 'White', 'chinese_name': '洁白', 'rows_fire_air_water_earth': [2, 2, 1, 2], 'bit_code': '2212', 'point_sum': 7, 'can_be_judge': False, 'element': 'water', 'planet': 'Mercury', 'zodiac_sign': 'Cancer', 'motion_quality': 'entering', 'auspiciousness': 'good'},
    'rubeus': {'figure_id': 'geomancy:rubeus', 'latin_name': 'Rubeus', 'english_name': 'Red', 'chinese_name': '赤红', 'rows_fire_air_water_earth': [2, 1, 2, 2], 'bit_code': '2122', 'point_sum': 7, 'can_be_judge': False, 'element': 'fire', 'planet': 'Mars', 'zodiac_sign': 'Gemini', 'motion_quality': 'exiting', 'auspiciousness': 'evil'},
    'caput_draconis': {'figure_id': 'geomancy:caput_draconis', 'latin_name': 'Caput Draconis', 'english_name': 'Head of the Dragon', 'chinese_name': '龙头', 'rows_fire_air_water_earth': [2, 1, 1, 1], 'bit_code': '2111', 'point_sum': 5, 'can_be_judge': False, 'element': 'earth', 'planet': 'North Node', 'zodiac_sign': 'Virgo', 'motion_quality': 'entering', 'auspiciousness': 'good'},
    'cauda_draconis': {'figure_id': 'geomancy:cauda_draconis', 'latin_name': 'Cauda Draconis', 'english_name': 'Tail of the Dragon', 'chinese_name': '龙尾', 'rows_fire_air_water_earth': [1, 1, 1, 2], 'bit_code': '1112', 'point_sum': 5, 'can_be_judge': False, 'element': 'fire', 'planet': 'South Node', 'zodiac_sign': 'Sagittarius', 'motion_quality': 'exiting', 'auspiciousness': 'evil'},
}

ROWS_TO_SLUG: dict[tuple[int, int, int, int], str] = {v: k for k, v in GEOMANCY_16_ROWS.items()}
SUPPORTED_HOUSE_MODES = ("traditional_cattan", "agrippa_angular")

AGRIPPA_SHIELD_TO_HOUSE = {
    1: 1, 2: 10, 3: 7, 4: 4,     # Mothers -> Angular houses
    5: 2, 6: 11, 7: 8, 8: 5,     # Daughters -> Succedent houses
    9: 3, 10: 12, 11: 9, 12: 6,  # Nephews -> Cadent houses
}

_ELEM_REL_MAP = {
    ("fire", "air"): "harmonious_active_synergy",
    ("air", "fire"): "harmonious_active_synergy",
    ("water", "earth"): "harmonious_receptive_synergy",
    ("earth", "water"): "harmonious_receptive_synergy",
    ("fire", "water"): "contrary_elemental_clash",
    ("water", "fire"): "contrary_elemental_clash",
    ("air", "earth"): "contrary_elemental_clash",
    ("earth", "air"): "contrary_elemental_clash",
    ("fire", "earth"): "dry_frictional_tension",
    ("earth", "fire"): "dry_frictional_tension",
    ("air", "water"): "moist_mutable_flux",
    ("water", "air"): "moist_mutable_flux",
}

_PTOLEMAIC_ASPECTS = (
    ("conjunction", 0.0, 8.0),
    ("sextile", 60.0, 6.0),
    ("square", 90.0, 7.0),
    ("trine", 120.0, 8.0),
    ("opposition", 180.0, 8.0),
)


def add_geomantic_rows(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """F_2^4 geomantic addition: odd sum -> 1 point, even sum -> 2 points."""
    return tuple(2 if (x + y) % 2 == 0 else 1 for x, y in zip(a, b))  # type: ignore[return-value]


def _normalize_mother(item: Any, idx: int) -> tuple[int, int, int, int]:
    if isinstance(item, str):
        key = item.strip().lower().replace("geomancy:", "").replace(" ", "_").replace("-", "_")
        if key not in GEOMANCY_16_ROWS:
            raise ValueError(f"mothers[{idx}] 未知卦象名: {item!r}（有效值: {sorted(GEOMANCY_16_ROWS)}）")
        return GEOMANCY_16_ROWS[key]
    if isinstance(item, (list, tuple)) and len(item) == 4:
        out = []
        for r_i, v in enumerate(item):
            if isinstance(v, bool) or not isinstance(v, int) or v not in (1, 2):
                raise ValueError(f"mothers[{idx}][{r_i}] 必须为严格整数 1 或 2，当前: {v!r}")
            out.append(v)
        return tuple(out)  # type: ignore[return-value]
    raise ValueError(f"mothers[{idx}] 必须为卦象名字符串或长度 4 的 [1|2] 数组，当前: {item!r}")


def _mothers_from_seed(seed: str) -> list[tuple[int, int, int, int]]:
    if not isinstance(seed, str) or not seed.strip():
        raise ValueError("deterministic_seed 必须为非空字符串")
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    bits = []
    for byte in digest[:2]:
        for shift in range(7, -1, -1):
            bits.append(1 if ((byte >> shift) & 1) else 2)
    return [tuple(bits[i * 4 : (i + 1) * 4]) for i in range(4)]  # type: ignore[misc]


def _are_houses_adjacent(h1: int, h2: int) -> bool:
    diff = abs(h1 - h2)
    return diff == 1 or diff == 11


def _load_db_maps(
    sqlite_path: Path,
) -> tuple[
    dict[str, dict[str, Any]],
    dict[tuple[str, int], dict[str, Any]],
    dict[tuple[str, str], dict[str, Any]],
]:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    figs = {}
    for r in conn.execute("SELECT * FROM geomancy_figures_16").fetchall():
        d = dict(r)
        slug = d["figure_id"].split(":", 1)[1]
        d["rows_fire_air_water_earth"] = json.loads(d.pop("rows_json"))
        d["can_be_judge"] = bool(d["can_be_judge"])
        figs[slug] = d
    rules = {}
    for r in conn.execute("SELECT * FROM geomancy_figure_in_house_rules").fetchall():
        d = dict(r)
        rules[(d["figure_id"], d["house_number"])] = d
    triads: dict[tuple[str, str], dict[str, Any]] = {}
    has_triads = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='geomancy_court_triads_128'"
    ).fetchone()
    if has_triads:
        for r in conn.execute("SELECT * FROM geomancy_court_triads_128").fetchall():
            d = dict(r)
            triads[(d["right_witness_id"], d["left_witness_id"])] = d
    conn.close()
    return figs, rules, triads


def _fallback_court_triad(rw_entry: dict[str, Any], lw_entry: dict[str, Any], j_entry: dict[str, Any]) -> dict[str, Any]:
    e1, e2 = rw_entry["element"], lw_entry["element"]
    elem_rel = f"identical_{e1}_resonance" if e1 == e2 else _ELEM_REL_MAP[(e1, e2)]
    parity_cls = "even_pair" if (rw_entry["point_sum"] % 2 == 0) else "odd_pair"
    j_slug = j_entry["figure_slug"]
    rw_pol, lw_pol = rw_entry["auspiciousness"], lw_entry["auspiciousness"]
    if j_slug in ("fortuna_major", "acquisitio"):
        verdict = "favorable" if "evil" not in (rw_pol, lw_pol) else "delayed_favorable"
    elif j_slug == "fortuna_minor":
        verdict = "favorable" if rw_pol == "good" and lw_pol == "good" else "delayed_favorable"
    elif j_slug in ("carcer", "amissio"):
        verdict = "unfavorable" if not (rw_pol == "good" and lw_pol == "good") else "contested_mixed"
    elif j_slug == "conjunctio":
        verdict = "unfavorable" if ("evil" in (rw_pol, lw_pol) and "good" not in (rw_pol, lw_pol)) else ("delayed_favorable" if "good" in (rw_pol, lw_pol) else "contested_mixed")
    else:
        verdict = "favorable" if (rw_pol == "good" and lw_pol == "good") else ("unfavorable" if (rw_pol == "evil" and lw_pol == "evil") else "contested_mixed")
    return {
        "triad_id": f"geomancy:triad:{rw_entry['figure_slug']}__{lw_entry['figure_slug']}",
        "right_witness_id": rw_entry["figure_id"],
        "left_witness_id": lw_entry["figure_id"],
        "judge_figure_id": j_entry["figure_id"],
        "witness_parity_class": parity_cls,
        "elemental_relation": elem_rel,
        "perfection_verdict": verdict,
        "source": "in_memory_gf2_fallback",
    }


def cast_geomantic_chart(
    mothers: list[Any] | None = None,
    deterministic_seed: str | None = None,
    quesited_house: int = 7,
    house_mapping_mode: str = "traditional_cattan",
    sqlite_path: Path | None = None,
    querent_house: int = 1,
) -> dict[str, Any]:
    """Deterministically cast a 15-position Shield Chart (+ Reconciler) & 12-House Chart."""
    if (mothers is None) == (deterministic_seed is None):
        raise ValueError("必须严格二选一（XOR）：提供 mothers（4 个母卦）或 deterministic_seed（确定性种子），不可同时提供或同时为空")
    if isinstance(querent_house, bool) or not isinstance(querent_house, int) or not (1 <= querent_house <= 12):
        raise ValueError(f"querent_house 必须为 1..12 的严格整数，当前: {querent_house!r}")
    if isinstance(quesited_house, bool) or not isinstance(quesited_house, int) or not (1 <= quesited_house <= 12):
        raise ValueError(f"quesited_house 必须为 1..12 的严格整数，当前: {quesited_house!r}")
    if house_mapping_mode not in SUPPORTED_HOUSE_MODES:
        raise ValueError(f"house_mapping_mode 必须为 {SUPPORTED_HOUSE_MODES} 之一，当前: {house_mapping_mode!r}")

    if mothers is not None:
        if not isinstance(mothers, (list, tuple)) or len(mothers) != 4:
            raise ValueError("mothers 必须为长度恰好为 4 的列表")
        m_rows = [_normalize_mother(m, i) for i, m in enumerate(mothers)]
        seed_used = None
    else:
        assert deterministic_seed is not None
        m_rows = _mothers_from_seed(deterministic_seed)
        seed_used = deterministic_seed

    d_rows: list[tuple[int, int, int, int]] = [
        (m_rows[0][k], m_rows[1][k], m_rows[2][k], m_rows[3][k]) for k in range(4)
    ]
    n1 = add_geomantic_rows(m_rows[0], m_rows[1])
    n2 = add_geomantic_rows(m_rows[2], m_rows[3])
    n3 = add_geomantic_rows(d_rows[0], d_rows[1])
    n4 = add_geomantic_rows(d_rows[2], d_rows[3])
    rw = add_geomantic_rows(n1, n2)
    lw = add_geomantic_rows(n3, n4)
    judge = add_geomantic_rows(rw, lw)
    if sum(judge) % 2 != 0:
        raise RuntimeError(f"数学守恒违背：裁判官点数之和必须为偶数，实际 {judge}")
    reconciler = add_geomantic_rows(m_rows[0], judge)

    shield_rows: dict[int, tuple[int, int, int, int]] = {
        1: m_rows[0], 2: m_rows[1], 3: m_rows[2], 4: m_rows[3],
        5: d_rows[0], 6: d_rows[1], 7: d_rows[2], 8: d_rows[3],
        9: n1, 10: n2, 11: n3, 12: n4,
        13: rw, 14: lw, 15: judge, 16: reconciler,
    }

    resolved_db: Path | None = None
    if sqlite_path is not None:
        p_db = Path(sqlite_path)
        if p_db.is_file():
            resolved_db = p_db
        else:
            raise FileNotFoundError(f"指定的只读 SQLite 数据库不存在: {p_db}")
    else:
        default_candidate = Path(
            os.getenv("HERMETIC_CANON_DB", str((ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()) / "dist" / "canon.sqlite"))
        )
        if default_candidate.is_file():
            resolved_db = default_candidate

    if resolved_db is not None:
        figs_map, rules_map, triads_map = _load_db_maps(resolved_db)
    else:
        figs_map, rules_map, triads_map = IN_MEMORY_FIGURES_16, {}, {}

    def _entry(pos: int, rows: tuple[int, int, int, int]) -> dict[str, Any]:
        slug = ROWS_TO_SLUG[rows]
        meta = figs_map[slug]
        return {
            "position": pos,
            "figure_slug": slug,
            "figure_id": meta["figure_id"],
            "latin_name": meta["latin_name"],
            "english_name": meta["english_name"],
            "chinese_name": meta["chinese_name"],
            "rows_fire_air_water_earth": list(rows),
            "bit_code": meta["bit_code"],
            "point_sum": meta["point_sum"],
            "can_be_judge": meta["can_be_judge"],
            "element": meta["element"],
            "planet": meta["planet"],
            "zodiac_sign": meta["zodiac_sign"],
            "auspiciousness": meta["auspiciousness"],
        }

    shield_chart = {str(pos): _entry(pos, shield_rows[pos]) for pos in range(1, 17)}

    house_chart: dict[int, dict[str, Any]] = {}
    for shield_pos in range(1, 13):
        house_num = shield_pos if house_mapping_mode == "traditional_cattan" else AGRIPPA_SHIELD_TO_HOUSE[shield_pos]
        ent = dict(shield_chart[str(shield_pos)])
        ent["house_number"] = house_num
        ent["from_shield_position"] = shield_pos
        rule = rules_map.get((ent["figure_id"], house_num))
        if rule:
            ent["house_judgment_en"] = rule["judgment_summary_en"]
            ent["house_judgment_zh"] = rule["judgment_summary_zh"]
            ent["dignity_polarity"] = rule["dignity_polarity"]
            ent["rule_locator"] = rule["locator"]
        house_chart[house_num] = ent

    q_slug = house_chart[querent_house]["figure_slug"]
    s_slug = house_chart[quesited_house]["figure_slug"]
    q_houses = [h for h in range(1, 13) if house_chart[h]["figure_slug"] == q_slug]
    s_houses = [h for h in range(1, 13) if house_chart[h]["figure_slug"] == s_slug]

    single_house_self_query = (querent_house == quesited_house)
    perfections: list[dict[str, Any]] = []
    if not single_house_self_query:
        if q_slug == s_slug:
            perfections.append({
                "mode": "Occupation",
                "detail": f"Querent (H{querent_house}) and Quesited (H{quesited_house}) share {house_chart[querent_house]['latin_name']}.",
            })
        conj_hits = []
        for h in q_houses:
            if h != querent_house and _are_houses_adjacent(h, quesited_house):
                conj_hits.append(f"Querent ({q_slug}) in H{h} adjacent to Quesited H{quesited_house}")
        for h in s_houses:
            if h != quesited_house and _are_houses_adjacent(h, querent_house):
                conj_hits.append(f"Quesited ({s_slug}) in H{h} adjacent to Querent H{querent_house}")
        if conj_hits:
            perfections.append({"mode": "Conjunction", "detail": "; ".join(conj_hits)})

        mut_hits = []
        for hq in q_houses:
            for hs in s_houses:
                if (hq, hs) != (querent_house, quesited_house) and _are_houses_adjacent(hq, hs):
                    mut_hits.append(f"H{hq} ({q_slug}) adjacent to H{hs} ({s_slug})")
        if mut_hits:
            perfections.append({"mode": "Mutation", "detail": "; ".join(mut_hits[:4])})

        trans_hits = []
        for slug_c in GEOMANCY_16_ROWS:
            if slug_c in (q_slug, s_slug):
                continue
            c_houses = [h for h in range(1, 13) if house_chart[h]["figure_slug"] == slug_c]
            if len(c_houses) >= 2:
                near_q = [hc for hc in c_houses if any(_are_houses_adjacent(hc, hq) for hq in q_houses)]
                near_s = [hc for hc in c_houses if any(_are_houses_adjacent(hc, hs) for hs in s_houses)]
                if near_q and near_s:
                    trans_hits.append(f"{slug_c} bridges H{near_q[0]} (near Querent) and H{near_s[0]} (near Quesited)")
        if trans_hits:
            perfections.append({"mode": "Translation", "detail": "; ".join(trans_hits[:3])})

    j_fire = judge[0]
    via_puncti_paths: list[list[int]] = []
    witness_parents = {13: (9, 10), 14: (11, 12)}
    nephew_parents = {9: (1, 2), 10: (3, 4), 11: (5, 6), 12: (7, 8)}
    for w_pos in (13, 14):
        if shield_rows[w_pos][0] == j_fire:
            for n_pos in witness_parents[w_pos]:
                if shield_rows[n_pos][0] == j_fire:
                    for m_pos in nephew_parents[n_pos]:
                        if shield_rows[m_pos][0] == j_fire:
                            via_puncti_paths.append([15, w_pos, n_pos, m_pos])

    is_active_single = (j_fire == 1)

    by_slug: dict[str, list[int]] = {}
    for h in range(1, 13):
        by_slug.setdefault(house_chart[h]["figure_slug"], []).append(h)
    company_of_houses = [
        {"figure_slug": sl, "houses": hs} for sl, hs in sorted(by_slug.items()) if len(hs) > 1
    ]

    twelve_houses_sum = sum(house_chart[h]["point_sum"] for h in range(1, 13))
    all_15_sum = sum(shield_chart[str(p)]["point_sum"] for p in range(1, 16))
    all_16_sum = sum(shield_chart[str(p)]["point_sum"] for p in range(1, 17))
    part_of_fortune_house = ((twelve_houses_sum - 1) % 12) + 1

    warnings = []
    if house_chart[1]["figure_slug"] in ("rubeus", "cauda_draconis"):
        warnings.append(
            f"Cattan 1591 Warning: {house_chart[1]['latin_name']} occupies House 1 — classical geomancers advise suspending or treating judgment with extreme caution."
        )

    rw_ent, lw_ent, j_ent = shield_chart["13"], shield_chart["14"], shield_chart["15"]
    db_triad = triads_map.get((rw_ent["figure_id"], lw_ent["figure_id"]))
    if db_triad is not None:
        court_triad_judgment = dict(db_triad)
        court_triad_judgment["source"] = "canon_sqlite_128"
    else:
        court_triad_judgment = _fallback_court_triad(rw_ent, lw_ent, j_ent)

    return {
        "tradition_id": "medieval_geomancy",
        "witness_attribution": {
            "primary": "eebo_pseudo_agrippa_1655_a26563 (Pseudo-Agrippa 1655 Of Geomancy & Gerard of Cremona — spurious Agrippa attribution)",
            "secondary": "cattan_1591_geomancie (Christopher Cattan 1591)",
        },
        "input_mode": "deterministic_seed" if seed_used is not None else "explicit_mothers",
        "deterministic_seed": seed_used,
        "house_mapping_mode": house_mapping_mode,
        "querent_house": querent_house,
        "quesited_house": quesited_house,
        "shield_chart": shield_chart,
        "house_chart": {str(h): house_chart[h] for h in range(1, 13)},
        "court_summary": {
            "right_witness": rw_ent,
            "left_witness": lw_ent,
            "judge": j_ent,
            "reconciler": shield_chart["16"],
            "judge_even_parity_verified": (j_ent["point_sum"] % 2 == 0),
            "court_triad_judgment": court_triad_judgment,
        },
        "querent_vs_quesited": {
            "querent_house": querent_house,
            "querent_figure": house_chart[querent_house]["latin_name"],
            "quesited_house": quesited_house,
            "quesited_figure": house_chart[quesited_house]["latin_name"],
            "single_house_self_query": single_house_self_query,
            "perfections": perfections,
        },
        "via_puncti": {
            "judge_fire_row_points": j_fire,
            "judge_fire_line_is_active_single": is_active_single,
            "active_via_puncti_paths": via_puncti_paths if is_active_single else [],
            "passive_even_parity_paths": via_puncti_paths if not is_active_single else [],
            "paths_judge_to_origin": via_puncti_paths,
        },
        "chart_numerics": {
            "twelve_houses_point_sum": twelve_houses_sum,
            "all_15_shield_point_sum": all_15_sum,
            "all_16_with_reconciler_point_sum": all_16_sum,
            "balance_vs_96": all_16_sum - 96,
            "part_of_fortune_house": part_of_fortune_house,
        },
        "company_of_houses": company_of_houses,
        "classical_warnings": warnings,
    }


def _compute_true_lunar_nodes_deg(jd_ut: float) -> tuple[float, float]:
    """Compute Meeus Chapter 47 True Ascending Lunar Node (Caput Draconis) & Descending Node (Cauda Draconis) in degrees."""
    T = (float(jd_ut) - 2451545.0) / 36525.0
    omega_mean = (
        125.0445479
        - 1934.1362891 * T
        + 0.0020754 * T * T
        + (T * T * T) / 467441.0
        - (T * T * T * T) / 60616000.0
    )
    D = math.radians((297.8501921 + 445267.1114034 * T - 0.0018819 * T * T) % 360.0)
    M = math.radians((357.5291092 + 35999.0502909 * T - 0.0001536 * T * T) % 360.0)
    Mp = math.radians((134.9633964 + 477198.8675055 * T + 0.0087414 * T * T) % 360.0)
    F = math.radians((93.2720950 + 483202.0175233 * T - 0.0036539 * T * T) % 360.0)
    delta_node = (
        -1.4979 * math.sin(2.0 * (D - F))
        - 0.1500 * math.sin(M)
        - 0.1226 * math.sin(2.0 * D)
        + 0.1176 * math.sin(2.0 * F)
        - 0.0801 * math.sin(2.0 * (Mp - F))
    )
    north_deg = (omega_mean + delta_node) % 360.0
    south_deg = (north_deg + 180.0) % 360.0
    return (north_deg, south_deg)


def _parse_utc_iso(utc_iso: str) -> dt.datetime:
    if not isinstance(utc_iso, str) or not utc_iso.strip():
        raise ValueError("utc_iso 必须为非空 ISO-8601 时间字符串")
    s = utc_iso.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(s)
    return parsed.replace(tzinfo=dt.timezone.utc) if parsed.tzinfo is None else parsed.astimezone(dt.timezone.utc)


def _evaluate_ptolemaic_aspect(lon_a: float, lon_b: float) -> dict[str, Any] | None:
    sep = _ephem.angular_sep(lon_a, lon_b)
    for asp_name, exact_deg, max_orb in _PTOLEMAIC_ASPECTS:
        orb = abs(sep - exact_deg)
        if orb <= max_orb:
            return {
                "aspect": asp_name,
                "exact_angle_deg": exact_deg,
                "separation_deg": round(sep, 4),
                "orb_deg": round(orb, 4),
                "polarity": "harmonious" if asp_name in ("trine", "sextile") else ("challenging" if asp_name in ("square", "opposition") else "conjunct"),
            }
    return None


def project_astronomical_geomancy_chart(
    mothers: list[Any] | None = None,
    deterministic_seed: str | None = None,
    utc_iso: str = "2026-03-20T12:00:00Z",
    lat: float = 51.5074,
    lon: float = -0.1278,
    house_system: str = "regiomontanus",
    ephemeris_backend: str = "auto",
    querent_house: int = 1,
    quesited_house: int = 7,
    sqlite_path: Path | None = None,
) -> dict[str, Any]:
    """Couple Gerard of Cremona's *Astronomical Geomancy* (EEBO A26563/A26564) with live MIT astronomical sky."""
    _ephem._validate_lat_lon(lat, lon)
    hsys = _ephem._validate_house_system(house_system)
    backend_id, backend_license, backend_label = _ephem._resolve_ephemeris_backend(ephemeris_backend)
    utc_dt = _parse_utc_iso(utc_iso)
    jd_ut = _ephem.utc_to_jd(utc_dt)

    # 1. Cast base 16-figure Shield + Agrippa/Gerard Angular 12-house chart
    base_chart = cast_geomantic_chart(
        mothers=mothers,
        deterministic_seed=deterministic_seed,
        querent_house=querent_house,
        quesited_house=quesited_house,
        house_mapping_mode="agrippa_angular",
        sqlite_path=sqlite_path,
    )

    # 2. Compute true Ascendant, MC, and 12 house cusps
    cusp_data = _ephem.compute_classical_house_cusps(
        jd_ut, lat, lon, house_system=hsys, ephemeris_backend=backend_id
    )
    asc_deg = cusp_data["ascendant_deg"]
    mc_deg = cusp_data["mc_deg"]
    cusps = cusp_data["cusps_deg"]
    asc_sign_idx = int(asc_deg // 30.0) % 12
    asc_sign = _ephem.ZODIAC_SIGNS[asc_sign_idx]

    # Determine daytime sect & planetary day/hour (graceful fallback above 65 deg latitude)
    planetary_hour_info: dict[str, Any] | None = None
    try:
        planetary_hour_info = _ephem.compute_planetary_hour(jd_ut, lat, lon, ephemeris_backend=backend_id)
        is_daytime = bool(planetary_hour_info["is_daytime"])
    except ValueError:
        sun_alt = _ephem._sun_apparent_disc_center_alt_deg(jd_ut, lat, lon, 0.0, backend_id)
        is_daytime = sun_alt >= 0.0

    # 3. Evaluate all 7 classical planets + True North/South Lunar Nodes
    sun_lon, _ = _ephem._calc_planet_lon_speed(jd_ut, "sun", ephemeris_backend=backend_id)
    celestial_bodies: dict[str, dict[str, Any]] = {}
    for p_key in _ephem.CLASSICAL_PLANETS:
        st = _ephem.evaluate_planet_dignity(
            jd_ut, p_key, sun_lon_cache=sun_lon, is_daytime=is_daytime, ephemeris_backend=backend_id
        )
        st["house"] = _ephem.locate_longitude_in_houses(st["longitude_deg"], cusps)
        celestial_bodies[p_key] = st

    north_deg, south_deg = _compute_true_lunar_nodes_deg(jd_ut)
    for node_key, node_deg in (("north_node", north_deg), ("south_node", south_deg)):
        s_idx = int(node_deg // 30.0) % 12
        celestial_bodies[node_key] = {
            "planet": node_key,
            "longitude_deg": round(node_deg, 4),
            "sign": _ephem.ZODIAC_SIGNS[s_idx],
            "degree_in_sign": round(node_deg % 30.0, 4),
            "house": _ephem.locate_longitude_in_houses(node_deg, cusps),
            "is_retrograde": True,
            "dignity_score": 3 if (node_key == "north_node" and s_idx == 2) or (node_key == "south_node" and s_idx == 8) else 0,
            "essential_dignities": ["exaltation_gemini"] if (node_key == "north_node" and s_idx == 2) else (["exaltation_sagittarius"] if (node_key == "south_node" and s_idx == 8) else []),
            "essential_debilities": [],
            "is_peregrine": False,
        }

    def _fig_planet_to_key(p_label: str) -> str:
        low = p_label.strip().lower().replace(" ", "_")
        return low  # sun, moon, mercury, venus, mars, jupiter, saturn, north_node, south_node

    # 4. Project the 12 geomantic houses onto the real astronomical horoscope houses
    projected_houses: dict[str, dict[str, Any]] = {}
    for h_num in range(1, 13):
        cusp_deg = cusps[h_num - 1]
        cusp_sign_idx = int(cusp_deg // 30.0) % 12
        cusp_sign = _ephem.ZODIAC_SIGNS[cusp_sign_idx]
        whole_sign_from_asc = _ephem.ZODIAC_SIGNS[(asc_sign_idx + h_num - 1) % 12]
        h_fig = base_chart["house_chart"][str(h_num)]
        fig_ruler_key = _fig_planet_to_key(h_fig["planet"])
        ruler_sky = celestial_bodies[fig_ruler_key]
        occupants = [b_key for b_key, b_val in celestial_bodies.items() if b_val["house"] == h_num]

        projected_houses[str(h_num)] = {
            "house_number": h_num,
            "cusp_longitude_deg": round(cusp_deg, 4),
            "cusp_sign": cusp_sign,
            "gerard_whole_sign_from_asc": whole_sign_from_asc,
            "geomantic_figure": {
                "figure_id": h_fig["figure_id"],
                "figure_slug": h_fig["figure_slug"],
                "latin_name": h_fig["latin_name"],
                "chinese_name": h_fig["chinese_name"],
                "natural_zodiac_sign": h_fig["zodiac_sign"].lower(),
                "natural_planet_ruler": fig_ruler_key,
                "from_shield_position": h_fig["from_shield_position"],
                "house_judgment_en": h_fig.get("house_judgment_en"),
                "house_judgment_zh": h_fig.get("house_judgment_zh"),
            },
            "figure_ruler_live_state": {
                "body": fig_ruler_key,
                "longitude_deg": ruler_sky["longitude_deg"],
                "sign": ruler_sky["sign"],
                "occupied_house": ruler_sky["house"],
                "dignity_score": ruler_sky["dignity_score"],
                "is_retrograde": ruler_sky["is_retrograde"],
            },
            "astronomical_occupants": occupants,
            "zodiacal_concord": (h_fig["zodiac_sign"].lower() in (cusp_sign, whole_sign_from_asc)),
        }

    # 5. Evaluate Ptolemaic aspects across celestial rulers of Querent, Quesited, and Judge
    q_fig = base_chart["house_chart"][str(querent_house)]
    s_fig = base_chart["house_chart"][str(quesited_house)]
    j_fig = base_chart["court_summary"]["judge"]

    q_ruler = _fig_planet_to_key(q_fig["planet"])
    s_ruler = _fig_planet_to_key(s_fig["planet"])
    j_ruler = _fig_planet_to_key(j_fig["planet"])

    querent_quesited_sky_aspect = (
        None
        if q_ruler == s_ruler
        else _evaluate_ptolemaic_aspect(
            celestial_bodies[q_ruler]["longitude_deg"],
            celestial_bodies[s_ruler]["longitude_deg"],
        )
    )
    all_sky_aspects: list[dict[str, Any]] = []
    body_keys = list(celestial_bodies.keys())
    for i in range(len(body_keys)):
        for k in range(i + 1, len(body_keys)):
            b1, b2 = body_keys[i], body_keys[k]
            if {b1, b2} == {"north_node", "south_node"}:
                continue
            asp = _evaluate_ptolemaic_aspect(
                celestial_bodies[b1]["longitude_deg"],
                celestial_bodies[b2]["longitude_deg"],
            )
            if asp is not None:
                all_sky_aspects.append({"body_a": b1, "body_b": b2, **asp})

    # House-cusp geometric aspect between Querent house cusp & Quesited house cusp
    house_cusp_aspect = (
        None
        if querent_house == quesited_house
        else _evaluate_ptolemaic_aspect(cusps[querent_house - 1], cusps[quesited_house - 1])
    )

    return {
        "tradition_id": "medieval_geomancy",
        "doctrine": "Gerard of Cremona Astronomical Geomancy (EEBO A26563 / A26564) coupled with True Ephemeris Sky",
        "ephemeris_provenance": {
            "backend": backend_id,
            "license": backend_license,
            "engine_label": backend_label,
            "utc_iso": utc_dt.isoformat(),
            "julian_day_ut": round(jd_ut, 6),
            "latitude_deg": float(lat),
            "longitude_deg": float(lon),
            "house_system": hsys,
            "is_daytime_sect": is_daytime,
            "planetary_hour": planetary_hour_info,
        },
        "angles": {
            "ascendant_deg": round(asc_deg, 4),
            "ascendant_sign": asc_sign,
            "mc_deg": round(mc_deg, 4),
            "mc_sign": _ephem.ZODIAC_SIGNS[int(mc_deg // 30.0) % 12],
            "descendant_deg": round(cusp_data["descendant_deg"], 4),
            "ic_deg": round(cusp_data["ic_deg"], 4),
            "cusps_deg": [round(c, 4) for c in cusps],
        },
        "celestial_bodies": celestial_bodies,
        "projected_horoscope_houses": projected_houses,
        "significator_coupling": {
            "querent": {
                "house": querent_house,
                "figure": q_fig["latin_name"],
                "figure_zodiac_sign": q_fig["zodiac_sign"].lower(),
                "planetary_ruler": q_ruler,
                "ruler_sky_state": celestial_bodies[q_ruler],
            },
            "quesited": {
                "house": quesited_house,
                "figure": s_fig["latin_name"],
                "figure_zodiac_sign": s_fig["zodiac_sign"].lower(),
                "planetary_ruler": s_ruler,
                "ruler_sky_state": celestial_bodies[s_ruler],
            },
            "judge": {
                "figure": j_fig["latin_name"],
                "figure_zodiac_sign": j_fig["zodiac_sign"].lower(),
                "planetary_ruler": j_ruler,
                "ruler_sky_state": celestial_bodies[j_ruler],
            },
            "same_planetary_ruler_translation": (q_ruler == s_ruler and querent_house != quesited_house),
            "querent_quesited_ruler_aspect": querent_quesited_sky_aspect,
            "querent_quesited_cusp_aspect": house_cusp_aspect,
        },
        "active_ptolemaic_sky_aspects": all_sky_aspects,
        "geomantic_shield_and_court": {
            "shield_chart": base_chart["shield_chart"],
            "court_summary": base_chart["court_summary"],
            "querent_vs_quesited": base_chart["querent_vs_quesited"],
            "via_puncti": base_chart["via_puncti"],
            "chart_numerics": base_chart["chart_numerics"],
        },
    }


def run_self_test(sqlite_path: Path | None = None) -> None:
    """Pure algorithmic self-test (works in isolated Wheel without dist/canon.sqlite); optionally verifies DB 192 rules & 128 triads."""
    old_env = os.environ.pop("HERMETIC_CANON_DB", None)
    try:
        c1 = cast_geomantic_chart(deterministic_seed="wave5a-test-seed", quesited_house=7, sqlite_path=None)
        c2 = cast_geomantic_chart(deterministic_seed="wave5a-test-seed", quesited_house=7, sqlite_path=None)
        assert c1 == c2, "Deterministic seed must produce byte-identical chart"
        assert c1["court_summary"]["judge_even_parity_verified"] is True
        assert c1["court_summary"]["court_triad_judgment"]["judge_figure_id"] == c1["court_summary"]["judge"]["figure_id"]

        seen_perfections: set[str] = set()
        seen_active_vp = False
        for i in range(200):
            ch = cast_geomantic_chart(deterministic_seed=f"parity-check-{i}", quesited_house=7, sqlite_path=None)
            assert ch["court_summary"]["judge"]["point_sum"] % 2 == 0
            assert ch["court_summary"]["judge"]["can_be_judge"] is True
            assert 1 <= ch["chart_numerics"]["part_of_fortune_house"] <= 12
            for pf in ch["querent_vs_quesited"]["perfections"]:
                seen_perfections.add(pf["mode"])
            if ch["via_puncti"]["active_via_puncti_paths"]:
                seen_active_vp = True
                assert ch["via_puncti"]["judge_fire_line_is_active_single"] is True
        assert seen_perfections == {"Occupation", "Conjunction", "Mutation", "Translation"}
        assert seen_active_vp, "Expected active single-point Via Puncti paths in 200 charts"

        c_self = cast_geomantic_chart(deterministic_seed="self-check", querent_house=1, quesited_house=1, sqlite_path=None)
        assert c_self["querent_vs_quesited"]["single_house_self_query"] is True
        assert c_self["querent_vs_quesited"]["perfections"] == []

        ct = cast_geomantic_chart(
            mothers=["via", "fortuna_major", "acquisitio", "puella"],
            quesited_house=10,
            house_mapping_mode="traditional_cattan",
            sqlite_path=None,
        )
        ca = cast_geomantic_chart(
            mothers=["via", "fortuna_major", "acquisitio", "puella"],
            quesited_house=10,
            house_mapping_mode="agrippa_angular",
            sqlite_path=None,
        )
        assert ct["house_chart"]["2"]["figure_slug"] == "fortuna_major"
        assert ca["house_chart"]["10"]["figure_slug"] == "fortuna_major"
        assert ca["house_chart"]["7"]["figure_slug"] == "acquisitio"
        assert ca["house_chart"]["4"]["figure_slug"] == "puella"

        astro = project_astronomical_geomancy_chart(
            deterministic_seed="gerard-vernal-2026",
            utc_iso="2026-03-20T12:00:00Z",
            lat=51.5074,
            lon=-0.1278,
            house_system="regiomontanus",
            sqlite_path=None,
        )
        assert astro["ephemeris_provenance"]["license"] == "MIT"
        assert len(astro["celestial_bodies"]) == 9
        assert len(astro["projected_horoscope_houses"]) == 12

        for bad_kwargs in (
            {},
            {"mothers": ["via", "via", "via", "via"], "deterministic_seed": "x"},
            {"deterministic_seed": "x", "quesited_house": True},
            {"deterministic_seed": "x", "quesited_house": 13},
            {"deterministic_seed": "x", "querent_house": True},
            {"deterministic_seed": "x", "querent_house": 0},
            {"deterministic_seed": "x", "house_mapping_mode": "invalid"},
        ):
            try:
                cast_geomantic_chart(sqlite_path=None, **bad_kwargs)  # type: ignore[arg-type]
                raise AssertionError(f"Expected ValueError for {bad_kwargs}")
            except ValueError:
                pass
    finally:
        if old_env is not None:
            os.environ["HERMETIC_CANON_DB"] = old_env

    db_note = "in-memory pure algorithmic"
    if sqlite_path is not None and Path(sqlite_path).is_file():
        cdb = cast_geomantic_chart(deterministic_seed="wave5a-test-seed", quesited_house=7, sqlite_path=Path(sqlite_path))
        for h_num in range(1, 13):
            hc = cdb["house_chart"][str(h_num)]
            assert hc.get("house_judgment_en") and hc.get("house_judgment_zh"), f"Missing DB judgment for H{h_num}"
        triad_j = cdb["court_summary"]["court_triad_judgment"]
        assert triad_j.get("source") == "canon_sqlite_128" and triad_j.get("triad_synthesis_en")
        db_note = "in-memory + DB 192-rule & 128-triad lookup"

    print(
        f"[PASS] geomancy_engine 自检通过 ({db_note}, 200/200 裁判官偶点数守恒, 4种成象+主动/被动Via Puncti+96点福点+杰拉德真天盘星占耦合完备, "
        f"seed Judge={c1['court_summary']['judge']['latin_name']}, "
        f"agrippa_angular H10={ca['house_chart']['10']['latin_name']}, XOR/bool 边界拦截通过)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic Medieval Geomancy F_2^4 & Gerard Astronomical Geomancy Engine")
    parser.add_argument("--sqlite", type=Path, default=None)
    parser.add_argument("--seed", type=str, default=None)
    parser.add_argument("--querent-house", type=int, default=1)
    parser.add_argument("--quesited-house", type=int, default=7)
    parser.add_argument("--mode", choices=list(SUPPORTED_HOUSE_MODES), default="traditional_cattan")
    parser.add_argument("--astronomical", action="store_true", help="Run Gerard Astronomical Geomancy projection")
    parser.add_argument("--utc-iso", type=str, default="2026-03-20T12:00:00Z")
    parser.add_argument("--lat", type=float, default=51.5074)
    parser.add_argument("--lon", type=float, default=-0.1278)
    parser.add_argument("--house-system", type=str, default="regiomontanus")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        run_self_test(args.sqlite)
        return
    if args.astronomical:
        res = project_astronomical_geomancy_chart(
            deterministic_seed=args.seed or "hermetic-canon-default",
            utc_iso=args.utc_iso,
            lat=args.lat,
            lon=args.lon,
            house_system=args.house_system,
            querent_house=args.querent_house,
            quesited_house=args.quesited_house,
            sqlite_path=args.sqlite,
        )
    else:
        res = cast_geomantic_chart(
            deterministic_seed=args.seed or "hermetic-canon-default",
            querent_house=args.querent_house,
            quesited_house=args.quesited_house,
            house_mapping_mode=args.mode,
            sqlite_path=args.sqlite,
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[GEOMANCY ENGINE FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
