"""Hermetic Canon Unified Anti-Hallucination MCP Server (v4.0.3 / 1.0.3): 25 Tools + 4 Resources + 1 Prompt."""
import datetime as dt, hashlib, json, math, os, re, sqlite3, sys
from pathlib import Path
from typing import Any, Literal, Optional

try:
    from pydantic import StrictBool, StrictFloat, StrictInt
    StrictNum = StrictFloat | StrictInt
except ImportError:
    StrictBool = bool  # type: ignore[misc,assignment]
    StrictInt = int    # type: ignore[misc,assignment]
    StrictNum = float | int  # type: ignore[misc,assignment]

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()
CANON_DB_PATH = Path(os.getenv("HERMETIC_CANON_DB", str(_DEFAULT_BASE_DIR / "dist" / "canon.sqlite"))).resolve()
OUTPUT_SVG_DIR = Path(os.getenv("HERMETIC_SVG_OUT", str(_DEFAULT_BASE_DIR / "dist" / "mcp_outputs"))).resolve()
VALID_WATCHTOWER_TRACES = {"king", "seniors", "king_and_seniors", "all", "subquadrant:TL", "subquadrant:TR", "subquadrant:BL", "subquadrant:BR"}
INTENT_PLANET_HINTS = {
    "saturn": ["protect", "shield", "boundary", "discipline", "defense", "防护", "保护", "边界", "稳固", "镇宅", "纪律"],
    "jupiter": ["wealth", "gain", "prosperity", "honor", "trade", "luck", "财富", "招财", "荣耀", "机遇", "事业", "贸易"],
    "mars": ["courage", "victory", "war", "strength", "will", "enemy", "勇气", "胜利", "力量", "破障", "意志"],
    "sun": ["clarity", "health", "light", "radiance", "success", "光明", "健康", "清晰", "权威", "生命力"],
    "venus": ["love", "harmony", "peace", "friendship", "art", "beauty", "marriage", "爱", "和合", "婚姻", "安宁", "友谊", "美"],
    "mercury": ["wisdom", "learning", "study", "code", "travel", "journey", "智慧", "学习", "思考", "旅行", "沟通"],
    "moon": ["dream", "intuition", "sleep", "healing", "calm", "voyage", "梦", "直觉", "疗愈", "平静", "航海"],
}
SERVER_INSTRUCTIONS = "Hermetic Canon MCP v4.0.3 (1.0.3)：严守单体系隔离、零心算、只读数据库、跨体系原典语义编译、全链路文献溯源、逐笔仪轨动画与制造级矢量导出。"

from mcp_server.electional_engine import evaluate_election, normalize_purpose_keywords, search_next_windows
from mcp_server.agrippa_kamea_renderer import render_agrippa_kamea
from mcp_server.old_norse_runic_renderer import verify_and_render_runes, compile_runic_stroke_program
from mcp_server.agrippa_kamea_renderer import compile_agrippa_stroke_program
from mcp_server.semantic_compiler import compile_canonical_semantic_plan
from mcp_server.engines import (
    render_solomon_pentacle as sol_render,
    extract_watchtower_hierarchy as enoch_extract,
    render_watchtower_svg as enoch_wt_render,
    solve_and_audit_governors as enoch_gov_solve,
    render_great_table_25x27_svg as enoch_gt_render,
    render_sigillum_dei_svg as enoch_sda_render,
    build_hebrew_gematria as heb_gem,
)

def _load_export_fabrication():
    """Lazy-load fabrication engine so core MCP server runs without optional [fabrication] deps."""
    try:
        from mcp_server.engines import export_fabrication as _fab_mod
        return _fab_mod
    except ImportError as exc:
        raise RuntimeError(
            "制造导出功能需要可选依赖 [fabrication]（ezdxf / reportlab / fonttools / uharfbuzz）。"
            "请运行 `pip install '.[fabrication]'` 后重试。"
        ) from exc

def _check_finite_float(name: str, val: Any, allow_none: bool = False) -> float | None:
    if val is None:
        if allow_none:
            return None
        raise ValueError(f"{name} 不能为空")
    if isinstance(val, bool):
        raise ValueError(f"{name} 禁止传入布尔值: {val!r}")
    if not isinstance(val, (int, float)) or not math.isfinite(float(val)):
        raise ValueError(f"{name} 必须为有限数值（禁止 NaN / Inf）: {val!r}")
    return float(val)

def _check_strict_int(name: str, val: Any, lo: int | None = None, hi: int | None = None, allow_none: bool = False) -> int | None:
    if val is None:
        if allow_none:
            return None
        raise ValueError(f"{name} 不能为空")
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{name} 必须为整数（禁止 bool）: {val!r}")
    if lo is not None and val < lo:
        raise ValueError(f"{name} 越界（最小 {lo}）: {val!r}")
    if hi is not None and val > hi:
        raise ValueError(f"{name} 越界（最大 {hi}）: {val!r}")
    return int(val)

def _ro_conn() -> sqlite3.Connection:
    if not CANON_DB_PATH.exists(): raise FileNotFoundError(f"未找到只读规则库 {CANON_DB_PATH}")
    return sqlite3.connect(f"file:{CANON_DB_PATH}?mode=ro", uri=True)

def _parse_utc(utc_iso: str | None) -> dt.datetime:
    if utc_iso is None:
        return dt.datetime.now(dt.timezone.utc)
    if not isinstance(utc_iso, str) or not utc_iso.strip():
        raise ValueError(f"utc_iso 不能为空字符串（如需使用当前 UTC 时间请传 None）: {utc_iso!r}")
    parsed = dt.datetime.fromisoformat(utc_iso.strip().replace("Z", "+00:00"))
    return parsed.replace(tzinfo=dt.timezone.utc) if parsed.tzinfo is None else parsed.astimezone(dt.timezone.utc)

def _sanitize_fts5_query(raw: str) -> str:
    tokens = re.findall(r"[^\W_]+", raw, flags=re.UNICODE)
    if not tokens: raise ValueError(f"无效的检索词: {raw!r}")
    return " OR ".join(f'"{t}"' for t in tokens)

def _svg_fingerprint(svg_path: Path) -> str: return hashlib.sha256(svg_path.read_bytes()).hexdigest()[:16]

def _infer_planet_from_keywords(keywords: list[str]) -> str:
    scores, joined = {p: 0 for p in INTENT_PLANET_HINTS}, " ".join(keywords).lower()
    for planet, hints in INTENT_PLANET_HINTS.items():
        for h in hints:
            if h in joined: scores[planet] += 1
    best_p, best_s = max(scores.items(), key=lambda kv: kv[1])
    return best_p if best_s > 0 else "sun"

