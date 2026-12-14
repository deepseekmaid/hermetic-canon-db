"""跨五大体系原典语义编译器（v4.0.2 / 1.0.2）：只读 SQLite 单体系隔离、Picatrix 禁忌一票否决、阿格里帕善/驱役分列与可调用笔序 IR 推荐。"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.electional_engine import evaluate_election, normalize_purpose_keywords
from mcp_server.old_norse_runic_renderer import collect_runic_semantic_context, transliterate_old_norse

DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

VALID_TRADITIONS = (
    "agrippa_1533",
    "solomon_clavicula_1889",
    "picatrix_latin_ms",
    "dee_enochian_1580s",
    "old_norse_runic",
)
VALID_PLANETS = ("saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon")
VALID_ROLE_PREFS = ("auto", "intelligence", "spirit")

INTENT_PLANET_HINTS: dict[str, tuple[str, ...]] = {
    "jupiter": ("wealth", "prosperity", "fortune", "honor", "friendship", "goodwill", "finding_treasures", "trade", "发财", "财富", "商业", "繁荣", "幸运", "荣誉"),
    "venus": ("love", "marriage", "harmony", "art", "peace", "friendship", "beauty", "爱情", "婚姻", "和谐", "魅力", "和平"),
    "mars": ("victory", "courage", "protection", "war", "defense", "discord", "conflict", "胜利", "勇气", "防护", "驱魔", "战斗", "争斗"),
    "mercury": ("wisdom", "learning", "eloquence", "travel", "voyages", "journeys", "trade", "alchemy", "智慧", "学业", "口才", "旅行", "航行", "交易"),
    "sun": ("authority", "leadership", "glory", "health", "illuminating", "kingship", "权威", "领导", "健康", "荣耀", "成功"),
    "moon": ("dreams", "safe_navigation", "navigation", "intuition", "sea", "voyages", "travel", "梦境", "航行", "直觉", "海洋"),
    "saturn": ("discipline", "banishing", "binding", "endurance", "stability", "construction", "自律", "驱逐", "束缚", "稳固", "建筑"),
}


def _ro_conn(sqlite_path: Path) -> sqlite3.Connection:
    if not sqlite_path.is_file():
        raise FileNotFoundError(f"只读原典数据库不存在: {sqlite_path}")
    return sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)


def _validate_coord(val: Any, name: str, lo: float, hi: float) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} 必须为有限数值（禁止 bool）: {val!r}")
    f = float(val)
    if not math.isfinite(f) or not (lo <= f <= hi):
        raise ValueError(f"{name} 越界（必须在 {lo}..{hi} 内）: {val!r}")
    return f


def _infer_planet(raw_keywords: list[str], norm_keywords: list[str]) -> str:
    tokens = [t.strip().lower() for t in (raw_keywords + norm_keywords) if isinstance(t, str) and t.strip()]
    scores: dict[str, int] = {p: 0 for p in VALID_PLANETS}
    for tok in tokens:
        for planet, hints in INTENT_PLANET_HINTS.items():
            for h in hints:
                if tok == h or h in tok or tok in h:
                    scores[planet] += 2 if tok == h else 1
    best_planet = max(VALID_PLANETS, key=lambda p: scores[p])
    return best_planet if scores[best_planet] > 0 else "jupiter"


def _sanitize_fts5_term(text: str) -> str:
    cleaned = re.sub(r'[^A-Za-z0-9\s_-]+', ' ', text).strip()
    parts = [p for p in cleaned.split() if len(p) >= 2]
    if not parts:
        return ""
    return " OR ".join(f'"{p}"' for p in parts[:6])


def _keyword_matches(haystack_tokens: list[str], norm_keywords: list[str], raw_keywords: list[str]) -> list[str]:
    norm_set = {k.strip().lower() for k in (norm_keywords + raw_keywords) if isinstance(k, str) and k.strip()}
    matched: list[str] = []
    for item in haystack_tokens:
        low = str(item).strip().lower()
        if not low:
            continue
        for k in norm_set:
            if k == low or (len(k) >= 3 and (k in low or low in k)):
                matched.append(item)
                break
    return sorted(set(matched))


def compile_canonical_semantic_plan(
    sqlite_path: Path,
    intent_keywords: list[str],
    preferred_tradition: str = "auto",
    target_planet: str | None = None,
    entity_role_preference: str = "auto",
    latitude: float | None = None,
    longitude: float | None = None,
    utc_iso: str | None = None,
    forbid_malefic_houses: bool = False,
) -> dict[str, Any]:
    """跨五大体系编译单体系隔离的原典语义方案（绝不跨体系混搭、绝不编造现代伪语义）。"""
    if not isinstance(intent_keywords, list) or not intent_keywords or not all(isinstance(k, str) and k.strip() for k in intent_keywords):
        raise ValueError("intent_keywords 必须为非空字符串列表")
    if preferred_tradition != "auto" and preferred_tradition not in VALID_TRADITIONS:
        raise ValueError(f"非法 preferred_tradition: {preferred_tradition!r}")
    if target_planet is not None and target_planet not in VALID_PLANETS:
        raise ValueError(f"非法 target_planet: {target_planet!r}")
    if entity_role_preference not in VALID_ROLE_PREFS:
        raise ValueError(f"非法 entity_role_preference（仅允许 auto/intelligence/spirit）: {entity_role_preference!r}")
    if not isinstance(forbid_malefic_houses, bool):
        raise ValueError("forbid_malefic_houses 必须为布尔值")
    if (latitude is None) != (longitude is None):
        raise ValueError("latitude 与 longitude 必须成对提供或同时省略")
    lat_val = _validate_coord(latitude, "latitude", -90.0, 90.0) if latitude is not None else None
    lon_val = _validate_coord(longitude, "longitude", -180.0, 180.0) if longitude is not None else None

    norm_keywords = normalize_purpose_keywords(purpose_keywords=intent_keywords)
    inferred_planet = target_planet or _infer_planet(intent_keywords, norm_keywords)
    want_traditions = list(VALID_TRADITIONS) if preferred_tradition == "auto" else [preferred_tradition]

    conn = _ro_conn(sqlite_path)
    try:
        cert_rows = conn.execute(
            "SELECT tradition_id, certification_tier FROM tradition_certifications ORDER BY tradition_id"
        ).fetchall()
        certifications = {r[0]: {"certification_tier": r[1]} for r in cert_rows}

        tradition_plans: dict[str, Any] = {}
        recommended_stroke_ir_calls: list[dict[str, Any]] = []

        # ------------------------------------------------------------------
        # 1. Picatrix Latin MS (Lunar Mansions with hard veto + 36 Decans + 15 Behenian Stars)
        # ------------------------------------------------------------------
        if "picatrix_latin_ms" in want_traditions:
            m_rows = conn.execute(
                "SELECT entity_id, mansion_index, arabic_name_translit, latin_name, start_deg, end_deg, "
                "primary_purposes_json, prohibited_purposes_json, manuscript_folio, witness_id, locator "
                "FROM lunar_mansions ORDER BY mansion_index ASC"
            ).fetchall()
            favorable_mansions: list[dict[str, Any]] = []
            vetoed_mansions: list[dict[str, Any]] = []
            for r in m_rows:
                prim = json.loads(r[6]) if r[6] else []
                prohib = json.loads(r[7]) if r[7] else []
                hit_prohib = _keyword_matches(prohib, norm_keywords, intent_keywords)
                if hit_prohib:
                    vetoed_mansions.append({
                        "entity_id": r[0],
                        "mansion_index": r[1],
                        "arabic_name_translit": r[2],
                        "latin_name": r[3],
                        "matched_prohibited_purposes": hit_prohib,
                        "veto_reason": f"Picatrix 月宿 #{r[1]} {r[3]} 原典明文禁忌 {hit_prohib}，执行一票否决剔除。",
                        "witness_id": r[9],
                        "locator": r[10],
                    })
                    continue
                hit_prim = _keyword_matches(prim, norm_keywords, intent_keywords)
                if hit_prim:
                    favorable_mansions.append({
                        "entity_id": r[0],
                        "mansion_index": r[1],
                        "arabic_name_translit": r[2],
                        "latin_name": r[3],
                        "start_deg": r[4],
                        "end_deg": r[5],
                        "matched_purposes": hit_prim,
                        "primary_purposes": prim,
                        "prohibited_purposes": prohib,
                        "manuscript_folio": r[8],
                        "witness_id": r[9],
                        "locator": r[10],
                    })

            d_rows = conn.execute(
                "SELECT entity_id, decan_index, zodiac_sign, decan_in_sign, chaldean_ruler, effects_summary, witness_id, locator "
                "FROM picatrix_decans ORDER BY decan_index ASC"
            ).fetchall()
            matched_decans = []
            for d in d_rows:
                eff_low = (d[5] or "").lower()
                if d[4].lower() == inferred_planet or any(k.lower() in eff_low for k in norm_keywords if len(k) >= 3):
                    matched_decans.append({
                        "entity_id": d[0],
                        "decan_index": d[1],
                        "zodiac_sign": d[2],
                        "decan_in_sign": d[3],
                        "chaldean_ruler": d[4],
                        "effects_summary": d[5],
                        "witness_id": d[6],
                        "locator": d[7],
                    })

            b_rows = conn.execute(
                "SELECT entity_id, star_index, traditional_name, bayer_designation, planetary_nature_json, "
                "gemstone, herb, talismanic_image_summary, witness_id, locator "
                "FROM behenian_fixed_stars ORDER BY star_index ASC"
            ).fetchall()
            matched_behenian = []
            for b in b_rows:
                pnat = json.loads(b[4]) if b[4] else []
                img_low = (b[7] or "").lower()
                if inferred_planet in [x.lower() for x in pnat] or any(k.lower() in img_low for k in norm_keywords if len(k) >= 3):
                    matched_behenian.append({
                        "entity_id": b[0],
                        "star_index": b[1],
                        "traditional_name": b[2],
                        "bayer_designation": b[3],
                        "planetary_nature": pnat,
                        "gemstone": b[5],
                        "herb": b[6],
                        "talismanic_image_summary": b[7],
                        "tradition_note": "De Quindecim Stellis natural astral-sympathy tradition (Agrippa I.32 / II.47, LII); no Picatrix invocatory prayer",
                        "witness_id": b[8],
                        "locator": b[9],
                    })

            tradition_plans["picatrix_latin_ms"] = {
                "tradition_id": "picatrix_latin_ms",
                "certification_tier": certifications.get("picatrix_latin_ms", {}).get("certification_tier"),
                "target_planet": inferred_planet,
                "favorable_mansions": favorable_mansions[:8],
                "vetoed_mansions": vetoed_mansions,
                "matched_decans": matched_decans[:6],
                "behenian_stars": matched_behenian[:5],
                "tradition_isolation_note": "月宿与36旬核自 Picatrix 拉丁抄本（MS BJ 793）；15 贝赫尼恒星严格归属 De Quindecim Stellis / Agrippa 自然星辰感应传统，不混入 Picatrix 祷文。",
            }
            if matched_behenian:
                recommended_stroke_ir_calls.append({
                    "tradition": "picatrix_latin_ms",
                    "tool": "compile_ritual_stroke_program",
                    "arguments": {"tradition": "picatrix_latin_ms", "entity_id": matched_behenian[0]["entity_id"]},
                    "render_tool": "render_ritual_ductus_svg",
                })

        # ------------------------------------------------------------------
        # 2. Agrippa 1533 (Divine Scales + Intelligence vs Spirit explicit separation)
        # ------------------------------------------------------------------
        if "agrippa_1533" in want_traditions:
            k_row = conn.execute(
                "SELECT entity_id, planet, grid_order, magic_constant, sum_total, witness_id, locator "
                "FROM agrippa_kameas WHERE planet = ?",
                (inferred_planet,),
            ).fetchone()
            if k_row:
                k_eid, k_planet, k_order, k_mc, k_sum, k_wit, k_loc = k_row
                n_rows = conn.execute(
                    "SELECT name_id, role, transliteration, hebrew_consonants, gematria_mode, gematria_value, witness_id, locator "
                    "FROM agrippa_canonical_names WHERE entity_id = ? ORDER BY role ASC, name_id ASC",
                    (k_eid,),
                ).fetchall()
                intelligences = []
                spirits = []
                for nr in n_rows:
                    entry = {
                        "name_id": nr[0],
                        "role": nr[1],
                        "transliteration": nr[2],
                        "hebrew_consonants": nr[3],
                        "gematria_mode": nr[4],
                        "gematria_value": nr[5],
                        "witness_id": nr[6],
                        "locator": nr[7],
                    }
                    if nr[1] == "intelligence":
                        intelligences.append(entry)
                    elif nr[1] == "spirit":
                        spirits.append(entry)

                if entity_role_preference == "intelligence":
                    primary_entities = list(intelligences)
                elif entity_role_preference == "spirit":
                    primary_entities = list(spirits)
                else:
                    primary_entities = intelligences + spirits

                scale_rows = conn.execute(
                    "SELECT entity_id, scale_number, scale_variant, title, witness_id, locator "
                    "FROM agrippa_divine_scales WHERE scale_number = ? ORDER BY entity_id ASC",
                    (k_order,),
                ).fetchall()
                scales = [
                    {"entity_id": sr[0], "scale_number": sr[1], "scale_variant": sr[2], "title": sr[3], "witness_id": sr[4], "locator": sr[5]}
                    for sr in scale_rows
                ]
                tradition_plans["agrippa_1533"] = {
                    "tradition_id": "agrippa_1533",
                    "certification_tier": certifications.get("agrippa_1533", {}).get("certification_tier"),
                    "entity_id": k_eid,
                    "planet": k_planet,
                    "grid_order": k_order,
                    "magic_constant": k_mc,
                    "sum_total": k_sum,
                    "entity_role_preference": entity_role_preference,
                    "intelligences": intelligences,
                    "spirits": spirits,
                    "recommended_entities": primary_entities,
                    "divine_scales": scales,
                    "sigil_style_note": (
                        "agrippa_ringlet 对应阿格里帕 1533 原版木刻端环风（traditional_algorithmic）；"
                        "hermetic_kamea_path 对应 19 世纪赫尔墨斯派圆圈起笔→垂杠收笔（traditional_algorithmic，非 1533 原典显式笔顺）。"
                    ),
                    "witness_id": k_wit,
                    "locator": k_loc,
                }
                if primary_entities:
                    recommended_stroke_ir_calls.append({
                        "tradition": "agrippa_1533",
                        "tool": "compile_ritual_stroke_program",
                        "arguments": {
                            "tradition": "agrippa_1533",
                            "planet": k_planet,
                            "canonical_name_or_hebrew": primary_entities[0]["transliteration"],
                            "sigil_style": "agrippa_ringlet",
                        },
                        "render_tool": "render_ritual_ductus_svg",
                    })

        # ------------------------------------------------------------------
        # 3. Solomon Clavicula 1889 (44 Pentacles + WLC Psalms + Book II Rituals)
        # ------------------------------------------------------------------
        if "solomon_clavicula_1889" in want_traditions:
            p_rows = conn.execute(
                "SELECT entity_id, planet, pentacle_number, mathers_plate, mathers_figure, traditional_purpose, "
                "geometry_archetype, inner_geometry_fidelity, witness_id, locator "
                "FROM solomon_pentacles WHERE planet = ? ORDER BY pentacle_number ASC",
                (inferred_planet,),
            ).fetchall()
            pentacles = []
            for pr in p_rows:
                v_rows = conn.execute(
                    "SELECT pv.osis_id, pv.mathers_citation, hv.consonantal_hebrew "
                    "FROM solomon_pentacle_verses pv LEFT JOIN hebrew_verses hv ON pv.osis_id = hv.osis_id "
                    "WHERE pv.pentacle_id = ? ORDER BY pv.seq_order ASC",
                    (pr[0],),
                ).fetchall()
                purp_low = (pr[5] or "").lower()
                score = sum(1 for k in norm_keywords if len(k) >= 3 and k.lower() in purp_low)
                pentacles.append({
                    "entity_id": pr[0],
                    "planet": pr[1],
                    "pentacle_number": pr[2],
                    "mathers_plate": pr[3],
                    "mathers_figure": pr[4],
                    "traditional_purpose": pr[5],
                    "geometry_archetype": pr[6],
                    "inner_geometry_fidelity": pr[7],
                    "intent_match_score": score,
                    "consecration_verses": [
                        {"osis_id": vr[0], "mathers_citation": vr[1], "has_wlc_hebrew": bool(vr[2])}
                        for vr in v_rows
                    ],
                    "witness_id": pr[8],
                    "locator": pr[9],
                })
            pentacles.sort(key=lambda x: (-x["intent_match_score"], x["pentacle_number"]))

            b2_rows = conn.execute(
                "SELECT entity_id, chapter_roman, category, title, planetary_correspondence, procedure_summary, witness_id, locator "
                "FROM solomon_book2_rituals ORDER BY entity_id ASC"
            ).fetchall()
            book2_links = [
                {
                    "entity_id": br[0],
                    "chapter_roman": br[1],
                    "category": br[2],
                    "title": br[3],
                    "planetary_correspondence": br[4],
                    "procedure_summary": br[5],
                    "witness_id": br[6],
                    "locator": br[7],
                }
                for br in b2_rows
                if br[1] in ("I", "VIII", "X", "XIV", "XVII") or inferred_planet in (br[4] or "").lower()
            ]
            tradition_plans["solomon_clavicula_1889"] = {
                "tradition_id": "solomon_clavicula_1889",
                "certification_tier": certifications.get("solomon_clavicula_1889", {}).get("certification_tier"),
                "planet": inferred_planet,
                "recommended_timing": f"水星日/时或 {inferred_planet} 专时（Clavicula Salomonis Book II Ch. I / XIV / XVII）",
                "matched_pentacles": pentacles[:6],
                "book2_rituals": book2_links[:6],
            }
            if pentacles:
                recommended_stroke_ir_calls.append({
                    "tradition": "solomon_clavicula_1889",
                    "tool": "compile_ritual_stroke_program",
                    "arguments": {"tradition": "solomon_clavicula_1889", "entity_id": pentacles[0]["entity_id"]},
                    "render_tool": "render_ritual_ductus_svg",
                })

        # ------------------------------------------------------------------
        # 4. Dee Enochian 1580s (Heptarchia + 48 Keys + 91 Governors + Sigillum Dei)
        # ------------------------------------------------------------------
        if "dee_enochian_1580s" in want_traditions:
            h_row = conn.execute(
                "SELECT DISTINCT weekday, planet, king_name, prince_name, king_office, prince_office, sigil_artifact_id, locator, witness_id "
                "FROM enochian_heptarchia_bonorum WHERE LOWER(planet) = LOWER(?) LIMIT 1",
                (inferred_planet,),
            ).fetchone()
            heptarchia_court = None
            if h_row:
                heptarchia_court = {
                    "weekday": h_row[0],
                    "planet": h_row[1],
                    "king_name": h_row[2],
                    "prince_name": h_row[3],
                    "king_office": h_row[4],
                    "prince_office": h_row[5],
                    "sigil_artifact_id": h_row[6],
                    "locator": h_row[7],
                    "witness_id": h_row[8],
                }
            k_rows = conn.execute(
                "SELECT entity_id, call_number, title, scope_type, date_received, dee_english_text, witness_id, locator "
                "FROM enochian_angelic_keys ORDER BY call_number ASC"
            ).fetchall()
            matched_keys = []
            for kr in k_rows:
                txt_low = ((kr[2] or "") + " " + (kr[5] or "")).lower()
                if any(k.lower() in txt_low for k in norm_keywords if len(k) >= 3):
                    matched_keys.append({
                        "entity_id": kr[0],
                        "call_number": kr[1],
                        "title": kr[2],
                        "scope_type": kr[3],
                        "date_received": kr[4],
                        "historical_note": "1584 年克拉科夫天使以诺语原典口述逆向记录（BL Sloane MS 3191），不采用近代黄金黎明拟音。",
                        "witness_id": kr[6],
                        "locator": kr[7],
                    })
            if not matched_keys and k_rows:
                kr = k_rows[0]
                matched_keys.append({
                    "entity_id": kr[0],
                    "call_number": kr[1],
                    "title": kr[2],
                    "scope_type": kr[3],
                    "date_received": kr[4],
                    "historical_note": "1584 年克拉科夫天使以诺语原典口述逆向记录（BL Sloane MS 3191），不采用近代黄金黎明拟音。",
                    "witness_id": kr[6],
                    "locator": kr[7],
                })
            gov_rows = conn.execute(
                "SELECT g.name, g.home_domain, g.earth_region, a.name, g.witness_id "
                "FROM enochian_governors g JOIN enochian_aethyrs a ON g.aethyr_number = a.aethyr_number "
                "ORDER BY g.governor_number ASC LIMIT 6"
            ).fetchall()
            tradition_plans["dee_enochian_1580s"] = {
                "tradition_id": "dee_enochian_1580s",
                "certification_tier": certifications.get("dee_enochian_1580s", {}).get("certification_tier"),
                "planet": inferred_planet,
                "heptarchia_court": heptarchia_court,
                "matched_angelic_keys": matched_keys[:4],
                "sample_governors": [
                    {"name": g[0], "home_domain": g[1], "earth_region": g[2], "aethyr": g[3], "witness_id": g[4]}
                    for g in gov_rows
                ],
                "sigillum_dei_modes": {
                    "physical_fabrication_order": "正面 9 层（外环→内五芒星）完成后再刻背面 AGLA 五重十字",
                    "manuscript_dictation_order": "按 1582-03-10（BL Sloane MS 3188 fol. 10a）历史接收时序先刻背面 AGLA，再接 1582-03-19..21 正面各层",
                },
            }
            if heptarchia_court and heptarchia_court.get("sigil_artifact_id"):
                recommended_stroke_ir_calls.append({
                    "tradition": "dee_enochian_1580s",
                    "tool": "compile_ritual_stroke_program",
                    "arguments": {
                        "tradition": "dee_enochian_1580s",
                        "entity_id": heptarchia_court["sigil_artifact_id"],
                    },
                    "render_tool": "render_ritual_ductus_svg",
                })
            recommended_stroke_ir_calls.append({
                "tradition": "dee_enochian_1580s",
                "tool": "compile_ritual_stroke_program",
                "arguments": {
                    "tradition": "dee_enochian_1580s",
                    "entity_id": "enochian:sigillum_dei",
                    "order_mode": "physical_fabrication_order",
                },
                "render_tool": "render_ritual_ductus_svg",
            })

        # ------------------------------------------------------------------
        # 5. Old Norse Runic (Zoëga Closed Lexicon + 3 Rune Poems + 150 Rundata Inscriptions)
        # ------------------------------------------------------------------
        if "old_norse_runic" in want_traditions:
            lemmas_found: list[dict[str, Any]] = []
            seen_lemmas: set[str] = set()
            for kw in norm_keywords + intent_keywords:
                fts_q = _sanitize_fts5_term(kw)
                if not fts_q:
                    continue
                try:
                    rows = conn.execute(
                        "SELECT l.lemma, l.pos, l.raw_definition_text, l.witness_id "
                        "FROM old_norse_fts f JOIN old_norse_lexicon l ON f.rowid = l.lemma_id "
                        "WHERE old_norse_fts MATCH ? LIMIT 4",
                        (fts_q,),
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = []
                for lr in rows:
                    if lr[0] not in seen_lemmas:
                        seen_lemmas.add(lr[0])
                        lemmas_found.append({
                            "lemma": lr[0],
                            "pos": lr[1],
                            "definition": lr[2],
                            "witness_id": lr[3],
                        })
            if not lemmas_found:
                # Deterministic closed-lexicon fallback lookup for "sigr" / "friðr" if present
                for fallback_w in ("sigr", "friðr"):
                    row = conn.execute(
                        "SELECT lemma, pos, raw_definition_text, witness_id FROM old_norse_lexicon WHERE lemma_lower = ? LIMIT 1",
                        (fallback_w,),
                    ).fetchone()
                    if row and row[0] not in seen_lemmas:
                        seen_lemmas.add(row[0])
                        lemmas_found.append({"lemma": row[0], "pos": row[1], "definition": row[2], "witness_id": row[3]})

            verified_top = lemmas_found[:4]
            rune_text = " ".join(transliterate_old_norse(x["lemma"], "younger_long_branch")[0] for x in verified_top)
            runic_ctx = collect_runic_semantic_context(sqlite_path, verified_top, rune_text) if verified_top else {}
            tradition_plans["old_norse_runic"] = {
                "tradition_id": "old_norse_runic",
                "certification_tier": certifications.get("old_norse_runic", {}).get("certification_tier"),
                "verified_zoega_lemmas": verified_top,
                "younger_long_branch_preview": rune_text,
                "havamal_144_carving_stages": ["ráða", "rísta", "fá", "freista"],
                "historical_rune_poems_and_inscriptions": runic_ctx,
                "honesty_guard": "严格限定 Hávamál 144 前四刻符动词（ráða/rísta/fá/freista），不混入祭祀动词，不引入现代逆位卢恩伪语义。",
            }
            if verified_top:
                recommended_stroke_ir_calls.append({
                    "tradition": "old_norse_runic",
                    "tool": "compile_ritual_stroke_program",
                    "arguments": {
                        "tradition": "old_norse_runic",
                        "verified_lemmas": [x["lemma"] for x in verified_top[:2]],
                        "futhark_variant": "younger_long_branch",
                        "render_mode": "historical_ligature",
                    },
                    "render_tool": "render_ritual_ductus_svg",
                })
    finally:
        conn.close()

    election_eval = None
    if lat_val is not None and lon_val is not None:
        from datetime import datetime, timezone
        dt_utc = datetime.fromisoformat(utc_iso.replace("Z", "+00:00")) if utc_iso else datetime.now(timezone.utc)
        election_eval = evaluate_election(
            sqlite_path, inferred_planet, lat_val, lon_val, dt_utc, forbid_malefic_houses=forbid_malefic_houses
        )

    return {
        "compiler_version": "v4.0.2",
        "inferred_planet": inferred_planet,
        "raw_intent_keywords": intent_keywords,
        "normalized_english_keywords": norm_keywords,
        "preferred_tradition": preferred_tradition,
        "entity_role_preference": entity_role_preference,
        "tradition_certifications": {k: v["certification_tier"] for k, v in certifications.items()},
        "tradition_plans": tradition_plans,
        "recommended_stroke_ir_calls": recommended_stroke_ir_calls,
        "election_evaluation": election_eval,
    }


def run_self_test(sqlite_path: Path) -> None:
    # 1. Parameter guards
    for bad_kw in ([], [""], "marriage"):
        try:
            compile_canonical_semantic_plan(sqlite_path, bad_kw)  # type: ignore[arg-type]
            raise AssertionError(f"Expected ValueError for {bad_kw!r}")
        except ValueError:
            pass
    try:
        compile_canonical_semantic_plan(sqlite_path, ["marriage"], entity_role_preference="angel")
        raise AssertionError("Expected ValueError for invalid entity_role_preference")
    except ValueError:
        pass
    try:
        compile_canonical_semantic_plan(sqlite_path, ["marriage"], latitude=True, longitude=139.0)  # type: ignore[arg-type]
        raise AssertionError("Expected ValueError for bool latitude")
    except ValueError:
        pass

    # 2. Marriage veto test (Mansion #1 Alnath & #3 Athoraia MUST be vetoed)
    plan_m = compile_canonical_semantic_plan(sqlite_path, ["marriage"], entity_role_preference="intelligence")
    pic = plan_m["tradition_plans"]["picatrix_latin_ms"]
    vetoed_idx = {m["mansion_index"] for m in pic["vetoed_mansions"]}
    fav_idx = {m["mansion_index"] for m in pic["favorable_mansions"]}
    assert {1, 3}.issubset(vetoed_idx), f"Expected mansions 1 & 3 vetoed, got {vetoed_idx}"
    assert not ({1, 3} & fav_idx), f"Vetoed mansions leaked into favorable_mansions: {fav_idx}"

    # 3. Agrippa role separation
    agr = plan_m["tradition_plans"]["agrippa_1533"]
    assert len(agr["intelligences"]) >= 1 and len(agr["spirits"]) >= 1
    assert all(e["role"] == "intelligence" for e in agr["recommended_entities"])

    # 4. Old Norse honesty (no blóta/sóa)
    norse_blob = json.dumps(plan_m["tradition_plans"]["old_norse_runic"], ensure_ascii=False).lower()
    assert "blóta" not in norse_blob and "sóa" not in norse_blob

    # 5. Behenian isolation note
    for star in pic["behenian_stars"]:
        assert "De Quindecim Stellis" in star["tradition_note"]

    print(
        f"[PASS] semantic_compiler.py self-test passed "
        f"(vetoed_mansions={sorted(vetoed_idx)}, traditions={len(plan_m['tradition_plans'])}, "
        f"recommended_ir_calls={len(plan_m['recommended_stroke_ir_calls'])})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Hermetic Canon Cross-Tradition Semantic Compiler (v4.0.2)")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--intent", nargs="+", default=None)
    parser.add_argument("--tradition", default="auto")
    parser.add_argument("--planet", default=None)
    parser.add_argument("--role-pref", default="auto", choices=list(VALID_ROLE_PREFS))
    args = parser.parse_args()
    if args.self_test:
        run_self_test(args.sqlite)
        return
    if not args.intent:
        parser.error("请提供 --intent 关键词或使用 --self-test")
    plan = compile_canonical_semantic_plan(
        args.sqlite,
        args.intent,
        preferred_tradition=args.tradition,
        target_planet=args.planet,
        entity_role_preference=args.role_pref,
    )
    print(json.dumps(plan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