def _fetch_certifications(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tradition_certifications'").fetchone(): return []
    return [{"tradition_id": r[0], "certification_tier": r[1], "record_summary": r[2], "blocking_reasons": json.loads(r[3]), "evaluated_at_utc": r[4]} for r in conn.execute("SELECT tradition_id, certification_tier, record_summary, blocking_reasons_json, evaluated_at_utc FROM tradition_certifications ORDER BY tradition_id").fetchall()]

def get_canon_inventory() -> dict[str, Any]:
    """Return read-only canon database inventory, witness metadata, and 5-tradition certification tiers."""
    conn = _ro_conn()
    try:
        meta = dict(conn.execute("SELECT meta_key, meta_value FROM build_metadata").fetchall())
        traditions = [{"tradition_id": r[0], "name": r[1], "era": r[2], "languages": r[3]} for r in conn.execute("SELECT tradition_id, display_name, historical_era, primary_language FROM traditions").fetchall()]
        witnesses = [{"witness_id": r[0], "title": r[1], "license": r[2], "identifier": r[3]} for r in conn.execute("SELECT witness_id, work_title, license, identifier FROM witnesses").fetchall()]
        certs = _fetch_certifications(conn)
        smoke_warnings = [f"{k} = {v}" for k, v in meta.items() if "smoke" in str(v).lower()] + [f"tradition:{c['tradition_id']} = smoke_fixture" for c in certs if c["certification_tier"] == "smoke_fixture"]
        return {"canon_db_path": str(CANON_DB_PATH), "read_only_enforced": True, "build_metadata": meta, "tradition_certifications": certs, "smoke_fixture_warnings": list(dict.fromkeys(smoke_warnings)), "traditions": traditions, "witnesses": witnesses}
    finally:
        conn.close()

def evaluate_classical_election(target_planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"], latitude: StrictNum, longitude: StrictNum, utc_iso: str | None = None, purpose_keyword: str | None = None, purpose_keywords: list[str] | None = None, forbid_malefic_houses: StrictBool = False) -> dict[str, Any]:
    """Evaluate classical planetary electional dignity, planetary hour, lunar mansion, and house placement."""
    latitude = _check_finite_float("latitude", latitude)
    longitude = _check_finite_float("longitude", longitude)
    return evaluate_election(CANON_DB_PATH, target_planet, latitude, longitude, _parse_utc(utc_iso), purpose_keyword=purpose_keyword, purpose_keywords=purpose_keywords, forbid_malefic_houses=forbid_malefic_houses)

def find_next_electional_windows(target_planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"], latitude: StrictNum, longitude: StrictNum, start_utc_iso: str | None = None, horizon_days: StrictInt = 14, require_planetary_day: StrictBool = False, max_results: StrictInt = 5, purpose_keyword: str | None = None, purpose_keywords: list[str] | None = None, forbid_malefic_houses: StrictBool = False) -> dict[str, Any]:
    """Search upcoming classical electional windows for a target planet within a bounded day horizon."""
    latitude = _check_finite_float("latitude", latitude)
    longitude = _check_finite_float("longitude", longitude)
    horizon_days = _check_strict_int("horizon_days", horizon_days, lo=1, hi=366)
    max_results = _check_strict_int("max_results", max_results, lo=1, hi=50)
    windows = search_next_windows(CANON_DB_PATH, target_planet, latitude, longitude, _parse_utc(start_utc_iso), horizon_days, require_planetary_day, max_results, purpose_keyword=purpose_keyword, purpose_keywords=purpose_keywords, forbid_malefic_houses=forbid_malefic_houses)
    return {"target_planet": target_planet, "require_planetary_day": require_planetary_day, "forbid_malefic_houses": forbid_malefic_houses, "horizon_days": horizon_days, "matched_windows_count": len(windows), "windows": windows}

def search_lunar_mansions(mansion_index: StrictInt | None = None, purpose_keyword: str | None = None) -> dict[str, Any]:
    """Search the 28 Picatrix Lunar Mansions by index (1..28) or classical purpose keyword."""
    mansion_index = _check_strict_int("mansion_index", mansion_index, allow_none=True)
    if mansion_index is not None and not (1 <= mansion_index <= 28):
        raise ValueError(f"月宿编号越界（有效范围 1..28）: {mansion_index}")
    conn = _ro_conn()
    try:
        rows = conn.execute("SELECT entity_id, mansion_index, arabic_name_translit, latin_name, start_deg, end_deg, primary_purposes_json, prohibited_purposes_json, manuscript_folio, talismanic_image_json, suffumigation_json, correspondences_json, variants_json, witness_id, locator FROM lunar_mansions ORDER BY mansion_index ASC").fetchall()
    finally:
        conn.close()
    norm_kws = normalize_purpose_keywords(purpose_keyword) if purpose_keyword else []
    mansions = []
    for r in rows:
        if mansion_index is not None and r[1] != mansion_index: continue
        prim, proh = json.loads(r[6]), json.loads(r[7])
        if norm_kws and not any(any(kw in p.lower() for p in prim) for kw in norm_kws): continue
        mansions.append({"entity_id": r[0], "mansion_index": r[1], "arabic_name": r[2], "latin_name": r[3], "bounds_deg": [r[4], r[5]], "primary_purposes": prim, "prohibited_purposes": proh, "manuscript_folio": r[8], "talismanic_image": json.loads(r[9]), "suffumigation": json.loads(r[10]), "correspondences": json.loads(r[11]), "variants": json.loads(r[12]), "witness_id": r[13], "locator": r[14]})
    return {"tradition_id": "picatrix_latin_ms", "normalized_keywords": norm_kws, "count": len(mansions), "mansions": mansions}

def lookup_agrippa_kamea(planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"]) -> dict[str, Any]:
    """Look up Agrippa 1533 planetary magic square (Kamea), correspondences, and canonical Hebrew divine/spirit names."""
    conn = _ro_conn()
    try:
        row = conn.execute("SELECT entity_id, grid_order, magic_constant, sum_total, matrix_json, correspondences_json, witness_id, locator FROM agrippa_kameas WHERE planet = ?", (planet,)).fetchone()
        if not row: raise ValueError(f"未找到 {planet} 幻方")
        names = [{"role": r[0], "transliteration": r[1], "hebrew_consonants": r[2], "gematria_mode": r[3], "gematria_value": r[4], "kamea_path_numbers": json.loads(r[5]), "locator": r[6]} for r in conn.execute("SELECT role, transliteration, hebrew_consonants, gematria_mode, gematria_value, path_numbers_json, locator FROM agrippa_canonical_names WHERE entity_id = ?", (row[0],)).fetchall()]
        return {"entity_id": row[0], "tradition_id": "agrippa_1533", "planet": planet, "order": row[1], "magic_constant": row[2], "sum_total": row[3], "matrix": json.loads(row[4]), "correspondences": json.loads(row[5]), "canonical_names": names, "witness_id": row[6], "locator": row[7]}
    finally:
        conn.close()

def render_agrippa_kamea_svg(planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"], canonical_name_or_hebrew: str, allow_custom_hebrew: StrictBool = False, gematria_mode: Literal["standard", "gadol"] = "standard", latitude: StrictNum | None = None, longitude: StrictNum | None = None, utc_iso: str | None = None, outline_text: StrictBool = False, sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet"] = "hermetic_kamea_path", emit_stroke_ir: StrictBool = False) -> dict[str, Any]:
    """Render deterministic Agrippa 1533 planetary Kamea sigil SVG with optional text outlining and Ritual Stroke IR."""
    latitude = _check_finite_float("latitude", latitude, allow_none=True)
    longitude = _check_finite_float("longitude", longitude, allow_none=True)
    if not isinstance(emit_stroke_ir, bool):
        raise ValueError("emit_stroke_ir 必须为布尔值")
    ev = evaluate_election(CANON_DB_PATH, planet, latitude, longitude, _parse_utc(utc_iso)) if (latitude is not None and longitude is not None) else None
    res = render_agrippa_kamea(CANON_DB_PATH, planet, canonical_name_or_hebrew, OUTPUT_SVG_DIR, allow_custom_hebrew, gematria_mode=gematria_mode, election_audit=ev, outline_text=outline_text, filename_suffix="_outlined" if outline_text else "", sigil_style=sigil_style, emit_stroke_ir=emit_stroke_ir)
    res["svg_sha256_prefix"] = _svg_fingerprint(Path(res["svg_path"])); return res

def search_solomon_pentacles(planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None, keyword: str | None = None) -> dict[str, Any]:
    """Search the 44 Key of Solomon (Mathers 1889) planetary pentacles by planet or keyword."""
    conn = _ro_conn()
    try:
        sql, params = "SELECT entity_id, planet, pentacle_number, mathers_plate, mathers_figure, traditional_purpose, geometry_archetype, inner_geometry_fidelity, locator, plate_verification_json FROM solomon_pentacles WHERE 1=1", []
        if planet: sql += " AND planet = ?"; params.append(planet)
        if keyword: sql += " AND (traditional_purpose LIKE ? OR orthography_note LIKE ?)"; params.extend([f"%{keyword}%", f"%{keyword}%"])
        sql += " ORDER BY mathers_figure ASC"
        items = [{"entity_id": r[0], "planet": r[1], "pentacle_number": r[2], "plate": r[3], "figure": r[4], "purpose": r[5], "geometry_archetype": r[6], "inner_geometry_fidelity": r[7], "locator": r[8], "plate_verification": json.loads(r[9]) if r[9] else {}} for r in conn.execute(sql, params).fetchall()]
        return {"tradition_id": "solomon_clavicula_1889", "count": len(items), "pentacles": items}
    finally:
        conn.close()

def render_solomon_pentacle_svg(entity_id: str, latitude: StrictNum | None = None, longitude: StrictNum | None = None, utc_iso: str | None = None, outline_text: StrictBool = False, emit_stroke_ir: StrictBool = False) -> dict[str, Any]:
    """Render an exact-plate Key of Solomon pentacle SVG with optional WLC text outlining and Ritual Stroke IR."""
    latitude = _check_finite_float("latitude", latitude, allow_none=True)
    longitude = _check_finite_float("longitude", longitude, allow_none=True)
    if not isinstance(outline_text, bool) or not isinstance(emit_stroke_ir, bool):
        raise ValueError("outline_text / emit_stroke_ir 必须为布尔值")
    conn = _ro_conn()
    try: data = sol_render.fetch_pentacle_with_verses(conn, entity_id)
    finally: conn.close()
    if latitude is not None and longitude is not None: data["election_audit"] = evaluate_election(CANON_DB_PATH, data["planet"], latitude, longitude, _parse_utc(utc_iso))
    svg_path, audit_path = sol_render.render_pentacle_svg(data, OUTPUT_SVG_DIR, outline_text=outline_text, filename_suffix="_outlined" if outline_text else "", emit_stroke_ir=emit_stroke_ir)
    res: dict[str, Any] = {"entity_id": entity_id, "planet": data["planet"], "inner_geometry_fidelity": data.get("inner_geometry_fidelity"), "plate_verification": data.get("plate_verification", {}), "resolved_outer_hebrew": data["resolved_outer_text"], "text_mode": "outlined" if outline_text else "text", "svg_path": str(svg_path), "audit_path": str(audit_path), "svg_sha256_prefix": _svg_fingerprint(svg_path), "election_verdict": data.get("election_audit", {}).get("verdict")}
    if emit_stroke_ir:
        res["strokes_ir_path"] = str(svg_path.with_suffix(".strokes.json"))
    return res

def query_and_render_enochian(mode: Literal["watchtower", "diff_recensions", "great_table_governors", "sigillum_dei_aemeth"], recension: Literal["1584_original", "1587_raphael_recensed"] = "1587_raphael_recensed", tower: Literal["air", "water", "earth", "fire"] = "air", trace_mode: str = "king_and_seniors", use_canonical_21: StrictBool = False, aethyr: str | None = None, governor: str | None = None, all_tiling: StrictBool = False, allow_empty_traces: StrictBool = False, trace_god_names: StrictBool = False, seal_only: StrictBool = False, theme: Literal["wax_parchment", "monochrome_engraving"] = "wax_parchment", upright_bottom: StrictBool = False, outline_text: StrictBool = False, ornament_crosses: StrictBool = True, edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text", with_manuscript_header: StrictBool = False, render_reverse_agla: StrictBool = False, emit_stroke_ir: StrictBool = False, order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order") -> dict[str, Any]:
    """Query and render John Dee Enochian Watchtowers, Great Table governors, recension diffs, or Sigillum Dei Aemeth."""
    if mode not in ("watchtower", "diff_recensions", "great_table_governors", "sigillum_dei_aemeth"):
        raise ValueError(f"非法 mode={mode!r}（仅支持 watchtower / diff_recensions / great_table_governors / sigillum_dei_aemeth）")
    if recension not in ("1584_original", "1587_raphael_recensed"):
        raise ValueError(f"非法 recension={recension!r}（仅支持 1584_original / 1587_raphael_recensed）")
    if tower not in ("air", "water", "earth", "fire"):
        raise ValueError(f"非法 tower={tower!r}（仅支持 air / water / earth / fire）")
    if not isinstance(emit_stroke_ir, bool):
        raise ValueError("emit_stroke_ir 必须为布尔值")
    if order_mode not in ("physical_fabrication_order", "manuscript_dictation_order"):
        raise ValueError(f"非法 order_mode={order_mode!r}")
    if mode != "sigillum_dei_aemeth" and (outline_text or not ornament_crosses or edition_variant != "sloane_3188_text" or with_manuscript_header or render_reverse_agla or emit_stroke_ir or order_mode != "physical_fabrication_order"):
        raise ValueError(f"query_and_render_enochian 仅在 mode='sigillum_dei_aemeth' 时支持真神之印专属渲染参数，当前 mode={mode!r}")
    if render_reverse_agla and (trace_god_names or with_manuscript_header):
        raise ValueError("render_reverse_agla=True 与 trace_god_names=True / with_manuscript_header=True 互斥")
    OUTPUT_SVG_DIR.mkdir(parents=True, exist_ok=True)
    if mode == "diff_recensions":
        diffs = enoch_extract.diff_recensions(CANON_DB_PATH, tower); return {"mode": mode, "tower": tower, "diff_count": len(diffs), "diffs": diffs}
    if mode == "watchtower":
        if trace_mode not in VALID_WATCHTOWER_TRACES: raise ValueError(f"非法 trace_mode={trace_mode!r}")
        grid, u_row, patched, status = enoch_extract.load_watchtower_from_sqlite(CANON_DB_PATH, tower, recension, use_canonical_21)
        hierarchy = enoch_extract.extract_hierarchy_from_grid(grid, u_row, tower, recension, patched, status, enoch_extract.fetch_watchtower_provenance(CANON_DB_PATH, tower, recension))
        stem = f"watchtower_{tower}_{recension}_{trace_mode.replace(':', '_')}"
        svg_p, aud_p = OUTPUT_SVG_DIR / f"{stem}.svg", OUTPUT_SVG_DIR / f"{stem}.audit.json"
        svg_p.write_text(enoch_wt_render.build_watchtower_svg(grid, hierarchy, patched, trace_mode), encoding="utf-8", newline="\n")
        aud_p.write_text(json.dumps(hierarchy, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        return {"mode": mode, "recension": recension, "tower": tower, "data_status": status, "witness_id": hierarchy["witness_id"], "witness_ids": hierarchy["witness_ids"], "king": hierarchy["king"]["name"], "seniors": [s["name"] for s in hierarchy["seniors"]], "svg_path": str(svg_p), "audit_path": str(aud_p), "svg_sha256_prefix": _svg_fingerprint(svg_p)}
    if mode == "great_table_governors":
        conn = _ro_conn()
        try:
            valid_aethyrs = {r[0] for r in conn.execute("SELECT name FROM enochian_aethyrs").fetchall()}
            gov_rows = conn.execute("SELECT g.name, g.table_spelling_variant, g.coords_provenance, a.name FROM enochian_governors g JOIN enochian_aethyrs a ON g.aethyr_number = a.aethyr_number").fetchall()
        finally:
            conn.close()
        gov_lookup = {}
        for g_name, g_var, g_prov, a_name in gov_rows:
            rec_info = {"manuscript_name": g_name, "table_spelling_variant": g_var, "coords_provenance": g_prov, "aethyr_name": a_name}
            gov_lookup[g_name.upper()] = rec_info
            if g_var:
                gov_lookup[g_var.upper()] = rec_info
        aethyr_up = aethyr.strip().upper() if aethyr else None
        gov_up = governor.strip().upper() if governor else None
        if aethyr_up and aethyr_up not in valid_aethyrs: raise ValueError(f"未知以太界 '{aethyr}'")
        resolved_gov = None
        if gov_up:
            if gov_up not in gov_lookup: raise ValueError(f"未知总督名 '{governor}'")
            resolved_gov = gov_lookup[gov_up]
            if aethyr_up and resolved_gov["aethyr_name"] != aethyr_up:
                raise ValueError(f"以诺层级冲突：'{resolved_gov['manuscript_name']}'（查询 '{gov_up}'）属于 '{resolved_gov['aethyr_name']}'")
        towers, union_str, gt_status = enoch_gov_solve.load_great_table_state(CANON_DB_PATH, recension)
        grid25, dom25 = enoch_gt_render.assemble_25x27_matrix(towers, union_str, recension)
        traces, patched_g = enoch_gt_render.fetch_governor_traces_from_sqlite(CANON_DB_PATH, recension, aethyr_up, resolved_gov["manuscript_name"] if resolved_gov else None)
        if not traces and not allow_empty_traces: raise ValueError(f"命中 0 条已求解总督路径 (aethyr={aethyr}, governor={governor})")
        label = (resolved_gov["manuscript_name"] if resolved_gov else None) or aethyr_up or ("all_tiling" if all_tiling else "all_solved")
        stem = f"great_table_25x27_{recension}_{label.lower()}"
        svg_p, aud_p = OUTPUT_SVG_DIR / f"{stem}.svg", OUTPUT_SVG_DIR / f"{stem}.audit.json"
        svg_p.write_text(enoch_gt_render.render_25x27_svg(grid25, dom25, recension, f"Filter: {label.upper()}", traces, patched_g, gt_status, all_tiling), encoding="utf-8", newline="\n")
        audit = enoch_gt_render.build_great_table_audit(CANON_DB_PATH, recension, gt_status, traces, patched_g, aethyr_up, resolved_gov["manuscript_name"] if resolved_gov else None)
        aud_p.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        res = {
            "mode": mode, "recension": recension, "data_status": gt_status,
            "witness_id": audit["witness_id"], "witness_ids": audit["witness_ids"],
            "matched_governors": [t["name"] for t in traces],
            "governor_details": [{"manuscript_name": t["manuscript_name"], "table_spelling_variant": t["table_spelling_variant"], "coords_provenance": t["coords_provenance"], "aethyr_name": t["aethyr_name"]} for t in traces],
            "svg_path": str(svg_p), "audit_path": str(aud_p), "svg_sha256_prefix": _svg_fingerprint(svg_p),
        }
        if resolved_gov:
            res["manuscript_name"] = resolved_gov["manuscript_name"]
            res["table_spelling_variant"] = resolved_gov["table_spelling_variant"]
            res["coords_provenance"] = resolved_gov["coords_provenance"]
        return res
    sda = enoch_sda_render.load_sigillum_from_sqlite(CANON_DB_PATH)
    if render_reverse_agla:
        svg_text, report = enoch_sda_render.render_sigillum_reverse_svg(sda, theme_name=theme, outline_text=outline_text)
        stem = f"sigillum_dei_aemeth_{theme}_reverse_agla{'_outlined' if outline_text else ''}"
        svg_p, aud_p = OUTPUT_SVG_DIR / f"{stem}.svg", OUTPUT_SVG_DIR / f"{stem}.audit.json"
        svg_p.write_text(svg_text, encoding="utf-8", newline="\n"); aud_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        res_rev: dict[str, Any] = {"mode": mode, "side": "reverse", "data_status": sda["data_status"], "theme": theme, "text_mode": report["text_mode"], "witness_id": report["witness_id"], "quadrant_letters": report["quadrant_letters"], "svg_path": str(svg_p), "audit_path": str(aud_p), "svg_sha256_prefix": _svg_fingerprint(svg_p)}
        if emit_stroke_ir:
            prog = enoch_sda_render.compile_sigillum_stroke_program(CANON_DB_PATH, order_mode=order_mode, edition_variant=edition_variant, ornament_crosses=ornament_crosses, include_reverse_agla=True)
            ir_p = OUTPUT_SVG_DIR / f"{stem}_{order_mode}.strokes.json"
            ir_p.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            res_rev["strokes_ir_path"] = str(ir_p)
            res_rev["order_mode"] = order_mode
            res_rev["stroke_count"] = sum(len(u["strokes"]) for p in prog["phases"] for u in p["units"])
        return res_rev
    svg_text, report = enoch_sda_render.render_sigillum_svg(
        sda, theme, not seal_only, trace_god_names, upright_bottom, outline_text=outline_text,
        ornament_crosses=ornament_crosses, edition_variant=edition_variant, with_manuscript_header=with_manuscript_header,
    )
    stem = (
        f"sigillum_dei_aemeth_{theme}{'_seal' if seal_only else '_annotated'}"
        f"{'_traced' if trace_god_names else ''}"
        f"{'_fol30r' if edition_variant == 'sloane_3188_fol30r' else ''}"
        f"{'_no_ornaments' if not ornament_crosses else ''}"
        f"{'_header' if with_manuscript_header else ''}"
        f"{'_outlined' if outline_text else ''}"
    )
    svg_p, aud_p = OUTPUT_SVG_DIR / f"{stem}.svg", OUTPUT_SVG_DIR / f"{stem}.audit.json"
    svg_p.write_text(svg_text, encoding="utf-8", newline="\n"); aud_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    res_obv: dict[str, Any] = {"mode": mode, "side": "obverse", "edition_variant": edition_variant, "ornament_crosses": ornament_crosses, "with_manuscript_header": with_manuscript_header, "data_status": sda["data_status"], "theme": theme, "text_mode": report["text_mode"], "witness_id": report["witness_id"], "derived_god_names": [x["raw_derived"] for x in report["verified_automaton_traces"]], "svg_path": str(svg_p), "audit_path": str(aud_p), "svg_sha256_prefix": _svg_fingerprint(svg_p)}
    if emit_stroke_ir:
        prog = enoch_sda_render.compile_sigillum_stroke_program(CANON_DB_PATH, order_mode=order_mode, edition_variant=edition_variant, ornament_crosses=ornament_crosses, include_reverse_agla=True)
        ir_p = OUTPUT_SVG_DIR / f"{stem}_{order_mode}.strokes.json"
        ir_p.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        res_obv["strokes_ir_path"] = str(ir_p)
        res_obv["order_mode"] = order_mode
        res_obv["stroke_count"] = sum(len(u["strokes"]) for p in prog["phases"] for u in p["units"])
    return res_obv

def verify_old_norse_lexicon(query: str, search_by: Literal["exact_lemma", "english_meaning_fts"] = "english_meaning_fts", limit: StrictInt = 10) -> dict[str, Any]:
    """Verify Old Norse lemmas or search English glosses against the closed-set Zoëga 1910 lexicon."""
    limit = _check_strict_int("limit", limit, lo=1, hi=200)
    conn = _ro_conn()
    try:
        if search_by == "exact_lemma":
            cleaned = query.strip().lower()
            if not cleaned: raise ValueError("词元查询不能为空。")
            rows = conn.execute("SELECT lemma, pos, raw_definition_text, witness_id FROM old_norse_lexicon WHERE lemma_lower = ? LIMIT ?", (cleaned, limit)).fetchall()
        else:
            rows = conn.execute("SELECT l.lemma, l.pos, l.raw_definition_text, l.witness_id FROM old_norse_fts f JOIN old_norse_lexicon l ON f.rowid = l.lemma_id WHERE old_norse_fts MATCH ? LIMIT ?", (_sanitize_fts5_query(query), limit)).fetchall()
        return {"tradition_id": "old_norse_runic", "query": query, "verified_count": len(rows), "matches": [{"lemma": r[0], "pos": r[1], "definition": r[2], "witness_id": r[3]} for r in rows]}
    finally:
        conn.close()

def render_old_norse_runic_svg(verified_lemmas: list[str], futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark"] = "younger_long_branch", outline_text: StrictBool = False, writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr", twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut", preserve_repeats: StrictBool = False, emit_stroke_ir: StrictBool = False) -> dict[str, Any]:
    """Transliterate Zoëga-verified Old Norse lemmas and render deterministic Runic inscription SVG + optional Stroke IR."""
    if not isinstance(preserve_repeats, bool) or not isinstance(emit_stroke_ir, bool):
        raise ValueError("preserve_repeats / emit_stroke_ir 必须为布尔值")
    res = verify_and_render_runes(CANON_DB_PATH, verified_lemmas, OUTPUT_SVG_DIR, futhark_variant, outline_text=outline_text, filename_suffix="_outlined" if outline_text else "", writing_direction=writing_direction, twig_ductus_mode=twig_ductus_mode, preserve_repeats=preserve_repeats, emit_stroke_ir=emit_stroke_ir)
    res["svg_sha256_prefix"] = _svg_fingerprint(Path(res["svg_path"])); return res

def plan_ritual_from_intent(intent_keywords: list[str], preferred_tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic"] = "auto", target_planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None, latitude: StrictNum | None = None, longitude: StrictNum | None = None, utc_iso: str | None = None, forbid_malefic_houses: StrictBool = False, entity_role_preference: Literal["auto", "intelligence", "spirit"] = "auto") -> dict[str, Any]:
    """Compile a cross-tradition canonical semantic plan with per-tradition isolation and recommended Stroke IR calls."""
    latitude = _check_finite_float("latitude", latitude, allow_none=True)
    longitude = _check_finite_float("longitude", longitude, allow_none=True)
    if not intent_keywords: raise ValueError("intent_keywords 不能为空")
    norm_keywords = normalize_purpose_keywords(purpose_keywords=intent_keywords)
    planet = target_planet or _infer_planet_from_keywords(intent_keywords + norm_keywords)
    inv = get_canon_inventory(); cert_map = {c["tradition_id"]: c["certification_tier"] for c in inv.get("tradition_certifications", [])}
    plan: dict[str, Any] = {"inferred_planet": planet, "raw_intent_keywords": intent_keywords, "normalized_english_keywords": norm_keywords, "preferred_tradition": preferred_tradition, "tradition_certifications": cert_map, "smoke_fixture_warnings": inv["smoke_fixture_warnings"], "candidates_by_tradition": {}}
    want = {"agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic"} if preferred_tradition == "auto" else {preferred_tradition}
    if "agrippa_1533" in want:
        k = lookup_agrippa_kamea(planet)
        plan["candidates_by_tradition"]["agrippa_1533"] = {"certification_tier": cert_map.get("agrippa_1533"), "entity_id": k["entity_id"], "planet": planet, "order": k["order"], "canonical_names": [{"role": n["role"], "transliteration": n["transliteration"], "hebrew": n["hebrew_consonants"]} for n in k["canonical_names"]], "next_tool": "render_agrippa_kamea_svg"}
    if "solomon_clavicula_1889" in want:
        plan["candidates_by_tradition"]["solomon_clavicula_1889"] = {"certification_tier": cert_map.get("solomon_clavicula_1889"), "planet_matches": search_solomon_pentacles(planet=planet)["pentacles"], "next_tool": "render_solomon_pentacle_svg"}
    if "picatrix_latin_ms" in want:
        m_hits, seen = [], set()
        for kw in norm_keywords:
            for m in search_lunar_mansions(purpose_keyword=kw)["mansions"]:
                if m["mansion_index"] not in seen: seen.add(m["mansion_index"]); m_hits.append(m)
        plan["candidates_by_tradition"]["picatrix_latin_ms"] = {"certification_tier": cert_map.get("picatrix_latin_ms"), "favorable_mansions": m_hits[:6], "next_tool": "evaluate_classical_election"}
    if "old_norse_runic" in want:
        n_hits, seen = [], set()
        for kw in norm_keywords:
            if re.search(r"[A-Za-z]", kw):
                try:
                    for item in verify_old_norse_lexicon(kw, "english_meaning_fts", 5)["matches"]:
                        if item["lemma"] not in seen: seen.add(item["lemma"]); n_hits.append(item)
                except ValueError: continue
        plan["candidates_by_tradition"]["old_norse_runic"] = {"certification_tier": cert_map.get("old_norse_runic"), "verified_zoega_lemmas": n_hits[:8], "next_tool": "render_old_norse_runic_svg"}
    if "dee_enochian_1580s" in want:
        plan["candidates_by_tradition"]["dee_enochian_1580s"] = {"certification_tier": cert_map.get("dee_enochian_1580s"), "available_modes": ["watchtower", "diff_recensions", "great_table_governors", "sigillum_dei_aemeth"], "recensions": ["1584_original", "1587_raphael_recensed"], "next_tool": "query_and_render_enochian"}
    if latitude is not None and longitude is not None:
        ev = evaluate_classical_election(planet, latitude, longitude, utc_iso, purpose_keywords=norm_keywords, forbid_malefic_houses=forbid_malefic_houses)
        plan["live_election"] = ev
        if ev["verdict"] != "COMPLIANT": plan["next_compliant_windows"] = find_next_electional_windows(planet, latitude, longitude, utc_iso, 14, False, 3, purpose_keywords=norm_keywords, forbid_malefic_houses=forbid_malefic_houses)["windows"]
    plan["semantic_compiler_audit"] = compile_canonical_semantic_plan(
        CANON_DB_PATH,
        intent_keywords=intent_keywords,
        preferred_tradition=preferred_tradition,
        target_planet=planet,
        entity_role_preference=entity_role_preference,
    )
    return plan


def export_fabrication_bundle(
    entity_id: str,
    diameter_mm: StrictNum = 80.0,
    bleed_mm: StrictNum = 3.0,
    bail_hole_mm: StrictNum = 0.0,
    duplex_back_entity_id: str | None = None,
    mirror_back: StrictBool = True,
    color_mode: Literal["monochrome_etch", "ritual_color"] = "monochrome_etch",
    page_size: Literal["A4", "LETTER", "AUTO"] = "A4",
    chord_tol_mm: StrictNum = 0.05,
    ornament_crosses: StrictBool = True,
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
) -> dict[str, Any]:
    """Export CNC/Laser DXF (R2010 mm, 0 TEXT) + 1:1 Print-Ready pure-vector PDF + .fab.audit.json."""
    diameter_mm = _check_finite_float("diameter_mm", diameter_mm)
    bleed_mm = _check_finite_float("bleed_mm", bleed_mm)
    bail_hole_mm = _check_finite_float("bail_hole_mm", bail_hole_mm)
    chord_tol_mm = _check_finite_float("chord_tol_mm", chord_tol_mm)
    fab_dir = OUTPUT_SVG_DIR / "fabrication"
    return _load_export_fabrication().export_fabrication_bundle(
        sqlite_path=CANON_DB_PATH,
        entity_id=entity_id,
        diameter_mm=diameter_mm,
        bleed_mm=bleed_mm,
        bail_hole_mm=bail_hole_mm,
        duplex_back_entity_id=duplex_back_entity_id,
        mirror_back=mirror_back,
        color_mode=color_mode,
        page_size=page_size,
        chord_tol_mm=chord_tol_mm,
        out_dir=fab_dir,
        ornament_crosses=ornament_crosses,
        edition_variant=edition_variant,
    )


def compute_and_search_gematria(
    hebrew_text: str | None = None,
    target_value: StrictInt | None = None,
    mode: Literal["standard", "gadol", "katan"] = "standard",
    search_scope: Literal["words", "verses", "both"] = "words",
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """Zero-mental-math Hebrew Gematria calculator (standard/gadol/katan + Atbash/Albam) & WLC reverse index lookup."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 200):
        raise ValueError(f"limit 越界（必须在 1..200 内）: {limit!r}")
    if mode not in ("standard", "gadol", "katan"):
        raise ValueError(f"非法 Gematria 模式: {mode!r}")
    if search_scope not in ("words", "verses", "both"):
        raise ValueError(f"非法检索范围: {search_scope!r}")
    if target_value is not None and (isinstance(target_value, bool) or not isinstance(target_value, int) or target_value <= 0):
        raise ValueError(f"target_value 必须为正整数（禁止 bool）: {target_value!r}")
    if hebrew_text is None and target_value is None:
        raise ValueError("必须至少提供 hebrew_text 或 target_value 之一")

    calc = heb_gem.compute_hebrew_gematria(hebrew_text) if hebrew_text is not None else None
    val = target_value if target_value is not None else calc[mode]
    col_w = {"standard": "standard_value", "gadol": "gadol_value", "katan": "katan_value"}[mode]
    col_v = {"standard": "standard_total", "gadol": "gadol_total", "katan": "katan_total"}[mode]

    conn = _ro_conn()
    try:
        word_hits, verse_hits = [], []
        if search_scope in ("words", "both"):
            for r in conn.execute(
                f"SELECT consonantal_word, standard_value, gadol_value, katan_value, occurrence_count, sample_osis_id FROM hebrew_word_gematria WHERE {col_w} = ? ORDER BY occurrence_count DESC, consonantal_word ASC LIMIT ?",
                (val, limit),
            ).fetchall():
                word_hits.append({"word": r[0], "standard": r[1], "gadol": r[2], "katan": r[3], "occurrence_count": r[4], "sample_osis_id": r[5]})
        if search_scope in ("verses", "both"):
            for r in conn.execute(
                f"SELECT g.osis_id, g.standard_total, g.gadol_total, g.katan_total, g.word_count, h.consonantal_hebrew FROM hebrew_verse_gematria g JOIN hebrew_verses h ON g.osis_id = h.osis_id WHERE g.{col_v} = ? ORDER BY g.osis_id ASC LIMIT ?",
                (val, limit),
            ).fetchall():
                verse_hits.append({"osis_id": r[0], "standard": r[1], "gadol": r[2], "katan": r[3], "word_count": r[4], "consonantal_hebrew": r[5]})
    finally:
        conn.close()
    return {
        "tradition_id": "solomon_clavicula_1889",
        "mode": mode,
        "target_value": val,
        "computed": calc,
        "matched_words_count": len(word_hits),
        "matched_words": word_hits,
        "matched_verses_count": len(verse_hits),
        "matched_verses": verse_hits,
    }


def lookup_solomon_book2_rituals(
    category: str | None = None,
    keyword: str | None = None,
    entity_id: str | None = None,
) -> dict[str, Any]:
    """Query Key of Solomon Book II consecrations & ritual procedures with dynamically joined WLC Hebrew verses."""
    conn = _ro_conn()
    try:
        sql = "SELECT entity_id, chapter_roman, category, title, planetary_correspondence, materials_json, procedure_summary, consecration_excerpt_en, witness_id, locator FROM solomon_book2_rituals WHERE 1=1"
        params: list[Any] = []
        if entity_id:
            sql += " AND entity_id = ?"; params.append(entity_id)
        if category:
            sql += " AND category = ?"; params.append(category)
        if keyword:
            sql += " AND (title LIKE ? OR procedure_summary LIKE ? OR consecration_excerpt_en LIKE ? OR materials_json LIKE ?)"
            params.extend([f"%{keyword}%"] * 4)
        sql += " ORDER BY rowid ASC"
        rows = conn.execute(sql, params).fetchall()
        items = []
        for r in rows:
            v_rows = conn.execute(
                "SELECT v.seq_order, v.osis_id, v.mathers_citation, h.consonantal_hebrew FROM solomon_book2_ritual_verses v JOIN hebrew_verses h ON v.osis_id = h.osis_id WHERE v.ritual_id = ? ORDER BY v.seq_order ASC",
                (r[0],),
            ).fetchall()
            items.append({
                "entity_id": r[0],
                "chapter_roman": r[1],
                "category": r[2],
                "title": r[3],
                "planetary_correspondence": r[4],
                "materials": json.loads(r[5]),
                "procedure_summary": r[6],
                "consecration_excerpt_en": r[7],
                "witness_id": r[8],
                "locator": r[9],
                "consecration_verses": [{"seq_order": vr[0], "osis_id": vr[1], "mathers_citation": vr[2], "consonantal_hebrew": vr[3]} for vr in v_rows],
            })
        return {"tradition_id": "solomon_clavicula_1889", "count": len(items), "rituals": items}
    finally:
        conn.close()


def lookup_agrippa_scales_and_alphabets(
    mode: Literal["scale", "alphabet_concordance"],
    scale_number: StrictInt | None = None,
    hebrew_letter: str | None = None,
) -> dict[str, Any]:
    """Query Agrippa Book II Divine Scales (1-12, 13 tables) or Book III vs Mathers Plate XV dual-witness mystic alphabet concordance."""
    if mode not in ("scale", "alphabet_concordance"):
        raise ValueError(f"非法 mode: {mode!r}")
    if scale_number is not None and (isinstance(scale_number, bool) or not isinstance(scale_number, int) or not (1 <= scale_number <= 12)):
        raise ValueError(f"scale_number 越界（必须在 1..12 内）: {scale_number!r}")
    conn = _ro_conn()
    try:
        if mode == "scale":
            sql = "SELECT entity_id, scale_number, scale_variant, title, archetypal_world_json, intellectual_world_json, celestial_world_json, elemental_world_json, microcosm_json, infernal_world_json, editorial_note, witness_id, locator FROM agrippa_divine_scales"
            params: list[Any] = []
            if scale_number is not None:
                sql += " WHERE scale_number = ?"; params.append(scale_number)
            sql += " ORDER BY scale_number ASC, scale_variant ASC"
            scales = []
            for r in conn.execute(sql, params).fetchall():
                scales.append({
                    "entity_id": r[0], "scale_number": r[1], "scale_variant": r[2], "title": r[3],
                    "archetypal_world": json.loads(r[4]), "intellectual_world": json.loads(r[5]),
                    "celestial_world": json.loads(r[6]), "elemental_world": json.loads(r[7]),
                    "microcosm": json.loads(r[8]), "infernal_world": json.loads(r[9]),
                    "editorial_note": r[10], "witness_id": r[11], "locator": r[12],
                })
            return {"tradition_id": "agrippa_1533", "mode": mode, "count": len(scales), "scales": scales}
        sql = "SELECT letter_index, hebrew_letter, letter_name, standard_gematria, agrippa_witness_id, agrippa_locator, mathers_witness_id, mathers_locator, celestial_json, malachim_json, transitus_fluvii_json FROM agrippa_mystic_alphabet_concordance"
        params = []
        if hebrew_letter:
            sql += " WHERE hebrew_letter = ? OR LOWER(letter_name) = LOWER(?)"; params.extend([hebrew_letter.strip(), hebrew_letter.strip()])
        sql += " ORDER BY letter_index ASC"
        letters = []
        for r in conn.execute(sql, params).fetchall():
            letters.append({
                "letter_index": r[0], "hebrew_letter": r[1], "letter_name": r[2], "standard_gematria": r[3],
                "agrippa_witness_id": r[4], "agrippa_locator": r[5],
                "mathers_witness_id": r[6], "mathers_locator": r[7],
                "celestial": json.loads(r[8]), "malachim": json.loads(r[9]), "transitus_fluvii": json.loads(r[10]),
            })
        return {"tradition_id": "agrippa_1533", "mode": mode, "count": len(letters), "letters": letters}
    finally:
        conn.close()


def search_picatrix_decans_and_stars(
    mode: str = "decan",
    zodiac_sign: Optional[str] = None,
    longitude_deg: Optional[StrictNum] = None,
    star_query: Optional[str] = None,
    limit: StrictInt = 36,
) -> dict[str, Any]:
    """查询 Picatrix 36 旬一手拉丁原典（Liber II Cap. XI）或 15 颗贝赫尼恒星（Agrippa Book I/II）。"""
    if mode not in ("decan", "behenian_star"):
        raise ValueError(f"mode 必须为 'decan' 或 'behenian_star': {mode!r}")
    if isinstance(limit, bool) or not (1 <= int(limit) <= 50):
        raise ValueError(f"limit 越界（1..50）: {limit!r}")
    if longitude_deg is not None:
        longitude_deg = _check_finite_float("longitude_deg", longitude_deg)
    conn = _ro_conn()
    try:
        if mode == "decan":
            sql = "SELECT entity_id, decan_index, zodiac_sign, decan_in_sign, start_deg, end_deg, chaldean_ruler, latin_excerpt, excerpt_language, excerpt_witness_id, iconography_summary, effects_summary, witness_id, locator FROM picatrix_decans WHERE 1=1"
            params: list[Any] = []
            if zodiac_sign:
                sql += " AND LOWER(zodiac_sign) = LOWER(?)"
                params.append(zodiac_sign.strip())
            if longitude_deg is not None:
                lon_norm = float(longitude_deg) % 360.0
                sql += " AND ? >= start_deg AND ? < end_deg"
                params.extend([lon_norm, lon_norm])
            sql += " ORDER BY decan_index ASC LIMIT ?"
            params.append(int(limit))
            rows = conn.execute(sql, params).fetchall()
            return {
                "tradition_id": "picatrix_latin_ms",
                "mode": "decan",
                "count": len(rows),
                "decans": [
                    {
                        "entity_id": r[0], "decan_index": r[1], "zodiac_sign": r[2], "decan_in_sign": r[3],
                        "start_deg": r[4], "end_deg": r[5], "chaldean_ruler": r[6],
                        "latin_excerpt": r[7], "excerpt_language": r[8], "excerpt_witness_id": r[9],
                        "iconography_summary": r[10], "effects_summary": r[11], "witness_id": r[12], "locator": r[13],
                    }
                    for r in rows
                ],
            }
        sql = "SELECT entity_id, star_index, traditional_name, bayer_designation, hipparcos_id, ra_deg_j2000, dec_deg_j2000, pm_ra_mas_yr, pm_dec_mas_yr, planetary_nature_json, gemstone, herb, talismanic_image_summary, latin_or_primary_excerpt, character_sha256, woodcut_source, witness_id, locator FROM behenian_fixed_stars WHERE 1=1"
        params = []
        if star_query:
            q = star_query.strip()
            sql += " AND (entity_id = ? OR LOWER(traditional_name) LIKE LOWER(?) OR LOWER(bayer_designation) LIKE LOWER(?) OR CAST(hipparcos_id AS TEXT) = ?)"
            params.extend([q, f"%{q}%", f"%{q}%", q])
        sql += " ORDER BY star_index ASC LIMIT ?"
        params.append(int(limit))
        rows = conn.execute(sql, params).fetchall()
        return {
            "tradition_id": "picatrix_latin_ms",
            "mode": "behenian_star",
            "count": len(rows),
            "stars": [
                {
                    "entity_id": r[0], "star_index": r[1], "traditional_name": r[2], "bayer_designation": r[3],
                    "hipparcos_id": r[4], "ra_deg_j2000": r[5], "dec_deg_j2000": r[6],
                    "pm_ra_mas_yr": r[7], "pm_dec_mas_yr": r[8], "planetary_nature": json.loads(r[9]),
                    "gemstone": r[10], "herb": r[11], "talismanic_image_summary": r[12],
                    "latin_or_primary_excerpt": r[13], "character_sha256": r[14],
                    "woodcut_source": r[15], "witness_id": r[16], "locator": r[17],
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


def evaluate_behenian_star_election(
    star_query: str,
    latitude: StrictNum,
    longitude: StrictNum,
    utc_time_iso: Optional[str] = None,
    orb_deg: StrictNum = 1.0,
    search_windows: StrictBool = False,
    horizon_days: StrictInt = 2,
    max_results: StrictInt = 5,
) -> dict[str, Any]:
    """评估 15 颗贝赫尼恒星实时合轴择时（ASC/MC 容许度 + 月亮相位/空亡 + 36 旬归属），支持双通道星历与窗口搜索。"""
    from mcp_server.electional_engine import evaluate_fixed_star_election, search_fixed_star_windows
    latitude = _check_finite_float("latitude", latitude)
    longitude = _check_finite_float("longitude", longitude)
    orb_deg = _check_finite_float("orb_deg", orb_deg)
    horizon_days = _check_strict_int("horizon_days", horizon_days, lo=1, hi=366)
    max_results = _check_strict_int("max_results", max_results, lo=1, hi=50)
    if not isinstance(search_windows, bool):
        raise ValueError("search_windows 必须为布尔值")
    parsed_dt = _parse_utc(utc_time_iso)
    ev = evaluate_fixed_star_election(CANON_DB_PATH, star_query, latitude, longitude, utc_dt=parsed_dt, orb_deg=orb_deg)
    if search_windows:
        ev["upcoming_windows"] = search_fixed_star_windows(
            CANON_DB_PATH, star_query, latitude, longitude, start_utc=parsed_dt,
            horizon_days=horizon_days, orb_deg=orb_deg, max_results=max_results,
        )
    return ev


def render_behenian_star_sigil_svg(entity_id: str, outline_text: StrictBool = True, emit_stroke_ir: StrictBool = False) -> dict[str, Any]:
    """渲染指定贝赫尼恒星（picatrix:behenian:01..15）的原版木刻矢量符印 SVG（可选输出仪轨笔画序 IR）。"""
    if not isinstance(outline_text, bool) or not isinstance(emit_stroke_ir, bool):
        raise ValueError("outline_text / emit_stroke_ir 必须为布尔值")
    from mcp_server.engines.render_behenian_star_svg import render_behenian_star
    suffix = "_outlined" if outline_text else ""
    return render_behenian_star(CANON_DB_PATH, entity_id.strip(), out_dir=OUTPUT_SVG_DIR, outline_text=outline_text, filename_suffix=suffix, emit_stroke_ir=emit_stroke_ir)


def search_runic_canon_corpus(
    mode: str = "rune_poem",
    query: Optional[str] = None,
    poem_tradition: Optional[str] = None,
    region: Optional[str] = None,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """检索三篇历史《卢恩诗》（61 节，Dickins 1915）或维京历史卢恩铭文实证库（Rundata ODbL-1.0 + FTS5）。"""
    if mode not in ("rune_poem", "inscription"):
        raise ValueError(f"mode 必须为 'rune_poem' 或 'inscription': {mode!r}")
    if isinstance(limit, bool) or not (1 <= int(limit) <= 100):
        raise ValueError(f"limit 越界（1..100）: {limit!r}")
    conn = _ro_conn()
    try:
        if mode == "rune_poem":
            sql = "SELECT entity_id, poem_tradition, stanza_order, rune_char, rune_name, original_text, english_translation, witness_id, locator FROM old_norse_rune_poems WHERE 1=1"
            params: list[Any] = []
            if poem_tradition:
                sql += " AND poem_tradition = ?"
                params.append(poem_tradition.strip())
            if query:
                q = f"%{query.strip()}%"
                sql += " AND (rune_char = ? OR LOWER(rune_name) LIKE LOWER(?) OR LOWER(original_text) LIKE LOWER(?) OR LOWER(english_translation) LIKE LOWER(?))"
                params.extend([query.strip(), q, q, q])
            sql += " ORDER BY poem_tradition ASC, stanza_order ASC LIMIT ?"
            params.append(int(limit))
            rows = conn.execute(sql, params).fetchall()
            return {
                "tradition_id": "old_norse_runic",
                "mode": "rune_poem",
                "count": len(rows),
                "stanzas": [
                    {
                        "entity_id": r[0], "poem_tradition": r[1], "stanza_order": r[2],
                        "rune_char": r[3], "rune_name": r[4], "original_text": r[5],
                        "english_translation": r[6], "witness_id": r[7], "locator": r[8],
                    }
                    for r in rows
                ],
            }
        # mode == "inscription"
        params = []
        if query and query.strip():
            q_raw = query.strip()
            sql = """
                SELECT i.signum, i.region, i.period, i.transliteration, i.old_norse_normalized,
                       i.english_translation, i.carving_category, i.witness_id
                FROM old_norse_inscriptions_fts f
                JOIN old_norse_runic_inscriptions i ON i.rowid = f.rowid
                WHERE old_norse_inscriptions_fts MATCH ?
            """
            # Escape quotes for FTS5 safety
            fts_q = '"' + q_raw.replace('"', '""') + '"'
            params.append(fts_q)
            if region:
                sql += " AND LOWER(i.region) LIKE LOWER(?)"
                params.append(f"%{region.strip()}%")
            sql += " LIMIT ?"
            params.append(int(limit))
        else:
            sql = "SELECT signum, region, period, transliteration, old_norse_normalized, english_translation, carving_category, witness_id FROM old_norse_runic_inscriptions WHERE 1=1"
            if region:
                sql += " AND LOWER(region) LIKE LOWER(?)"
                params.append(f"%{region.strip()}%")
            sql += " ORDER BY signum ASC LIMIT ?"
            params.append(int(limit))
        rows = conn.execute(sql, params).fetchall()
        return {
            "tradition_id": "old_norse_runic",
            "mode": "inscription",
            "attribution": "Derived from Uppsala University Scandinavian Runic-text Database under ODbL-1.0 (http://www.nordiska.uu.se/forskn/samnord.htm).",
            "count": len(rows),
            "inscriptions": [
                {
                    "signum": r[0], "region": r[1], "period": r[2], "transliteration": r[3],
                    "old_norse_normalized": r[4], "english_translation": r[5],
                    "carving_category": r[6], "witness_id": r[7],
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


def render_bindrune_svg(
    lemmas: list[str],
    futhark_variant: str = "younger_long_branch",
    outline_text: StrictBool = False,
    ligature_mode: Literal["coaxial_stave", "historical_ligature"] = "historical_ligature",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    preserve_repeats: StrictBool = False,
    emit_stroke_ir: StrictBool = False,
) -> dict[str, Any]:
    """渲染确定性同轴/历史连写合体卢恩（Coaxial / Historical Bindrune）纯几何 SVG（强制 Zoëga 1910 闭集词典门禁，支持输出仪轨笔画序 IR）。"""
    if not isinstance(outline_text, bool) or not isinstance(preserve_repeats, bool) or not isinstance(emit_stroke_ir, bool):
        raise ValueError("outline_text / preserve_repeats / emit_stroke_ir 必须为布尔值")
    from mcp_server.old_norse_runic_renderer import render_coaxial_bindrune
    suffix = "_outlined" if outline_text else ""
    return render_coaxial_bindrune(
        CANON_DB_PATH, lemmas=lemmas, out_dir=OUTPUT_SVG_DIR,
        futhark_variant=futhark_variant, outline_text=outline_text, filename_suffix=suffix,
        ligature_mode=ligature_mode, twig_ductus_mode=twig_ductus_mode,
        writing_direction=writing_direction, preserve_repeats=preserve_repeats,
        emit_stroke_ir=emit_stroke_ir,
    )



def query_enochian_keys_and_lexicon(
    call_number: Optional[StrictInt] = None,
    aethyr_name: Optional[str] = None,
    word_query: Optional[str] = None,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """查询迪伊 1584《48 天使之钥》（19 基础召唤文 + 第 19 钥 30 以太天动态展开）与确定性以诺语词典（Sloane MS 3191）。"""
    limit = _check_strict_int("limit", limit, lo=1, hi=200)
    conn = _ro_conn()
    try:
        if call_number is not None:
            if not isinstance(call_number, int) or isinstance(call_number, bool) or not (1 <= call_number <= 48):
                raise ValueError("call_number 必须为 1..48 的整数（1–18 为基础钥，19–48 为第 19 钥 30 以太天展开）")
            base_call_num = 19 if call_number >= 19 else call_number
            row = conn.execute(
                """
                SELECT entity_id, call_number, title, scope_type, date_received, locator,
                       witness_id, enochian_text, dee_english_text, word_count, variants_json
                FROM enochian_angelic_keys WHERE call_number = ?
                """,
                (base_call_num,),
            ).fetchone()
            if not row:
                raise ValueError(f"未找到第 {base_call_num} 钥")
            words = conn.execute(
                "SELECT word_order, enochian_word, enochian_lemma, dee_gloss FROM enochian_key_words WHERE call_number = ? ORDER BY word_order",
                (base_call_num,),
            ).fetchall()
            res: dict[str, Any] = {
                "tradition_id": "dee_enochian_1580s",
                "entity_id": row[0],
                "call_number": call_number,
                "base_call_number": row[1],
                "title": row[2],
                "scope_type": row[3],
                "date_received": row[4],
                "locator": row[5],
                "witness_id": row[6],
                "enochian_text": row[7],
                "dee_english_text": row[8],
                "word_count": row[9],
                "variants": json.loads(row[10]),
                "words": [
                    {"word_order": w[0], "enochian_word": w[1], "lemma": w[2], "dee_gloss": w[3]}
                    for w in words
                ],
            }
            arow = None
            if call_number >= 20:
                target_aethyr_num = call_number - 18
                arow = conn.execute(
                    "SELECT aethyr_number, name FROM enochian_aethyrs WHERE aethyr_number = ?",
                    (target_aethyr_num,),
                ).fetchone()
                if not arow:
                    raise ValueError(f"未找到第 {target_aethyr_num} 号以太天")
                if aethyr_name and aethyr_name.strip().upper() != arow[1].upper():
                    raise ValueError(
                        f"call_number={call_number} 对应第 {target_aethyr_num} 以太天 {arow[1]}，与传入的 aethyr_name={aethyr_name!r} 冲突"
                    )
            elif call_number == 19 and aethyr_name:
                a_norm = aethyr_name.strip().upper()
                arow = conn.execute(
                    "SELECT aethyr_number, name FROM enochian_aethyrs WHERE UPPER(name) = ?",
                    (a_norm,),
                ).fetchone()
                if not arow:
                    raise ValueError(f"未知的 30 以太天名称: {aethyr_name}（合法范围 LIL..TEX）")

            if arow is not None:
                govs = [
                    g[0]
                    for g in conn.execute(
                        "SELECT name FROM enochian_governors WHERE aethyr_number = ? ORDER BY governor_number",
                        (arow[0],),
                    ).fetchall()
                ]
                res["aethyr_expansion"] = {
                    "aethyr_number": arow[0],
                    "aethyr_name": arow[1],
                    "clavis_number": 18 + arow[0],
                    "governors": govs,
                    "expanded_enochian_text": row[7].replace("{AETHYR_NAME}", arow[1]),
                    "expanded_english_text": row[8].replace("{AETHYR_NAME}", arow[1]),
                }
            return res

        if word_query:
            q = word_query.strip()
            exact = conn.execute(
                """
                SELECT lemma, surface_forms_json, primary_gloss, all_glosses_json,
                       occurrence_count, call_numbers_json, witness_id
                FROM enochian_lexicon WHERE lemma = LOWER(?)
                """,
                (q,),
            ).fetchall()
            if exact:
                rows = exact
            else:
                try:
                    safe_q = _sanitize_fts5_query(q)
                except ValueError:
                    safe_q = ""
                if not safe_q:
                    rows = []
                else:
                    rows = conn.execute(
                        """
                        SELECT l.lemma, l.surface_forms_json, l.primary_gloss, l.all_glosses_json,
                               l.occurrence_count, l.call_numbers_json, l.witness_id
                        FROM enochian_lexicon_fts f
                        JOIN enochian_lexicon l ON l.rowid = f.rowid
                        WHERE enochian_lexicon_fts MATCH ?
                        ORDER BY l.occurrence_count DESC
                        LIMIT ?
                        """,
                        (safe_q, int(limit)),
                    ).fetchall()
            return {
                "tradition_id": "dee_enochian_1580s",
                "query": q,
                "count": len(rows),
                "entries": [
                    {
                        "lemma": r[0],
                        "surface_forms": json.loads(r[1]),
                        "primary_gloss": r[2],
                        "all_glosses": json.loads(r[3]),
                        "occurrence_count": r[4],
                        "call_numbers": json.loads(r[5]),
                        "witness_id": r[6],
                    }
                    for r in rows
                ],
            }

        # Summary mode
        keys = conn.execute(
            "SELECT entity_id, call_number, title, scope_type, date_received, word_count FROM enochian_angelic_keys ORDER BY call_number"
        ).fetchall()
        lex_cnt = conn.execute("SELECT COUNT(*) FROM enochian_lexicon").fetchone()[0]
        aeth_cnt = conn.execute("SELECT COUNT(*) FROM enochian_aethyrs").fetchone()[0]
        return {
            "tradition_id": "dee_enochian_1580s",
            "witness_id": "bl_sloane_ms_3191_dee",
            "base_calls_count": len(keys),
            "aethyr_expansions": aeth_cnt,
            "total_claves_angelicae": 18 + aeth_cnt,
            "lexicon_entry_count": lex_cnt,
            "calls": [
                {"entity_id": k[0], "call_number": k[1], "title": k[2], "scope_type": k[3], "date_received": k[4], "word_count": k[5]}
                for k in keys
            ],
        }
    finally:
        conn.close()


def query_and_render_heptarchia(
    weekday: Optional[str] = None,
    planet: Optional[str] = None,
    entity_id: Optional[str] = None,
    render_svg: StrictBool = False,
    outline_text: StrictBool = True,
    theme: str = "wax_parchment",
    include_bonorum_49: StrictBool = False,
    emit_stroke_ir: StrictBool = False,
) -> dict[str, Any]:
    """查询迪伊《神秘七王论》（De Heptarchia Mystica, Sloane MS 3191）49 善天使/七王七王子/42 执事与 9 枚圣器，并支持按需确定性渲染 SVG 与仪轨笔画序 IR。"""
    if not isinstance(render_svg, bool) or not isinstance(outline_text, bool) or not isinstance(include_bonorum_49, bool) or not isinstance(emit_stroke_ir, bool):
        raise ValueError("render_svg / outline_text / include_bonorum_49 / emit_stroke_ir 必须为布尔值")
    if emit_stroke_ir and not render_svg:
        raise ValueError("emit_stroke_ir=True 必须与 render_svg=True 同时使用")
    conn = _ro_conn()
    try:
        # Filter artifacts
        a_sql = (
            "SELECT entity_id, artifact_type, name, planet, weekday, king_name, prince_name, "
            "witness_id, locator, plate_source, plate_sha256, inscription_text, description, primitives_sha256 "
            "FROM enochian_heptarchia_artifacts WHERE 1=1"
        )
        a_params: list[Any] = []
        if entity_id:
            a_sql += " AND entity_id = ?"
            a_params.append(entity_id.strip())
        if weekday:
            a_sql += " AND LOWER(weekday) = LOWER(?)"
            a_params.append(weekday.strip())
        if planet:
            a_sql += " AND LOWER(planet) = LOWER(?)"
            a_params.append(planet.strip())
        a_sql += " ORDER BY entity_id"
        arows = conn.execute(a_sql, a_params).fetchall()

        # Hierarchy summary from bonorum (distinct by planet/weekday)
        h_sql = (
            "SELECT DISTINCT weekday, planet, king_name, prince_name, king_office, prince_office, "
            "ministers_42_json, sigil_artifact_id, locator, witness_id "
            "FROM enochian_heptarchia_bonorum WHERE 1=1"
        )
        h_params: list[Any] = []
        if weekday:
            h_sql += " AND LOWER(weekday) = LOWER(?)"
            h_params.append(weekday.strip())
        if planet:
            h_sql += " AND LOWER(planet) = LOWER(?)"
            h_params.append(planet.strip())
        hrows = conn.execute(h_sql, h_params).fetchall()

        res: dict[str, Any] = {
            "tradition_id": "dee_enochian_1580s",
            "witness_id": "bl_sloane_ms_3191_dee",
            "planetary_hierarchy": [
                {
                    "weekday": h[0], "planet": h[1], "king_name": h[2], "prince_name": h[3],
                    "king_office": h[4], "prince_office": h[5],
                    "ministers_42_grid": json.loads(h[6]),
                    "sigil_artifact_id": h[7], "locator": h[8], "witness_id": h[9],
                }
                for h in hrows
            ],
            "artifacts": [
                {
                    "entity_id": a[0], "artifact_type": a[1], "name": a[2], "planet": a[3],
                    "weekday": a[4], "king_name": a[5], "prince_name": a[6], "witness_id": a[7],
                    "locator": a[8], "plate_source": a[9], "plate_sha256": a[10],
                    "inscription_text": a[11], "description": a[12], "primitives_sha256": a[13],
                }
                for a in arows
            ],
        }
        if include_bonorum_49:
            brows = conn.execute(
                "SELECT angel_number, row_idx, col_idx, sector_number, planet, angel_name, role "
                "FROM enochian_heptarchia_bonorum ORDER BY angel_number"
            ).fetchall()
            res["tabula_bonorum_49"] = [
                {"angel_number": b[0], "row_idx": b[1], "col_idx": b[2], "sector_number": b[3], "planet": b[4], "angel_name": b[5], "role": b[6]}
                for b in brows
            ]
    finally:
        conn.close()

    if render_svg:
        target_eid = entity_id.strip() if entity_id else (res["artifacts"][0]["entity_id"] if len(res["artifacts"]) == 1 else None)
        if not target_eid:
            raise ValueError("render_svg=True 时需指定唯一 entity_id，或通过 weekday/planet 唯一定位一枚圣器")
        from mcp_server.engines.render_heptarchia_svg import render_heptarchia_artifact
        suffix = "_outlined" if outline_text else ""
        res["rendered"] = render_heptarchia_artifact(
            CANON_DB_PATH, target_eid, out_dir=OUTPUT_SVG_DIR,
            outline_text=outline_text, theme=theme, filename_suffix=suffix,
            emit_stroke_ir=emit_stroke_ir,
        )
    return res



_TRADITION_MODE_TO_CANONICAL: dict[str, str] = {
    "solomon": "solomon_clavicula_1889",
    "sigillum_dei": "dee_enochian_1580s",
    "behenian": "picatrix_latin_ms",
    "heptarchia": "dee_enochian_1580s",
    "agrippa_kamea": "agrippa_1533",
    "old_norse_runic": "old_norse_runic",
}


def _resolve_stroke_program_internal(
    *,
    tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic"] = "auto",
    entity_id: str | None = None,
    tradition_mode: Literal["auto", "solomon", "sigillum_dei", "behenian", "heptarchia", "agrippa_kamea", "old_norse_runic"] = "auto",
    planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None,
    canonical_name_or_hebrew: str | None = None,
    allow_custom_hebrew: StrictBool = False,
    gematria_mode: Literal["standard", "gadol"] = "standard",
    sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet"] = "hermetic_kamea_path",
    include_hebrew_header_strokes: StrictBool = True,
    verified_lemmas: list[str] | None = None,
    futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark"] = "younger_long_branch",
    render_mode: Literal["inscription", "historical_ligature", "coaxial_stave"] = "historical_ligature",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    preserve_repeats: StrictBool = True,
    order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order",
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
    ornament_crosses: StrictBool = True,
    include_reverse_agla: StrictBool = True,
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program
    from mcp_server.engines.render_behenian_star_svg import compile_behenian_stroke_program
    from mcp_server.engines.render_heptarchia_svg import compile_heptarchia_stroke_program

    has_eid = bool(entity_id and entity_id.strip())
    eid_clean = entity_id.strip() if has_eid else ""
    has_agrippa_full = bool(planet and canonical_name_or_hebrew and canonical_name_or_hebrew.strip())
    has_any_agrippa = (planet is not None) or bool(canonical_name_or_hebrew and canonical_name_or_hebrew.strip())
    has_any_runic = verified_lemmas is not None

    # 1) Cross-validate tradition vs legacy alias tradition_mode
    if tradition != "auto" and tradition_mode != "auto":
        mapped = _TRADITION_MODE_TO_CANONICAL.get(tradition_mode)
        if mapped != tradition:
            raise ValueError(f"tradition={tradition!r} 与兼容参数 tradition_mode={tradition_mode!r} 冲突")

    # 2) Resolve unified internal dispatch mode
    mode = tradition_mode
    if mode == "auto" and tradition != "auto":
        if tradition == "solomon_clavicula_1889":
            mode = "solomon"
        elif tradition == "picatrix_latin_ms":
            mode = "behenian"
        elif tradition == "agrippa_1533":
            mode = "agrippa_kamea"
        elif tradition == "old_norse_runic":
            mode = "old_norse_runic"
        elif tradition == "dee_enochian_1580s":
            if eid_clean in {"enochian:sigillum_dei", "enochian:sigillum_dei_aemeth", ""}:
                mode = "sigillum_dei"
            elif eid_clean.startswith("enochian:heptarchia:"):
                mode = "heptarchia"
            else:
                raise ValueError(f"dee_enochian_1580s 体系不支持该 entity_id={eid_clean!r}")
        else:
            raise ValueError(f"不支持的 tradition: {tradition!r}")

    if mode == "auto":
        active_specs = sum([has_eid, has_any_agrippa, has_any_runic])
        if has_any_agrippa and not has_agrippa_full:
            raise ValueError("Agrippa 必须同时提供 planet 与 canonical_name_or_hebrew")
        if active_specs == 0:
            raise ValueError("tradition='auto' 时必须提供 entity_id、(planet + canonical_name_or_hebrew) 或 verified_lemmas 之一")
        if active_specs > 1:
            raise ValueError("tradition='auto' 禁止同时混传多体系输入参数（严守单体系隔离）")
        if has_eid:
            if eid_clean.startswith("solomon:"):
                mode = "solomon"
            elif eid_clean in {"enochian:sigillum_dei", "enochian:sigillum_dei_aemeth"}:
                mode = "sigillum_dei"
            elif eid_clean.startswith("picatrix:behenian:"):
                mode = "behenian"
            elif eid_clean.startswith("enochian:heptarchia:"):
                mode = "heptarchia"
            else:
                raise ValueError(f"无法从 entity_id={eid_clean!r} 自动推导笔画序体系")
        elif has_agrippa_full:
            mode = "agrippa_kamea"
        else:
            mode = "old_norse_runic"

    if mode in {"solomon", "behenian", "heptarchia", "sigillum_dei"} and (has_any_agrippa or has_any_runic):
        raise ValueError(f"mode={mode!r} 禁止混传 Agrippa 或 Old Norse 参数（严守单体系隔离）")
    if mode == "agrippa_kamea" and (has_eid or has_any_runic):
        raise ValueError("agrippa_1533 禁止混传 entity_id 或 Old Norse 参数（严守单体系隔离）")
    if mode == "old_norse_runic" and (has_eid or has_any_agrippa):
        raise ValueError("old_norse_runic 禁止混传 entity_id 或 Agrippa 参数（严守单体系隔离）")

    params_sig: dict[str, Any] = {"mode": mode}
    if mode == "solomon":
        if not has_eid or not eid_clean.startswith("solomon:"):
            raise ValueError("solomon_clavicula_1889 / solomon 需提供合法的 solomon:* entity_id")
        prog = sol_render.compile_solomon_stroke_program(CANON_DB_PATH, eid_clean)
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", eid_clean).strip("_")
        params_sig["entity_id"] = eid_clean
    elif mode == "sigillum_dei":
        if has_eid and eid_clean not in {"enochian:sigillum_dei", "enochian:sigillum_dei_aemeth"}:
            raise ValueError(f"sigillum_dei 仅接受 'enochian:sigillum_dei' 或 'enochian:sigillum_dei_aemeth'，收到 {entity_id!r}")
        prog = enoch_sda_render.compile_sigillum_stroke_program(
            CANON_DB_PATH,
            order_mode=order_mode,
            edition_variant=edition_variant,
            ornament_crosses=ornament_crosses,
            include_reverse_agla=include_reverse_agla,
        )
        slug = "enochian_sigillum_dei_aemeth"
        params_sig.update({
            "order_mode": order_mode,
            "edition_variant": edition_variant,
            "ornament_crosses": ornament_crosses,
            "include_reverse_agla": include_reverse_agla,
        })
    elif mode == "behenian":
        if not has_eid or not eid_clean.startswith("picatrix:behenian:"):
            raise ValueError("picatrix_latin_ms / behenian 需提供合法的 picatrix:behenian:* entity_id")
        prog = compile_behenian_stroke_program(CANON_DB_PATH, eid_clean)
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", eid_clean).strip("_")
        params_sig["entity_id"] = eid_clean
    elif mode == "heptarchia":
        if not has_eid or not eid_clean.startswith("enochian:heptarchia:"):
            raise ValueError("dee_enochian_1580s / heptarchia 需提供合法的 enochian:heptarchia:* entity_id")
        prog = compile_heptarchia_stroke_program(CANON_DB_PATH, eid_clean)
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", eid_clean).strip("_")
        params_sig["entity_id"] = eid_clean
    elif mode == "agrippa_kamea":
        if not planet or not canonical_name_or_hebrew or not canonical_name_or_hebrew.strip():
            raise ValueError("agrippa_1533 / agrippa_kamea 必须同时提供 planet 与 canonical_name_or_hebrew")
        prog = compile_agrippa_stroke_program(
            CANON_DB_PATH,
            planet=planet,
            name_query=canonical_name_or_hebrew.strip(),
            allow_custom_hebrew=allow_custom_hebrew,
            gematria_mode=gematria_mode,
            sigil_style=sigil_style,
            include_hebrew_header_strokes=include_hebrew_header_strokes,
        )
        slug = f"agrippa_kamea_{planet}"
        params_sig.update({
            "planet": planet,
            "name": canonical_name_or_hebrew.strip(),
            "allow_custom_hebrew": allow_custom_hebrew,
            "gematria_mode": gematria_mode,
            "sigil_style": sigil_style,
            "include_hebrew_header_strokes": include_hebrew_header_strokes,
        })
    elif mode == "old_norse_runic":
        if not verified_lemmas or not isinstance(verified_lemmas, list):
            raise ValueError("old_norse_runic 必须提供非空 verified_lemmas 列表")
        prog = compile_runic_stroke_program(
            CANON_DB_PATH,
            lemmas=verified_lemmas,
            futhark_variant=futhark_variant,
            render_mode=render_mode,
            writing_direction=writing_direction,
            twig_ductus_mode=twig_ductus_mode,
            preserve_repeats=preserve_repeats,
        )
        slug = f"old_norse_{futhark_variant}"
        params_sig.update({
            "lemmas": verified_lemmas,
            "futhark_variant": futhark_variant,
            "render_mode": render_mode,
            "writing_direction": writing_direction,
            "twig_ductus_mode": twig_ductus_mode,
            "preserve_repeats": preserve_repeats,
        })
    else:
        raise ValueError(f"不支持的 tradition_mode: {mode!r}")

    validate_stroke_program(prog)
    return prog, slug, params_sig


def compile_ritual_stroke_program(
    tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic"] = "auto",
    entity_id: str | None = None,
    tradition_mode: Literal["auto", "solomon", "sigillum_dei", "behenian", "heptarchia", "agrippa_kamea", "old_norse_runic"] = "auto",
    planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None,
    canonical_name_or_hebrew: str | None = None,
    allow_custom_hebrew: StrictBool = False,
    gematria_mode: Literal["standard", "gadol"] = "standard",
    sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet"] = "hermetic_kamea_path",
    include_hebrew_header_strokes: StrictBool = True,
    verified_lemmas: list[str] | None = None,
    futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark"] = "younger_long_branch",
    render_mode: Literal["inscription", "historical_ligature", "coaxial_stave"] = "historical_ligature",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    preserve_repeats: StrictBool = True,
    order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order",
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
    ornament_crosses: StrictBool = True,
    include_reverse_agla: StrictBool = True,
    write_ir_json: StrictBool = True,
    include_full_program: StrictBool = False,
) -> dict[str, Any]:
    """Unified Ritual Stroke Program IR compiler across all 5 canonical traditions (Tool #24)."""
    from mcp_server.engines.ritual_stroke_ir import iter_all_strokes

    if not isinstance(write_ir_json, bool):
        raise ValueError("write_ir_json 必须为 bool")
    if not isinstance(include_full_program, bool):
        raise ValueError("include_full_program 必须为 bool")

    prog, slug, params_sig = _resolve_stroke_program_internal(
        tradition=tradition,
        entity_id=entity_id,
        tradition_mode=tradition_mode,
        planet=planet,
        canonical_name_or_hebrew=canonical_name_or_hebrew,
        allow_custom_hebrew=allow_custom_hebrew,
        gematria_mode=gematria_mode,
        sigil_style=sigil_style,
        include_hebrew_header_strokes=include_hebrew_header_strokes,
        verified_lemmas=verified_lemmas,
        futhark_variant=futhark_variant,
        render_mode=render_mode,
        writing_direction=writing_direction,
        twig_ductus_mode=twig_ductus_mode,
        preserve_repeats=preserve_repeats,
        order_mode=order_mode,
        edition_variant=edition_variant,
        ornament_crosses=ornament_crosses,
        include_reverse_agla=include_reverse_agla,
    )

    param_hash = hashlib.sha256(json.dumps(params_sig, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
    all_strokes = list(iter_all_strokes(prog))
    phases_summary = [
        {
            "phase_id": ph["phase_id"],
            "phase_order": ph["phase_order"],
            "label": ph["label"],
            "ductus_provenance": ph["ductus_provenance"],
            "stroke_count": sum(len(u["strokes"]) for u in ph["units"]),
        }
        for ph in prog["phases"]
    ]

    ir_path_str: str | None = None
    ir_sha: str | None = None
    if write_ir_json:
        ir_dir = OUTPUT_SVG_DIR / "stroke_ir"
        ir_dir.mkdir(parents=True, exist_ok=True)
        ir_path = ir_dir / f"{slug}_{param_hash}.strokes.json"
        ir_bytes = (json.dumps(prog, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        ir_path.write_bytes(ir_bytes)
        ir_path_str = str(ir_path)
        ir_sha = hashlib.sha256(ir_bytes).hexdigest()

    out: dict[str, Any] = {
        "entity_id": prog["entity_id"],
        "tradition_id": prog["tradition_id"],
        "resolved_mode": params_sig["mode"],
        "order_mode": prog["order_mode"],
        "phase_count": len(phases_summary),
        "total_strokes": len(all_strokes),
        "phases_summary": phases_summary,
        "stroke_ir_path": ir_path_str,
        "stroke_ir_sha256": ir_sha,
    }
    if include_full_program:
        out["program"] = prog
    return out


def render_ritual_ductus_svg(
    tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic"] = "auto",
    entity_id: str | None = None,
    tradition_mode: Literal["auto", "solomon", "sigillum_dei", "behenian", "heptarchia", "agrippa_kamea", "old_norse_runic"] = "auto",
    planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None,
    canonical_name_or_hebrew: str | None = None,
    allow_custom_hebrew: StrictBool = False,
    gematria_mode: Literal["standard", "gadol"] = "standard",
    sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet"] = "hermetic_kamea_path",
    include_hebrew_header_strokes: StrictBool = True,
    verified_lemmas: list[str] | None = None,
    futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark"] = "younger_long_branch",
    render_mode: Literal["inscription", "historical_ligature", "coaxial_stave"] = "historical_ligature",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    preserve_repeats: StrictBool = True,
    order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order",
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
    ornament_crosses: StrictBool = True,
    include_reverse_agla: StrictBool = True,
    animated: StrictBool = True,
    theme: Literal["parchment", "monochrome"] = "parchment",
    speed_px_per_sec: StrictNum = 260.0,
    stroke_gap_sec: StrictNum = 0.06,
    show_stroke_numbers: StrictBool = True,
    show_direction_arrows: StrictBool = True,
    export_gcode: StrictBool = False,
    target_width_mm: StrictNum = 80.0,
    machine_profile: Literal["plotter_pen", "laser_single_line", "cnc_vcarve"] = "plotter_pen",
    back_orientation: Literal["flip_direct_engrave", "mirror_through_substrate"] = "flip_direct_engrave",
) -> dict[str, Any]:
    """Render zero-CDN arc-length constant-speed CSS animated Ritual Ductus SVG + optional order-preserving G-code/DXF/HPGL (Tool #25)."""
    import math as _math
    from mcp_server.engines.render_ductus_animation import render_ductus_animation_svg

    speed_px_per_sec = _check_finite_float("speed_px_per_sec", speed_px_per_sec)
    stroke_gap_sec = _check_finite_float("stroke_gap_sec", stroke_gap_sec)
    if not isinstance(export_gcode, bool):
        raise ValueError(f"export_gcode 必须为 bool，收到 {export_gcode!r}")
    if isinstance(target_width_mm, bool) or not isinstance(target_width_mm, (int, float)) or not _math.isfinite(float(target_width_mm)):
        raise ValueError(f"target_width_mm 必须为有限数值（禁止 bool），收到 {target_width_mm!r}")
    target_width_f = float(target_width_mm)
    if not (20.0 <= target_width_f <= 300.0):
        raise ValueError(f"target_width_mm 必须位于 [20.0, 300.0] mm，收到 {target_width_f}")

    compiled = compile_ritual_stroke_program(
        tradition=tradition,
        entity_id=entity_id,
        tradition_mode=tradition_mode,
        planet=planet,
        canonical_name_or_hebrew=canonical_name_or_hebrew,
        allow_custom_hebrew=allow_custom_hebrew,
        gematria_mode=gematria_mode,
        sigil_style=sigil_style,
        include_hebrew_header_strokes=include_hebrew_header_strokes,
        verified_lemmas=verified_lemmas,
        futhark_variant=futhark_variant,
        render_mode=render_mode,
        writing_direction=writing_direction,
        twig_ductus_mode=twig_ductus_mode,
        preserve_repeats=preserve_repeats,
        order_mode=order_mode,
        edition_variant=edition_variant,
        ornament_crosses=ornament_crosses,
        include_reverse_agla=include_reverse_agla,
        write_ir_json=True,
        include_full_program=True,
    )
    prog = compiled["program"]
    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", prog["entity_id"]).strip("_")
    render_sig = {
        "ir_sha": compiled["stroke_ir_sha256"],
        "animated": animated,
        "theme": theme,
        "speed_px_per_sec": speed_px_per_sec,
        "stroke_gap_sec": stroke_gap_sec,
        "show_stroke_numbers": show_stroke_numbers,
        "show_direction_arrows": show_direction_arrows,
    }
    rhash = hashlib.sha256(json.dumps(render_sig, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    ductus_dir = OUTPUT_SVG_DIR / "ductus_svg"
    ductus_dir.mkdir(parents=True, exist_ok=True)
    out_svg = ductus_dir / f"{slug}_{rhash}.ductus.svg"

    _svg_str, audit = render_ductus_animation_svg(
        prog,
        out_path=out_svg,
        animated=animated,
        show_stroke_numbers=show_stroke_numbers,
        show_direction_arrows=show_direction_arrows,
        speed_px_per_sec=speed_px_per_sec,
        stroke_gap_sec=stroke_gap_sec,
        theme=theme,
    )
    res: dict[str, Any] = {
        "entity_id": compiled["entity_id"],
        "tradition_id": compiled["tradition_id"],
        "resolved_mode": compiled["resolved_mode"],
        "order_mode": compiled["order_mode"],
        "svg_path": str(out_svg),
        "svg_sha256_prefix": _svg_fingerprint(out_svg),
        "stroke_ir_path": compiled["stroke_ir_path"],
        "stroke_ir_sha256": compiled["stroke_ir_sha256"],
        "phase_count": compiled["phase_count"],
        "total_strokes": audit["stroke_count"],
        "total_duration_sec": audit["total_duration_sec"],
        "theme": theme,
        "animated": animated,
        "badges_rendered": audit["badge_count"],
        "badges_auto_thinned": audit["badges_auto_thinned"],
        "zero_external_urls_verified": True,
    }
    if export_gcode:
        fab_sig = hashlib.sha256(json.dumps({
            "ir_sha": compiled["stroke_ir_sha256"],
            "target_width_mm": target_width_f,
            "machine_profile": machine_profile,
            "back_orientation": back_orientation,
        }, sort_keys=True).encode("utf-8")).hexdigest()[:10]
        fab_res = _load_export_fabrication().export_single_stroke_fabrication(
            stroke_program=prog,
            target_width_mm=target_width_f,
            machine_profile=machine_profile,
            back_orientation=back_orientation,
            out_dir=OUTPUT_SVG_DIR / "fabrication",
            slug=f"{slug}_{fab_sig}",
        )
        res["fabrication"] = {
            "dxf_path": fab_res["dxf_path"],
            "gcode_path": fab_res["gcode_path"],
            "hpgl_path": fab_res["hpgl_path"],
            "audit_path": fab_res["audit_path"],
            "audit": fab_res["audit"],
        }
    return res


def resource_canon_inventory() -> str: return json.dumps(get_canon_inventory(), ensure_ascii=False, indent=2)
def resource_canon_witnesses() -> str: return json.dumps(get_canon_inventory()["witnesses"], ensure_ascii=False, indent=2)
def resource_canon_traditions() -> str: return json.dumps(get_canon_inventory()["traditions"], ensure_ascii=False, indent=2)
def resource_canon_certifications() -> str: return json.dumps(get_canon_inventory()["tradition_certifications"], ensure_ascii=False, indent=2)
def ritual_sigil_workflow(user_wish: str, tradition: str = "auto", location_hint: str = "") -> str:
    return f"请严格按确定性规程响应用户愿望「{user_wish}」（偏好体系：{tradition}；地点：{location_hint or '未提供'}），先调 plan_ritual_from_intent 再调单体系渲染器。"

ALL_TOOLS = [get_canon_inventory, plan_ritual_from_intent, evaluate_classical_election, find_next_electional_windows, search_lunar_mansions, lookup_agrippa_kamea, render_agrippa_kamea_svg, search_solomon_pentacles, render_solomon_pentacle_svg, query_and_render_enochian, verify_old_norse_lexicon, render_old_norse_runic_svg, export_fabrication_bundle, compute_and_search_gematria, lookup_solomon_book2_rituals, lookup_agrippa_scales_and_alphabets, search_picatrix_decans_and_stars, evaluate_behenian_star_election, render_behenian_star_sigil_svg, search_runic_canon_corpus, render_bindrune_svg, query_enochian_keys_and_lexicon, query_and_render_heptarchia, compile_ritual_stroke_program, render_ritual_ductus_svg]

def build_mcp_app():
    app = sdk_used = None
    for mod_path, cls_name in (("mcp.server", "MCPServer"), ("mcp.server.mcpserver", "MCPServer"), ("fastmcp", "FastMCP"), ("mcp.server.fastmcp", "FastMCP")):
        try:
            app = getattr(__import__(mod_path, fromlist=[cls_name]), cls_name)("hermetic-canon-mcp", instructions=SERVER_INSTRUCTIONS)
            sdk_used = f"{mod_path}.{cls_name}"; break
        except (ImportError, AttributeError): continue
    if app is None: return None, None
    for fn in ALL_TOOLS: app.tool()(fn)
    app.resource("canon://inventory")(resource_canon_inventory)
    app.resource("canon://witnesses")(resource_canon_witnesses)
    app.resource("canon://traditions")(resource_canon_traditions)
    app.resource("canon://certifications")(resource_canon_certifications)
    app.prompt()(ritual_sigil_workflow)
    return app, sdk_used

mcp, MCP_SDK_USED = build_mcp_app()


def main() -> None:
    if mcp is None:
        print("[hermetic-canon-mcp] 错误：未安装 mcp 或 fastmcp", file=sys.stderr); sys.exit(1)
    print(f"[hermetic-canon-mcp] SDK={MCP_SDK_USED} | DB={CANON_DB_PATH} | OUT={OUTPUT_SVG_DIR}", file=sys.stderr)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
