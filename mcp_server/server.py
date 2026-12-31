"""Hermetic Canon Unified Anti-Hallucination MCP Server (v6.0.0 / 3.0.0): 45 Tools + 7 Resources + 1 Prompt."""
import argparse, datetime as dt, hashlib, inspect, json, lzma, math, os, re, sqlite3, sys, urllib.parse, urllib.request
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

CANON_RELEASE_TAG = "v6.0.0"
PACKAGE_VERSION = "3.0.0"
DEFAULT_RELEASE_DB_XZ_URL = (
    f"https://github.com/deepseekmaid/hermetic-canon-db/releases/download/"
    f"{CANON_RELEASE_TAG}/hermetic-canon-db-{CANON_RELEASE_TAG}-canon.sqlite.xz"
)
_HTTP_USER_AGENT = (
    "Mozilla/5.0 (compatible; Google-Agent; "
    "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
)

_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()


def get_xdg_cache_db_path() -> Path:
    xdg_raw = os.getenv("XDG_CACHE_HOME", "").strip()
    cache_root = Path(xdg_raw).expanduser() if xdg_raw else (Path.home() / ".cache")
    return (cache_root / "hermetic-canon-db" / CANON_RELEASE_TAG / "canon.sqlite").resolve()


def resolve_canon_db_path() -> Path:
    """Resolve CANON_DB_PATH in strict 4-tier priority without ever pointing into site-packages/."""
    env_raw = os.getenv("HERMETIC_CANON_DB", "").strip()
    if env_raw:
        return Path(env_raw).expanduser().resolve()
    local_dist = (_DEFAULT_BASE_DIR / "dist" / "canon.sqlite").resolve()
    if local_dist.is_file():
        return local_dist
    cached_db = get_xdg_cache_db_path()
    if cached_db.is_file():
        return cached_db
    return local_dist


CANON_DB_PATH = resolve_canon_db_path()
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
SERVER_INSTRUCTIONS = "Hermetic Canon MCP v6.0.0 (3.0.0)：严守九大体系单体系隔离、零心算、只读数据库（68 核心表 / 31 见证源）、去 AGPL-3.0 多后端古典星历与星占土占耦合、跨体系原典语义编译、全链路文献溯源、逐笔仪轨动画、SEP-1865 交互式 MCP Apps、离线 SQLite-WASM 全库工作台与 2D/KiCad PCB/3D 水密 STL 制造级导出。"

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
    render_kabbalah_svg as kab_render,
    render_geomancy_svg as geo_render,
    render_alchemy_svg as alch_render,
    render_pgm_svg as pgm_render,
)
from mcp_server.greek_isopsephy import VALID_SCHEMA_KINDS, compute_greek_isopsephy, generate_pgm_schema_grid
from mcp_server.geomancy_engine import cast_geomantic_chart, project_astronomical_geomancy_chart
from mcp_server.mcp_apps_ui import (
    MCP_APP_MIME_TYPE,
    TOOL_UI_RESOURCE_MAP,
    UI_RESOURCES,
    build_sep1865_tool_meta,
)

def _load_export_fabrication():
    """Lazy-load 2D DXF/PDF fabrication engine so core MCP server runs without optional [fabrication] deps."""
    try:
        from mcp_server.engines import export_fabrication as _fab_mod
        return _fab_mod
    except ImportError as exc:
        raise RuntimeError(
            "制造导出功能需要可选依赖 [fabrication]（ezdxf / reportlab / fonttools / uharfbuzz / shapely）。"
            "请运行 `pip install '.[fabrication]'` 后重试。"
        ) from exc


def _load_export_kicad_pcb():
    """Lazy-load KiCad PCB & RS-274X Gerber fabrication engine without requiring optional [fabrication] deps at server startup."""
    try:
        from mcp_server.engines import export_kicad_pcb as _pcb_mod
        return _pcb_mod
    except ImportError as exc:
        raise RuntimeError(
            "KiCad PCB 与 Gerber 导出需要可选依赖 [fabrication]（ezdxf / reportlab / fonttools / uharfbuzz / shapely）。"
            "请运行 `pip install '.[fabrication]'` 后重试。"
        ) from exc


def _load_export_stl_3d():
    """Lazy-load 3D watertight 2-manifold STL fabrication engine without requiring optional [fabrication] deps at server startup."""
    try:
        from mcp_server.engines import export_stl_3d as _stl_mod
        return _stl_mod
    except ImportError as exc:
        raise RuntimeError(
            "3D 水密 STL 浮雕与火漆印章导出需要可选依赖 [fabrication]（ezdxf / reportlab / fonttools / uharfbuzz / shapely）。"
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

_VALID_PLANETS_7 = ("saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon")

def _check_lat_lon_pair(latitude: Any, longitude: Any, allow_none: bool = True) -> tuple[float | None, float | None]:
    if latitude is None and longitude is None:
        if allow_none:
            return None, None
        raise ValueError("latitude 与 longitude 不能为空")
    if (latitude is None) != (longitude is None):
        raise ValueError("latitude 与 longitude 必须同时提供或同时为 None")
    lat_f = _check_finite_float("latitude", latitude)
    lon_f = _check_finite_float("longitude", longitude)
    assert lat_f is not None and lon_f is not None
    if not (-90.0 <= lat_f <= 90.0):
        raise ValueError(f"纬度越界 (latitude 有效范围 -90..90): {lat_f}")
    if not (-180.0 <= lon_f <= 180.0):
        raise ValueError(f"经度越界 (longitude 有效范围 -180..180): {lon_f}")
    return lat_f, lon_f

def _escape_like(raw: str) -> str:
    return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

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
    """Return read-only canon database inventory, witness metadata, and 9-tradition certification tiers."""
    conn = _ro_conn()
    try:
        meta = dict(conn.execute("SELECT meta_key, meta_value FROM build_metadata").fetchall())
        traditions = [{"tradition_id": r[0], "name": r[1], "era": r[2], "languages": r[3]} for r in conn.execute("SELECT tradition_id, display_name, historical_era, primary_language FROM traditions").fetchall()]
        witnesses = [{"witness_id": r[0], "title": r[1], "license": r[2], "identifier": r[3]} for r in conn.execute("SELECT witness_id, work_title, license, identifier FROM witnesses").fetchall()]
        certs = _fetch_certifications(conn)
        smoke_warnings = [f"{k} = {v}" for k, v in meta.items() if "smoke" in str(v).lower()] + [f"tradition:{c['tradition_id']} = smoke_fixture" for c in certs if c["certification_tier"] == "smoke_fixture"]
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%'").fetchall()}
        w6b: dict[str, Any] = {"core_table_count": len(tables), "witness_count": len(witnesses)}
        for w6c_tbl in ("kabbalah_sephiroth_10", "kabbalah_tree_paths_22", "solomon_book1_chapters", "solomon_manuscript_variants", "enochian_watchtower_hierarchy", "enochian_loagaeth_leaves", "enochian_governor_geography_91", "agrippa_natural_correspondences", "agrippa_planetary_seals_and_characters", "picatrix_planetary_images", "picatrix_planetary_petitions", "behenian_hermes_latin_concordance", "geomancy_court_triads_128", "alchemy_decknamen_concordance", "alchemy_atalanta_emblems_50"):
            if w6c_tbl in tables:
                w6b[w6c_tbl] = conn.execute(f"SELECT COUNT(*) FROM {w6c_tbl}").fetchone()[0]
        if "pgm_homeromanteion_216" in tables:
            h_tot = conn.execute("SELECT COUNT(*) FROM pgm_homeromanteion_216").fetchone()[0]
            h_ext = conn.execute("SELECT COUNT(*) FROM pgm_homeromanteion_216 WHERE attestation_status != 'papyrus_lacuna'").fetchone()[0]
            w6b["pgm_homeromanteion_216"] = {"total_throws": h_tot, "extant_hexameters": h_ext, "papyrus_lacunae": h_tot - h_ext}
        if "pgm_papyri_texts" in tables:
            p_tot = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts").fetchone()[0]
            p_sm = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts WHERE pgm_id LIKE 'Suppl.Mag.%'").fetchone()[0]
            w6b["pgm_papyri_texts"] = {"total_units": p_tot, "supplementum_magicum_units": p_sm}
        if "pgm_coptic_magical_texts" in tables:
            c_tot = conn.execute("SELECT COUNT(*) FROM pgm_coptic_magical_texts").fetchone()[0]
            w6b["pgm_coptic_magical_texts"] = {"total_texts": c_tot, "table_license_boundary": "ODbL-1.0 (strictly isolated to pgm_coptic_magical_texts)"}
        if "old_norse_rune_poems" in tables:
            w6b["old_norse_rune_poems"] = {"total_stanzas": conn.execute("SELECT COUNT(*) FROM old_norse_rune_poems").fetchone()[0]}
        if "old_norse_runic_inscriptions" in tables:
            i_tot = conn.execute("SELECT COUNT(*) FROM old_norse_runic_inscriptions").fetchone()[0]
            cols_i = {r[1] for r in conn.execute("PRAGMA table_info(old_norse_runic_inscriptions)").fetchall()}
            i_coords = conn.execute("SELECT COUNT(*) FROM old_norse_runic_inscriptions WHERE latitude IS NOT NULL AND longitude IS NOT NULL").fetchone()[0] if "latitude" in cols_i else 0
            w6b["old_norse_runic_inscriptions"] = {"total_inscriptions": i_tot, "with_wgs84_coordinates": i_coords}
        return {"canon_db_path": str(CANON_DB_PATH), "read_only_enforced": True, "build_metadata": meta, "tradition_certifications": certs, "smoke_fixture_warnings": list(dict.fromkeys(smoke_warnings)), "traditions": traditions, "witnesses": witnesses, "corpus_highlights": w6b}
    finally:
        conn.close()

_VALID_HOUSE_SYSTEMS = ("whole_sign", "alcabitius", "regiomontanus")
_VALID_EPHEMERIS_BACKENDS = ("auto", "astronomy_engine", "skyfield_jpl", "swisseph")


def evaluate_classical_election(
    target_planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"],
    latitude: StrictNum,
    longitude: StrictNum,
    utc_iso: str | None = None,
    purpose_keyword: str | None = None,
    purpose_keywords: list[str] | None = None,
    forbid_malefic_houses: StrictBool = False,
    house_system: Literal["whole_sign", "alcabitius", "regiomontanus"] = "whole_sign",
    ephemeris_backend: Literal["auto", "astronomy_engine", "skyfield_jpl", "swisseph"] = "auto",
) -> dict[str, Any]:
    """Evaluate classical planetary electional 5-level essential dignities, Almuten, Arabic lots, antiscia, planetary hour, lunar mansion, and Whole-Sign/Alcabitius/Regiomontanus houses."""
    if target_planet not in _VALID_PLANETS_7:
        raise ValueError(f"非法 target_planet={target_planet!r}")
    if not isinstance(forbid_malefic_houses, bool):
        raise ValueError("forbid_malefic_houses 必须为布尔值")
    if house_system not in _VALID_HOUSE_SYSTEMS:
        raise ValueError(f"非法 house_system={house_system!r}")
    if ephemeris_backend not in _VALID_EPHEMERIS_BACKENDS:
        raise ValueError(f"非法 ephemeris_backend={ephemeris_backend!r}")
    latitude, longitude = _check_lat_lon_pair(latitude, longitude, allow_none=False)
    return evaluate_election(
        CANON_DB_PATH,
        target_planet,
        latitude,
        longitude,
        _parse_utc(utc_iso),
        purpose_keyword=purpose_keyword,
        purpose_keywords=purpose_keywords,
        forbid_malefic_houses=forbid_malefic_houses,
        house_system=house_system,
        ephemeris_backend=ephemeris_backend,
    )


def find_next_electional_windows(
    target_planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"],
    latitude: StrictNum,
    longitude: StrictNum,
    start_utc_iso: str | None = None,
    horizon_days: StrictInt = 14,
    require_planetary_day: StrictBool = False,
    max_results: StrictInt = 5,
    purpose_keyword: str | None = None,
    purpose_keywords: list[str] | None = None,
    forbid_malefic_houses: StrictBool = False,
    house_system: Literal["whole_sign", "alcabitius", "regiomontanus"] = "whole_sign",
    ephemeris_backend: Literal["auto", "astronomy_engine", "skyfield_jpl", "swisseph"] = "auto",
) -> dict[str, Any]:
    """Search upcoming classical electional windows for a target planet across Whole-Sign, Alcabitius, or Regiomontanus houses within a bounded day horizon."""
    if target_planet not in _VALID_PLANETS_7:
        raise ValueError(f"非法 target_planet={target_planet!r}")
    if not isinstance(require_planetary_day, bool) or not isinstance(forbid_malefic_houses, bool):
        raise ValueError("require_planetary_day / forbid_malefic_houses 必须为布尔值")
    if house_system not in _VALID_HOUSE_SYSTEMS:
        raise ValueError(f"非法 house_system={house_system!r}")
    if ephemeris_backend not in _VALID_EPHEMERIS_BACKENDS:
        raise ValueError(f"非法 ephemeris_backend={ephemeris_backend!r}")
    latitude, longitude = _check_lat_lon_pair(latitude, longitude, allow_none=False)
    horizon_days = _check_strict_int("horizon_days", horizon_days, lo=1, hi=366)
    max_results = _check_strict_int("max_results", max_results, lo=1, hi=50)
    windows = search_next_windows(
        CANON_DB_PATH,
        target_planet,
        latitude,
        longitude,
        _parse_utc(start_utc_iso),
        horizon_days,
        require_planetary_day,
        max_results,
        purpose_keyword=purpose_keyword,
        purpose_keywords=purpose_keywords,
        forbid_malefic_houses=forbid_malefic_houses,
        house_system=house_system,
        ephemeris_backend=ephemeris_backend,
    )
    resolved_backend = windows[0]["ephemeris_backend"] if windows else ("astronomy_engine" if ephemeris_backend == "auto" else ephemeris_backend)
    return {
        "target_planet": target_planet,
        "house_system": house_system,
        "ephemeris_backend": resolved_backend,
        "require_planetary_day": require_planetary_day,
        "forbid_malefic_houses": forbid_malefic_houses,
        "horizon_days": horizon_days,
        "matched_windows_count": len(windows),
        "windows": windows,
    }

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

def render_agrippa_kamea_svg(planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"], canonical_name_or_hebrew: str, allow_custom_hebrew: StrictBool = False, gematria_mode: Literal["standard", "gadol"] = "standard", latitude: StrictNum | None = None, longitude: StrictNum | None = None, utc_iso: str | None = None, outline_text: StrictBool = False, sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet", "woodcut_1533_seal_and_character"] = "hermetic_kamea_path", emit_stroke_ir: StrictBool = False) -> dict[str, Any]:
    """Render deterministic Agrippa 1533 planetary Kamea sigil SVG (hermetic_kamea_path, agrippa_ringlet, or woodcut_1533_seal_and_character pairing Book II Ch. 22 woodcut planetary seals & characters) with optional text outlining and Ritual Stroke IR."""
    if planet not in _VALID_PLANETS_7:
        raise ValueError(f"非法 planet={planet!r}")
    if sigil_style not in ("hermetic_kamea_path", "agrippa_ringlet", "woodcut_1533_seal_and_character"):
        raise ValueError(f"非法 sigil_style={sigil_style!r}")
    latitude, longitude = _check_lat_lon_pair(latitude, longitude, allow_none=True)
    if not isinstance(emit_stroke_ir, bool):
        raise ValueError("emit_stroke_ir 必须为布尔值")
    ev = evaluate_election(CANON_DB_PATH, planet, latitude, longitude, _parse_utc(utc_iso)) if (latitude is not None and longitude is not None) else None
    res = render_agrippa_kamea(CANON_DB_PATH, planet, canonical_name_or_hebrew, OUTPUT_SVG_DIR, allow_custom_hebrew, gematria_mode=gematria_mode, election_audit=ev, outline_text=outline_text, filename_suffix="_outlined" if outline_text else "", sigil_style=sigil_style, emit_stroke_ir=emit_stroke_ir)
    res["svg_sha256_prefix"] = _svg_fingerprint(Path(res["svg_path"])); return res

def search_solomon_pentacles(planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None, keyword: str | None = None) -> dict[str, Any]:
    """Search the 44 Key of Solomon (Mathers 1889) planetary pentacles by planet or keyword."""
    if planet is not None and planet not in _VALID_PLANETS_7:
        raise ValueError(f"非法 planet={planet!r}（仅支持 {_VALID_PLANETS_7}）")
    conn = _ro_conn()
    try:
        sql, params = "SELECT entity_id, planet, pentacle_number, mathers_plate, mathers_figure, traditional_purpose, geometry_archetype, inner_geometry_fidelity, locator, plate_verification_json FROM solomon_pentacles WHERE 1=1", []
        if planet: sql += " AND planet = ?"; params.append(planet)
        if keyword:
            esc_kw = f"%{_escape_like(keyword)}%"
            sql += " AND (traditional_purpose LIKE ? ESCAPE '\\' OR orthography_note LIKE ? ESCAPE '\\')"
            params.extend([esc_kw, esc_kw])
        sql += " ORDER BY mathers_figure ASC"
        items = [{"entity_id": r[0], "planet": r[1], "pentacle_number": r[2], "plate": r[3], "figure": r[4], "purpose": r[5], "geometry_archetype": r[6], "inner_geometry_fidelity": r[7], "locator": r[8], "plate_verification": json.loads(r[9]) if r[9] else {}} for r in conn.execute(sql, params).fetchall()]
        return {"tradition_id": "solomon_clavicula_1889", "count": len(items), "pentacles": items}
    finally:
        conn.close()

def render_solomon_pentacle_svg(entity_id: str, latitude: StrictNum | None = None, longitude: StrictNum | None = None, utc_iso: str | None = None, outline_text: StrictBool = False, emit_stroke_ir: StrictBool = False) -> dict[str, Any]:
    """Render an exact-plate Key of Solomon pentacle SVG with optional WLC text outlining and Ritual Stroke IR."""
    latitude, longitude = _check_lat_lon_pair(latitude, longitude, allow_none=True)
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

def query_and_render_enochian(mode: Literal["watchtower", "diff_recensions", "great_table_governors", "sigillum_dei_aemeth"], recension: Literal["1584_original", "1587_raphael_recensed"] = "1587_raphael_recensed", tower: Literal["air", "water", "earth", "fire"] = "air", trace_mode: str = "king_and_seniors", use_canonical_21: StrictBool = False, include_post_1888_synthesis: StrictBool = False, aethyr: str | None = None, governor: str | None = None, all_tiling: StrictBool = False, allow_empty_traces: StrictBool = False, trace_god_names: StrictBool = False, seal_only: StrictBool = False, theme: Literal["wax_parchment", "monochrome_engraving"] = "wax_parchment", upright_bottom: StrictBool = False, outline_text: StrictBool = False, ornament_crosses: StrictBool = True, edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text", with_manuscript_header: StrictBool = False, render_reverse_agla: StrictBool = False, emit_stroke_ir: StrictBool = False, order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order") -> dict[str, Any]:
    """Query and render John Dee Enochian Watchtowers, Great Table governors, recension diffs, or Sigillum Dei Aemeth."""
    if mode not in ("watchtower", "diff_recensions", "great_table_governors", "sigillum_dei_aemeth"):
        raise ValueError(f"非法 mode={mode!r}（仅支持 watchtower / diff_recensions / great_table_governors / sigillum_dei_aemeth）")
    if recension not in ("1584_original", "1587_raphael_recensed"):
        raise ValueError(f"非法 recension={recension!r}（仅支持 1584_original / 1587_raphael_recensed）")
    if tower not in ("air", "water", "earth", "fire"):
        raise ValueError(f"非法 tower={tower!r}（仅支持 air / water / earth / fire）")
    if not isinstance(emit_stroke_ir, bool) or not isinstance(include_post_1888_synthesis, bool):
        raise ValueError("emit_stroke_ir / include_post_1888_synthesis 必须为布尔值")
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
        hierarchy = enoch_extract.extract_hierarchy_from_grid(
            grid, u_row, tower, recension, patched, status,
            enoch_extract.fetch_watchtower_provenance(CANON_DB_PATH, tower, recension),
            include_post_1888_synthesis=include_post_1888_synthesis,
        )
        gd_tag = "_with_gd1888" if include_post_1888_synthesis else ""
        stem = f"watchtower_{tower}_{recension}_{trace_mode.replace(':', '_')}{gd_tag}"
        svg_p, aud_p = OUTPUT_SVG_DIR / f"{stem}.svg", OUTPUT_SVG_DIR / f"{stem}.audit.json"
        svg_p.write_text(enoch_wt_render.build_watchtower_svg(grid, hierarchy, patched, trace_mode), encoding="utf-8", newline="\n")
        aud_p.write_text(json.dumps(hierarchy, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        wt_out: dict[str, Any] = {
            "mode": mode,
            "recension": recension,
            "tower": tower,
            "lineage_provenance": hierarchy["lineage_provenance"],
            "post_1888_synthesis_included": hierarchy["post_1888_synthesis_included"],
            "data_status": status,
            "witness_id": hierarchy["witness_id"],
            "witness_ids": hierarchy["witness_ids"],
            "tablet_of_union_row": hierarchy["tablet_of_union_row"],
            "three_holy_names": hierarchy["three_holy_names"],
            "king": hierarchy["king"]["name"],
            "king_detail": hierarchy["king"],
            "seniors": [s["name"] for s in hierarchy["seniors"]],
            "seniors_detail": hierarchy["seniors"],
            "subquadrants": hierarchy["subquadrants"],
            "svg_path": str(svg_p),
            "audit_path": str(aud_p),
            "svg_sha256_prefix": _svg_fingerprint(svg_p),
        }
        if include_post_1888_synthesis and "post_1888_synthesis_note" in hierarchy:
            wt_out["post_1888_synthesis_note"] = hierarchy["post_1888_synthesis_note"]
        return wt_out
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
    if search_by not in ("exact_lemma", "english_meaning_fts"):
        raise ValueError(f"非法 search_by={search_by!r}（仅支持 exact_lemma / english_meaning_fts）")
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

def render_old_norse_runic_svg(verified_lemmas: list[str], futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark", "medieval_futhork"] = "younger_long_branch", outline_text: StrictBool = False, writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr", twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut", preserve_repeats: StrictBool = False, distinguish_nasal_ass: StrictBool = False, emit_stroke_ir: StrictBool = False) -> dict[str, Any]:
    """Transliterate Zoëga-verified Old Norse lemmas (including Medieval Dotted Runes Stungnar Rúnir & optional nasal áss distinction) and render deterministic Runic inscription SVG + optional Stroke IR."""
    if not isinstance(preserve_repeats, bool) or not isinstance(emit_stroke_ir, bool) or not isinstance(distinguish_nasal_ass, bool):
        raise ValueError("preserve_repeats / distinguish_nasal_ass / emit_stroke_ir 必须为布尔值")
    res = verify_and_render_runes(CANON_DB_PATH, verified_lemmas, OUTPUT_SVG_DIR, futhark_variant, outline_text=outline_text, filename_suffix="_outlined" if outline_text else "", writing_direction=writing_direction, twig_ductus_mode=twig_ductus_mode, preserve_repeats=preserve_repeats, distinguish_nasal_ass=distinguish_nasal_ass, emit_stroke_ir=emit_stroke_ir)
    res["svg_sha256_prefix"] = _svg_fingerprint(Path(res["svg_path"])); return res

def plan_ritual_from_intent(intent_keywords: list[str], preferred_tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic", "kabbalah_sefer_yetzirah", "medieval_geomancy", "renaissance_alchemy", "pgm_ancient_papyri"] = "auto", target_planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None, latitude: StrictNum | None = None, longitude: StrictNum | None = None, utc_iso: str | None = None, forbid_malefic_houses: StrictBool = False, entity_role_preference: Literal["auto", "intelligence", "spirit"] = "auto") -> dict[str, Any]:
    """Compile a cross-tradition canonical semantic plan with per-tradition isolation and recommended Stroke IR calls."""
    latitude, longitude = _check_lat_lon_pair(latitude, longitude, allow_none=True)
    if target_planet is not None and target_planet not in _VALID_PLANETS_7:
        raise ValueError(f"非法 target_planet={target_planet!r}")
    if not intent_keywords: raise ValueError("intent_keywords 不能为空")
    norm_keywords = normalize_purpose_keywords(purpose_keywords=intent_keywords)
    planet = target_planet or _infer_planet_from_keywords(intent_keywords + norm_keywords)
    inv = get_canon_inventory(); cert_map = {c["tradition_id"]: c["certification_tier"] for c in inv.get("tradition_certifications", [])}
    plan: dict[str, Any] = {"inferred_planet": planet, "raw_intent_keywords": intent_keywords, "normalized_english_keywords": norm_keywords, "preferred_tradition": preferred_tradition, "tradition_certifications": cert_map, "smoke_fixture_warnings": inv["smoke_fixture_warnings"], "candidates_by_tradition": {}}
    want = {"agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic", "kabbalah_sefer_yetzirah", "medieval_geomancy", "renaissance_alchemy", "pgm_ancient_papyri"} if preferred_tradition == "auto" else {preferred_tradition}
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
    if "kabbalah_sefer_yetzirah" in want:
        conn_k = _ro_conn()
        try:
            dbl_rows = conn_k.execute(
                "SELECT hebrew_letter, letter_name, gra_recension_json, saadia_recension_json, short_recension_json "
                "FROM kabbalah_letter_correspondences WHERE letter_class = 'double_7' ORDER BY letter_index"
            ).fetchall()
            matched_doubles = [
                {
                    "hebrew_letter": r[0],
                    "letter_name": r[1],
                    "gra_planet": json.loads(r[2]).get("planet"),
                    "saadia_short_planet": json.loads(r[3]).get("planet"),
                }
                for r in dbl_rows
                if planet.lower() in (r[2] + " " + r[3]).lower()
            ]
            shem_sample = [
                {"name_index": r[0], "orthographic_triplet": r[1], "psalm_osis_id": r[2]}
                for r in conn_k.execute(
                    "SELECT name_index, orthographic_triplet, psalm_osis_id FROM kabbalah_shem_72_names ORDER BY name_index LIMIT 3"
                ).fetchall()
            ]
        finally:
            conn_k.close()
        plan["candidates_by_tradition"]["kabbalah_sefer_yetzirah"] = {
            "certification_tier": cert_map.get("kabbalah_sefer_yetzirah"),
            "planet": planet,
            "planetary_double_letters": matched_doubles,
            "shem_72_sample": shem_sample,
            "available_diagrams": ["231_gates_k22", "shem_72_wheel"],
            "next_tool": "derive_kabbalah_shem_72_and_temurah",
        }
    if "medieval_geomancy" in want:
        conn_g = _ro_conn()
        try:
            g_figs = [
                {"figure_id": r[0], "latin_name": r[1], "element": r[2], "planet": r[3], "can_be_judge": bool(r[4])}
                for r in conn_g.execute(
                    "SELECT figure_id, latin_name, element, planet, can_be_judge FROM geomancy_figures_16 WHERE LOWER(planet) = LOWER(?) ORDER BY figure_id",
                    (planet,),
                ).fetchall()
            ]
        finally:
            conn_g.close()
        plan["candidates_by_tradition"]["medieval_geomancy"] = {
            "certification_tier": cert_map.get("medieval_geomancy"),
            "planet": planet,
            "planetary_figures": g_figs,
            "available_diagrams": ["shield_chart", "house_chart", "figures_16_reference"],
            "next_tool": "cast_geomancy_chart",
        }
    if "renaissance_alchemy" in want:
        conn_a = _ro_conn()
        try:
            a_metals = [
                {"symbol_id": r[0], "codepoint": r[1], "char": r[2], "english_name": r[3], "latin_name": r[4], "agrippa_planet": r[5]}
                for r in conn_a.execute(
                    "SELECT symbol_id, codepoint, char, english_name, latin_name, agrippa_planet "
                    "FROM alchemy_symbols_123 WHERE agrippa_planet = ? ORDER BY codepoint",
                    (planet,),
                ).fetchall()
            ]
            a_ops = [
                {"operation_id": r[0], "gate_order": r[1], "english_name": r[2], "chinese_name": r[3]}
                for r in conn_a.execute(
                    "SELECT operation_id, gate_order, english_name, chinese_name FROM alchemy_operations_12 ORDER BY gate_order LIMIT 3"
                ).fetchall()
            ]
        finally:
            conn_a.close()
        plan["candidates_by_tradition"]["renaissance_alchemy"] = {
            "certification_tier": cert_map.get("renaissance_alchemy"),
            "planet": planet,
            "planetary_metal_symbols": a_metals,
            "ripley_operations_sample": a_ops,
            "available_diagrams": ["seven_metals_tria_prima", "symbols_123_table", "symbol_plate"],
            "next_tool": "query_alchemy_lexicon_and_symbols",
        }
    if "pgm_ancient_papyri" in want:
        conn_p = _ro_conn()
        try:
            p_voces = [
                {"voces_id": r[0], "greek_formula": r[1], "transliteration": r[2], "isopsephy_value": r[3], "is_palindrome": bool(r[4])}
                for r in conn_p.execute(
                    "SELECT voces_id, greek_formula, transliteration, isopsephy_value, is_palindrome "
                    "FROM pgm_voces_magicae WHERE LOWER(associated_planet_or_deity) LIKE LOWER(?) ORDER BY isopsephy_value LIMIT 4",
                    (f"%{planet}%",),
                ).fetchall()
            ]
            if not p_voces:
                p_voces = [
                    {"voces_id": r[0], "greek_formula": r[1], "transliteration": r[2], "isopsephy_value": r[3], "is_palindrome": bool(r[4])}
                    for r in conn_p.execute(
                        "SELECT voces_id, greek_formula, transliteration, isopsephy_value, is_palindrome "
                        "FROM pgm_voces_magicae WHERE voces_id IN ('pgm:voces:abrasax', 'pgm:voces:iao', 'pgm:voces:ablanathanalba') ORDER BY voces_id"
                    ).fetchall()
                ]
            p_chars = [
                {"charakter_id": r[0], "name_en": r[1], "pgm_locator": r[2]}
                for r in conn_p.execute(
                    "SELECT charakter_id, name_en, pgm_locator FROM pgm_charakteres_catalog ORDER BY charakter_id LIMIT 4"
                ).fetchall()
            ]
        finally:
            conn_p.close()
        plan["candidates_by_tradition"]["pgm_ancient_papyri"] = {
            "certification_tier": cert_map.get("pgm_ancient_papyri"),
            "planet": planet,
            "voces_magicae_sample": p_voces,
            "charakteres_sample": p_chars,
            "available_diagrams": list(pgm_render.STANDARD_12_DIAGRAMS) + ["custom_schema"],
            "next_tool": "query_pgm_papyri_and_charakteres",
        }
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
    board_shape: Literal["auto", "circle", "rounded_rect"] = "auto",
    corner_radius_mm: StrictNum = 3.0,
) -> dict[str, Any]:
    """Export all-9-tradition (160 addressable plates: 100 baseline + 3 Tree of Life topologies + 7 agrippa:woodcut_1533:<planet> + 50 alchemy:atalanta_emblem:01..50) CNC/Laser DXF (R2010 mm, 0 TEXT) + 1:1 Print-Ready pure-vector PDF + .fab.audit.json with circle/rounded_rect boards and external tangent bail lug."""
    diameter_mm = _check_finite_float("diameter_mm", diameter_mm)
    bleed_mm = _check_finite_float("bleed_mm", bleed_mm)
    bail_hole_mm = _check_finite_float("bail_hole_mm", bail_hole_mm)
    chord_tol_mm = _check_finite_float("chord_tol_mm", chord_tol_mm)
    corner_radius_mm = _check_finite_float("corner_radius_mm", corner_radius_mm)
    if not isinstance(mirror_back, bool) or not isinstance(ornament_crosses, bool):
        raise ValueError("mirror_back / ornament_crosses 必须为布尔值")
    if board_shape not in ("auto", "circle", "rounded_rect"):
        raise ValueError(f"非法 board_shape={board_shape!r}")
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
        board_shape=board_shape,
        corner_radius_mm=corner_radius_mm,
    )


def compute_and_search_gematria(
    hebrew_text: str | None = None,
    target_value: StrictInt | None = None,
    mode: Literal[
        "standard", "gadol", "katan",
        "siduri", "siduri_sofit_27", "kidmi", "perati",
        "milui_av_72", "milui_sag_63", "milui_mah_45", "milui_ban_52",
    ] = "standard",
    search_scope: Literal["words", "verses", "both"] = "words",
    include_advanced: StrictBool = True,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """Zero-mental-math Hebrew Gematria calculator (standard/gadol/katan + siduri/kidmi/perati/aiq_beker/4-world Milui + Atbash/Albam) & WLC reverse index lookup."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 200):
        raise ValueError(f"limit 越界（必须在 1..200 内）: {limit!r}")
    if not isinstance(include_advanced, bool):
        raise ValueError("include_advanced 必须为布尔值")
    valid_modes = {
        "standard", "gadol", "katan",
        "siduri", "siduri_sofit_27", "kidmi", "perati",
        "milui_av_72", "milui_sag_63", "milui_mah_45", "milui_ban_52",
    }
    if mode not in valid_modes:
        raise ValueError(f"非法 Gematria 模式: {mode!r}")
    if search_scope not in ("words", "verses", "both"):
        raise ValueError(f"非法检索范围: {search_scope!r}")
    if target_value is not None and (isinstance(target_value, bool) or not isinstance(target_value, int) or target_value <= 0):
        raise ValueError(f"target_value 必须为正整数（禁止 bool）: {target_value!r}")
    if hebrew_text is None and target_value is None:
        raise ValueError("必须至少提供 hebrew_text 或 target_value 之一")

    calc = heb_gem.compute_hebrew_gematria(hebrew_text) if hebrew_text is not None else None
    adv_calc = heb_gem.compute_advanced_hebrew_gematria(hebrew_text) if (hebrew_text is not None and (include_advanced or mode not in ("standard", "gadol", "katan"))) else None
    if calc is not None and calc["letter_count"] == 0:
        raise ValueError(f"hebrew_text 未包含有效希伯来辅音字母: {hebrew_text!r}")
    if target_value is not None:
        val = target_value
    elif mode in ("standard", "gadol", "katan"):
        val = calc[mode]  # type: ignore[index]
    elif mode.startswith("milui_"):
        m_key = mode.removeprefix("milui_")
        val = adv_calc["milui_four_worlds"][m_key]["value"]  # type: ignore[index]
    else:
        val = adv_calc[mode]  # type: ignore[index]
    idx_mode = mode if mode in ("standard", "gadol", "katan") else "standard"
    col_w = {"standard": "standard_value", "gadol": "gadol_value", "katan": "katan_value"}[idx_mode]
    col_v = {"standard": "standard_total", "gadol": "gadol_total", "katan": "katan_total"}[idx_mode]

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
    out_g: dict[str, Any] = {
        "tradition_id": "solomon_clavicula_1889",
        "mode": mode,
        "wlc_index_column_mode": idx_mode,
        "target_value": val,
        "computed": calc,
        "matched_words_count": len(word_hits),
        "matched_words": word_hits,
        "matched_verses_count": len(verse_hits),
        "matched_verses": verse_hits,
    }
    if adv_calc is not None:
        out_g["advanced_gematria"] = adv_calc
    return out_g


def lookup_solomon_book2_rituals(
    category: str | None = None,
    keyword: str | None = None,
    entity_id: str | None = None,
    chapter_roman: str | None = None,
) -> dict[str, Any]:
    """Query complete 23-chapter Key of Solomon Book II consecrations & ritual procedures with dynamically joined WLC Hebrew verses."""
    conn = _ro_conn()
    try:
        sql = "SELECT entity_id, chapter_roman, category, title, planetary_correspondence, materials_json, procedure_summary, consecration_excerpt_en, witness_id, locator FROM solomon_book2_rituals WHERE 1=1"
        params: list[Any] = []
        if entity_id:
            sql += " AND entity_id = ?"; params.append(entity_id)
        if chapter_roman and chapter_roman.strip():
            sql += " AND UPPER(chapter_roman) = ?"; params.append(chapter_roman.strip().upper())
        if category:
            sql += " AND category = ?"; params.append(category)
        if keyword:
            esc_kw = f"%{_escape_like(keyword)}%"
            sql += " AND (title LIKE ? ESCAPE '\\' OR procedure_summary LIKE ? ESCAPE '\\' OR consecration_excerpt_en LIKE ? ESCAPE '\\' OR materials_json LIKE ? ESCAPE '\\')"
            params.extend([esc_kw] * 4)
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
    mode: Literal["decan", "behenian_star"] = "decan",
    zodiac_sign: Optional[str] = None,
    longitude_deg: Optional[StrictNum] = None,
    star_query: Optional[str] = None,
    limit: StrictInt = 36,
) -> dict[str, Any]:
    """查询 Picatrix 36 旬一手拉丁原典（Liber II Cap. XI）或 15 颗贝赫尼恒星（Agrippa Book I/II）。"""
    if mode not in ("decan", "behenian_star"):
        raise ValueError(f"mode 必须为 'decan' 或 'behenian_star': {mode!r}")
    limit = _check_strict_int("limit", limit, lo=1, hi=50)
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
            esc_q = f"%{_escape_like(q)}%"
            sql += " AND (entity_id = ? OR LOWER(traditional_name) LIKE LOWER(?) ESCAPE '\\' OR LOWER(bayer_designation) LIKE LOWER(?) ESCAPE '\\' OR CAST(hipparcos_id AS TEXT) = ?)"
            params.extend([q, esc_q, esc_q, q])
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


_VALID_STAR_ANGLE_MODES = ("ecliptic_longitude", "true_mundane_horizon", "either")


def evaluate_behenian_star_election(
    star_query: str,
    latitude: StrictNum,
    longitude: StrictNum,
    utc_time_iso: Optional[str] = None,
    orb_deg: StrictNum = 1.0,
    search_windows: StrictBool = False,
    horizon_days: StrictInt = 2,
    max_results: StrictInt = 5,
    angle_mode: Literal["ecliptic_longitude", "true_mundane_horizon", "either"] = "ecliptic_longitude",
    paran_orb_deg: StrictNum = 1.0,
    ephemeris_backend: Literal["auto", "astronomy_engine", "skyfield_jpl", "swisseph"] = "auto",
) -> dict[str, Any]:
    """Evaluate 15 Behenian fixed-star elections across ecliptic longitude, true mundane horizon (altitude/azimuth, diurnal rise/culminate/set, circumpolarity), heliacal visibility, and 7-planet parans."""
    from mcp_server.electional_engine import evaluate_fixed_star_election, search_fixed_star_windows
    latitude, longitude = _check_lat_lon_pair(latitude, longitude, allow_none=False)
    orb_deg = _check_finite_float("orb_deg", orb_deg)
    paran_orb_deg = _check_finite_float("paran_orb_deg", paran_orb_deg)
    horizon_days = _check_strict_int("horizon_days", horizon_days, lo=1, hi=366)
    max_results = _check_strict_int("max_results", max_results, lo=1, hi=50)
    if not isinstance(search_windows, bool):
        raise ValueError("search_windows 必须为布尔值")
    if angle_mode not in _VALID_STAR_ANGLE_MODES:
        raise ValueError(f"非法 angle_mode={angle_mode!r}")
    if ephemeris_backend not in _VALID_EPHEMERIS_BACKENDS:
        raise ValueError(f"非法 ephemeris_backend={ephemeris_backend!r}")
    parsed_dt = _parse_utc(utc_time_iso)
    ev = evaluate_fixed_star_election(
        CANON_DB_PATH,
        star_query,
        latitude,
        longitude,
        utc_dt=parsed_dt,
        orb_deg=orb_deg,
        angle_mode=angle_mode,
        paran_orb_deg=paran_orb_deg,
        ephemeris_backend=ephemeris_backend,
    )
    if search_windows:
        ev["upcoming_windows"] = search_fixed_star_windows(
            CANON_DB_PATH,
            star_query,
            latitude,
            longitude,
            start_utc=parsed_dt,
            horizon_days=horizon_days,
            orb_deg=orb_deg,
            max_results=max_results,
            angle_mode=angle_mode,
            paran_orb_deg=paran_orb_deg,
            ephemeris_backend=ephemeris_backend,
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
    mode: Literal["rune_poem", "inscription"] = "rune_poem",
    query: Optional[str] = None,
    poem_tradition: Optional[Literal["old_icelandic", "old_norwegian", "anglo_saxon", "abecedarium_nordmannicum"]] = None,
    region: Optional[str] = None,
    futhark_script: Literal["all", "elder_futhark", "viking_age_younger", "medieval_runic"] = "all",
    object_type: Optional[str] = None,
    require_coordinates: StrictBool = False,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """检索四篇历史《卢恩诗》（77 节，含 Codex Sangallensis 878《诺曼字母诗》，Dickins 1915）或三时代历史卢恩铭文实证库（1,730 条，Rundata/Runor ODbL-1.0 + FTS5 + WGS84 坐标）。"""
    if mode not in ("rune_poem", "inscription"):
        raise ValueError(f"mode 必须为 'rune_poem' 或 'inscription': {mode!r}")
    if poem_tradition is not None and poem_tradition.strip() not in ("old_icelandic", "old_norwegian", "anglo_saxon", "abecedarium_nordmannicum"):
        raise ValueError(f"非法 poem_tradition={poem_tradition!r}（支持 old_icelandic / old_norwegian / anglo_saxon / abecedarium_nordmannicum）")
    if futhark_script not in ("all", "elder_futhark", "viking_age_younger", "medieval_runic"):
        raise ValueError(f"非法 futhark_script={futhark_script!r}")
    if not isinstance(require_coordinates, bool):
        raise ValueError("require_coordinates 必须为 bool")
    limit = _check_strict_int("limit", limit, lo=1, hi=500)
    conn = _ro_conn()
    try:
        if mode == "rune_poem":
            sql = "SELECT entity_id, poem_tradition, stanza_order, rune_char, rune_name, original_text, english_translation, witness_id, locator FROM old_norse_rune_poems WHERE 1=1"
            params: list[Any] = []
            if poem_tradition:
                sql += " AND poem_tradition = ?"
                params.append(poem_tradition.strip())
            if query:
                q = f"%{_escape_like(query.strip())}%"
                sql += " AND (rune_char = ? OR LOWER(rune_name) LIKE LOWER(?) ESCAPE '\\' OR LOWER(original_text) LIKE LOWER(?) ESCAPE '\\' OR LOWER(english_translation) LIKE LOWER(?) ESCAPE '\\')"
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
        tbl_cols = {r[1] for r in conn.execute("PRAGMA table_info(old_norse_runic_inscriptions)").fetchall()}
        has_w6b_cols = "futhark_script" in tbl_cols
        sel_cols_i = (
            "i.signum, i.region, i.period, i.transliteration, i.old_norse_normalized, i.english_translation, i.carving_category, i.witness_id, "
            + ("i.futhark_script, i.object_type, i.latitude, i.longitude" if has_w6b_cols else "'viking_age_younger', NULL, NULL, NULL")
        )
        if query and query.strip():
            q_raw = query.strip()
            sql = f"""
                SELECT {sel_cols_i}
                FROM old_norse_inscriptions_fts f
                JOIN old_norse_runic_inscriptions i ON i.rowid = f.rowid
                WHERE old_norse_inscriptions_fts MATCH ?
            """
            fts_q = '"' + q_raw.replace('"', '""') + '"'
            params.append(fts_q)
        else:
            sql = f"SELECT {sel_cols_i} FROM old_norse_runic_inscriptions i WHERE 1=1"
        if region:
            sql += " AND LOWER(i.region) LIKE LOWER(?) ESCAPE '\\'"
            params.append(f"%{_escape_like(region.strip())}%")
        if has_w6b_cols and futhark_script != "all":
            sql += " AND i.futhark_script = ?"
            params.append(futhark_script)
        if has_w6b_cols and object_type and object_type.strip():
            sql += " AND LOWER(i.object_type) LIKE LOWER(?) ESCAPE '\\'"
            params.append(f"%{_escape_like(object_type.strip())}%")
        if has_w6b_cols and require_coordinates:
            sql += " AND i.latitude IS NOT NULL AND i.longitude IS NOT NULL"
        if not (query and query.strip()):
            sql += " ORDER BY i.signum ASC"
        sql += " LIMIT ?"
        params.append(int(limit))
        rows = conn.execute(sql, params).fetchall()
        return {
            "tradition_id": "old_norse_runic",
            "mode": "inscription",
            "attribution": "Derived from Uppsala University Scandinavian Runic-text Database (SRD2014 / Runor) under ODbL-1.0.",
            "count": len(rows),
            "inscriptions": [
                {
                    "signum": r[0], "region": r[1], "period": r[2], "transliteration": r[3],
                    "old_norse_normalized": r[4], "english_translation": r[5],
                    "carving_category": r[6], "witness_id": r[7],
                    "futhark_script": r[8], "object_type": r[9],
                    "latitude": r[10], "longitude": r[11],
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


def render_bindrune_svg(
    lemmas: list[str],
    futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark", "medieval_futhork"] = "younger_long_branch",
    outline_text: StrictBool = False,
    ligature_mode: Literal["coaxial_stave", "historical_ligature"] = "historical_ligature",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    preserve_repeats: StrictBool = False,
    distinguish_nasal_ass: StrictBool = False,
    emit_stroke_ir: StrictBool = False,
) -> dict[str, Any]:
    """渲染确定性同轴/历史连写合体卢恩（含中世纪点化卢恩 Stungnar Rúnir 与早期鼻音区分）纯几何 SVG（强制 Zoëga 1910 闭集词典门禁，支持输出仪轨笔画序 IR）。"""
    if not isinstance(outline_text, bool) or not isinstance(preserve_repeats, bool) or not isinstance(emit_stroke_ir, bool) or not isinstance(distinguish_nasal_ass, bool):
        raise ValueError("outline_text / preserve_repeats / distinguish_nasal_ass / emit_stroke_ir 必须为布尔值")
    from mcp_server.old_norse_runic_renderer import render_coaxial_bindrune
    suffix = "_outlined" if outline_text else ""
    return render_coaxial_bindrune(
        CANON_DB_PATH, lemmas=lemmas, out_dir=OUTPUT_SVG_DIR,
        futhark_variant=futhark_variant, outline_text=outline_text, filename_suffix=suffix,
        ligature_mode=ligature_mode, twig_ductus_mode=twig_ductus_mode,
        writing_direction=writing_direction, preserve_repeats=preserve_repeats,
        distinguish_nasal_ass=distinguish_nasal_ass, emit_stroke_ir=emit_stroke_ir,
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
    weekday: Optional[Literal["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "All Days"]] = None,
    planet: Optional[Literal["sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "all"]] = None,
    entity_id: Optional[str] = None,
    render_svg: StrictBool = False,
    outline_text: StrictBool = True,
    theme: Literal["wax_parchment", "monochrome_etch"] = "wax_parchment",
    include_bonorum_49: StrictBool = False,
    emit_stroke_ir: StrictBool = False,
) -> dict[str, Any]:
    """查询迪伊《神秘七王论》（De Heptarchia Mystica, Sloane MS 3191）49 善天使/七王七王子/42 执事与 9 枚圣器，并支持按需确定性渲染 SVG 与仪轨笔画序 IR。"""
    if not isinstance(render_svg, bool) or not isinstance(outline_text, bool) or not isinstance(include_bonorum_49, bool) or not isinstance(emit_stroke_ir, bool):
        raise ValueError("render_svg / outline_text / include_bonorum_49 / emit_stroke_ir 必须为布尔值")
    if weekday is not None and weekday.strip().lower() not in {"sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "all days"}:
        raise ValueError(f"非法 weekday={weekday!r}")
    if planet is not None and planet.strip().lower() not in {"sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "all"}:
        raise ValueError(f"非法 planet={planet!r}")
    if theme not in ("wax_parchment", "monochrome_etch"):
        raise ValueError(f"非法 theme={theme!r}")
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
    "kabbalah": "kabbalah_sefer_yetzirah",
    "geomancy": "medieval_geomancy",
    "alchemy": "renaissance_alchemy",
    "pgm": "pgm_ancient_papyri",
}


def _resolve_stroke_program_internal(
    *,
    tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic", "kabbalah_sefer_yetzirah", "medieval_geomancy", "renaissance_alchemy", "pgm_ancient_papyri"] = "auto",
    entity_id: str | None = None,
    tradition_mode: Literal["auto", "solomon", "sigillum_dei", "behenian", "heptarchia", "agrippa_kamea", "old_norse_runic", "kabbalah", "geomancy", "alchemy", "pgm"] = "auto",
    planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None,
    canonical_name_or_hebrew: str | None = None,
    allow_custom_hebrew: StrictBool = False,
    gematria_mode: Literal["standard", "gadol"] = "standard",
    sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet", "woodcut_1533_seal_and_character"] = "hermetic_kamea_path",
    include_hebrew_header_strokes: StrictBool = True,
    verified_lemmas: list[str] | None = None,
    futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark", "medieval_futhork"] = "younger_long_branch",
    render_mode: Literal["inscription", "historical_ligature", "coaxial_stave"] = "historical_ligature",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    preserve_repeats: StrictBool = True,
    distinguish_nasal_ass: StrictBool = False,
    order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order",
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
    ornament_crosses: StrictBool = True,
    include_reverse_agla: StrictBool = True,
    geomancy_mothers: list[str] | None = None,
    deterministic_seed: str | None = None,
    house_mapping_mode: Literal["traditional_cattan", "agrippa_angular"] = "traditional_cattan",
    alchemy_symbols: list[str] | None = None,
    alchemy_emblem_number: StrictInt | None = None,
    pgm_custom_voces: str | None = None,
    pgm_custom_schema_kind: Literal["pterygoma_triangle", "climate_right_triangle", "vowel_7x7_square", "botrydon_diamond", "palindrome_ring"] = "pterygoma_triangle",
    pgm_charakter_ids: list[str] | None = None,
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program
    from mcp_server.engines.render_behenian_star_svg import compile_behenian_stroke_program
    from mcp_server.engines.render_heptarchia_svg import compile_heptarchia_stroke_program

    has_eid = bool(entity_id and entity_id.strip())
    eid_clean = entity_id.strip() if has_eid else ""
    has_agrippa_full = bool(planet and canonical_name_or_hebrew and canonical_name_or_hebrew.strip())
    for b_name, b_val in (
        ("allow_custom_hebrew", allow_custom_hebrew),
        ("include_hebrew_header_strokes", include_hebrew_header_strokes),
        ("preserve_repeats", preserve_repeats),
        ("distinguish_nasal_ass", distinguish_nasal_ass),
        ("ornament_crosses", ornament_crosses),
        ("include_reverse_agla", include_reverse_agla),
    ):
        if not isinstance(b_val, bool):
            raise ValueError(f"{b_name} 必须为布尔值，收到 {b_val!r}")
    has_any_agrippa = (planet is not None) or bool(canonical_name_or_hebrew and canonical_name_or_hebrew.strip())
    has_any_runic = verified_lemmas is not None
    has_nondefault_sigillum = (
        (order_mode != "physical_fabrication_order")
        or (edition_variant != "sloane_3188_text")
        or (not ornament_crosses)
        or (not include_reverse_agla)
    )
    has_nondefault_agrippa = (
        allow_custom_hebrew
        or (gematria_mode != "standard")
        or (sigil_style != "hermetic_kamea_path")
        or (not include_hebrew_header_strokes)
    )
    has_nondefault_runic = (
        (futhark_variant != "younger_long_branch")
        or (render_mode != "historical_ligature")
        or (writing_direction != "ltr")
        or (twig_ductus_mode != "converging_downcut")
        or (not preserve_repeats)
        or distinguish_nasal_ass
    )
    has_any_geomancy_custom = (
        (geomancy_mothers is not None)
        or (deterministic_seed is not None)
        or (house_mapping_mode != "traditional_cattan")
    )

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
        elif tradition == "kabbalah_sefer_yetzirah":
            mode = "kabbalah"
        elif tradition == "medieval_geomancy":
            mode = "geomancy"
        elif tradition == "renaissance_alchemy":
            mode = "alchemy"
        elif tradition == "pgm_ancient_papyri":
            mode = "pgm"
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
            elif eid_clean.startswith("agrippa:woodcut_1533:"):
                mode = "agrippa_kamea"
            elif eid_clean.startswith("kabbalah:") or eid_clean in {"tree_of_life_gra", "tree_of_life_ari", "tree_of_life_kircher_1652"}:
                mode = "kabbalah"
            elif eid_clean.startswith("geomancy:"):
                mode = "geomancy"
            elif eid_clean.startswith("alchemy:"):
                mode = "alchemy"
            elif eid_clean.startswith("pgm:"):
                mode = "pgm"
            else:
                raise ValueError(f"无法从 entity_id={eid_clean!r} 自动推导笔画序体系")
        elif has_agrippa_full:
            mode = "agrippa_kamea"
        else:
            mode = "old_norse_runic"

    has_any_pgm_custom = (pgm_custom_voces is not None) or (pgm_custom_schema_kind != "pterygoma_triangle") or (pgm_charakter_ids is not None)
    if mode in {"solomon", "behenian", "heptarchia", "sigillum_dei", "kabbalah", "geomancy", "alchemy", "pgm"} and (has_any_agrippa or has_any_runic):
        raise ValueError(f"mode={mode!r} 禁止混传 Agrippa 或 Old Norse 参数（严守单体系隔离）")
    is_agrippa_woodcut_eid = has_eid and eid_clean.startswith("agrippa:woodcut_1533:")
    if mode == "agrippa_kamea" and ((has_eid and not is_agrippa_woodcut_eid) or (is_agrippa_woodcut_eid and has_any_agrippa) or has_any_runic):
        raise ValueError("agrippa_1533 禁止混传无关 entity_id、重复行星参数或 Old Norse 参数（严守单体系隔离）")
    if mode == "old_norse_runic" and (has_eid or has_any_agrippa):
        raise ValueError("old_norse_runic 禁止混传 entity_id 或 Agrippa 参数（严守单体系隔离）")
    if mode != "sigillum_dei" and has_nondefault_sigillum:
        raise ValueError(f"mode={mode!r} 禁止混传真神之印专属非默认参数（严守单体系隔离）")
    if mode != "agrippa_kamea" and has_nondefault_agrippa:
        raise ValueError(f"mode={mode!r} 禁止混传 Agrippa 专属非默认参数（严守单体系隔离）")
    if mode != "old_norse_runic" and has_nondefault_runic:
        raise ValueError(f"mode={mode!r} 禁止混传 Old Norse 卢恩专属非默认参数（严守单体系隔离）")
    if mode != "geomancy" and has_any_geomancy_custom:
        raise ValueError(f"mode={mode!r} 禁止混传土占术自定义排盘参数（严守单体系隔离）")
    if mode != "alchemy" and (alchemy_symbols is not None or alchemy_emblem_number is not None):
        raise ValueError(f"mode={mode!r} 禁止混传炼金术 alchemy_symbols / alchemy_emblem_number 参数（严守单体系隔离）")
    if mode != "pgm" and has_any_pgm_custom:
        raise ValueError(f"mode={mode!r} 禁止混传 PGM 专属自定义圣名/图形阵参数（严守单体系隔离）")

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
        eff_planet = planet
        eff_name = canonical_name_or_hebrew.strip() if (canonical_name_or_hebrew and canonical_name_or_hebrew.strip()) else ""
        eff_style = sigil_style
        if is_agrippa_woodcut_eid:
            wp = eid_clean.split("agrippa:woodcut_1533:", 1)[1].strip().lower()
            if wp not in _VALID_PLANETS_7:
                raise ValueError(f"agrippa:woodcut_1533:<planet> 行星名无效: {wp!r}")
            eff_planet = wp  # type: ignore[assignment]
            eff_style = "woodcut_1533_seal_and_character"
            conn_ag = _ro_conn()
            try:
                r_ag = conn_ag.execute(
                    "SELECT n.transliteration FROM agrippa_canonical_names n "
                    "JOIN agrippa_kameas k ON n.entity_id = k.entity_id "
                    "WHERE k.planet = ? AND n.role = 'intelligence' ORDER BY n.rowid ASC LIMIT 1",
                    (wp,),
                ).fetchone()
                if not r_ag:
                    r_ag = conn_ag.execute(
                        "SELECT associated_transliteration FROM agrippa_planetary_seals_and_characters "
                        "WHERE planet = ? AND artifact_kind = 'intelligence_character' LIMIT 1",
                        (wp,),
                    ).fetchone()
            finally:
                conn_ag.close()
            eff_name = r_ag[0] if r_ag and r_ag[0] else wp
        if not eff_planet or not eff_name:
            raise ValueError("agrippa_1533 / agrippa_kamea 必须同时提供 planet 与 canonical_name_or_hebrew（或 agrippa:woodcut_1533:<planet>）")
        if eff_style not in ("hermetic_kamea_path", "agrippa_ringlet", "woodcut_1533_seal_and_character"):
            raise ValueError(f"非法 sigil_style={eff_style!r}")
        prog = compile_agrippa_stroke_program(
            CANON_DB_PATH,
            planet=eff_planet,
            name_query=eff_name,
            allow_custom_hebrew=allow_custom_hebrew,
            gematria_mode=gematria_mode,
            sigil_style=eff_style,
            include_hebrew_header_strokes=include_hebrew_header_strokes,
        )
        slug = f"agrippa_woodcut_1533_{eff_planet}" if eff_style == "woodcut_1533_seal_and_character" else f"agrippa_kamea_{eff_planet}"
        params_sig.update({
            "planet": eff_planet,
            "name": eff_name,
            "allow_custom_hebrew": allow_custom_hebrew,
            "gematria_mode": gematria_mode,
            "sigil_style": eff_style,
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
            distinguish_nasal_ass=distinguish_nasal_ass,
        )
        slug = f"old_norse_{futhark_variant}"
        params_sig.update({
            "lemmas": verified_lemmas,
            "futhark_variant": futhark_variant,
            "render_mode": render_mode,
            "writing_direction": writing_direction,
            "twig_ductus_mode": twig_ductus_mode,
            "preserve_repeats": preserve_repeats,
            "distinguish_nasal_ass": distinguish_nasal_ass,
        })
    elif mode == "kabbalah":
        kab_map = {
            "kabbalah:231_gates_k22": "231_gates_k22",
            "kabbalah:shem_72_wheel": "shem_72_wheel",
            "kabbalah:tree_of_life_gra": "tree_of_life_gra",
            "kabbalah:tree_of_life_ari": "tree_of_life_ari",
            "kabbalah:tree_of_life_kircher_1652": "tree_of_life_kircher_1652",
            "tree_of_life_gra": "tree_of_life_gra",
            "tree_of_life_ari": "tree_of_life_ari",
            "tree_of_life_kircher_1652": "tree_of_life_kircher_1652",
        }
        if not has_eid or eid_clean not in kab_map:
            raise ValueError(f"kabbalah_sefer_yetzirah 需提供合法的 entity_id ({sorted(k for k in kab_map if k.startswith('kabbalah:'))})，收到 {entity_id!r}")
        prog = kab_render.compile_kabbalah_stroke_program(CANON_DB_PATH, diagram_type=kab_map[eid_clean])
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", eid_clean).strip("_")
        params_sig["entity_id"] = eid_clean
    elif mode == "geomancy":
        geo_map = {
            "geomancy:shield_chart": "shield_chart",
            "geomancy:house_chart": "house_chart",
            "geomancy:figures_16_reference": "figures_16_reference",
        }
        if not has_eid and has_any_geomancy_custom:
            eid_clean = "geomancy:shield_chart"
            has_eid = True
        if not has_eid or eid_clean not in geo_map:
            raise ValueError(f"medieval_geomancy 需提供合法的 entity_id ({list(geo_map)})，收到 {entity_id!r}")
        dtype_geo = geo_map[eid_clean]
        if dtype_geo == "figures_16_reference" and has_any_geomancy_custom:
            raise ValueError("geomancy:figures_16_reference 为静态 16 卦对照图版，不接受自定义排盘参数")
        custom_chart = None
        if geomancy_mothers is not None or deterministic_seed is not None:
            custom_chart = cast_geomantic_chart(
                mothers=geomancy_mothers,
                deterministic_seed=deterministic_seed,
                house_mapping_mode=house_mapping_mode,
                sqlite_path=CANON_DB_PATH,
            )
            params_sig.update({
                "geomancy_mothers": geomancy_mothers,
                "deterministic_seed": deterministic_seed,
                "house_mapping_mode": house_mapping_mode,
            })
        elif house_mapping_mode != "traditional_cattan":
            custom_chart = cast_geomantic_chart(
                mothers=geo_render.DEFAULT_DEMO_MOTHERS,
                house_mapping_mode=house_mapping_mode,
                sqlite_path=CANON_DB_PATH,
            )
            params_sig["house_mapping_mode"] = house_mapping_mode
        prog = geo_render.compile_geomancy_stroke_program(CANON_DB_PATH, diagram_type=dtype_geo, chart_data=custom_chart)
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", eid_clean).strip("_")
        params_sig["entity_id"] = eid_clean
    elif mode == "alchemy":
        emb_num_resolved = _check_strict_int("alchemy_emblem_number", alchemy_emblem_number, lo=1, hi=50, allow_none=True)
        if not has_eid:
            eid_clean = f"alchemy:atalanta_emblem:{emb_num_resolved:02d}" if emb_num_resolved is not None else "alchemy:seven_metals_tria_prima"
        m_emb = re.fullmatch(r"alchemy:atalanta_emblem:(\d{1,2})", eid_clean)
        alch_map = {
            "alchemy:seven_metals_tria_prima": "seven_metals_tria_prima",
            "alchemy:symbols_123_table": "symbols_123_table",
            "alchemy:symbol_plate": "symbol_plate",
            "alchemy:atalanta_fugue_emblem": "atalanta_fugue_emblem",
        }
        if m_emb is not None:
            parsed_emb = int(m_emb.group(1))
            if not (1 <= parsed_emb <= 50):
                raise ValueError(f"Atalanta Fugiens 徽章编号必须在 1..50 之间，收到 {parsed_emb}")
            if emb_num_resolved is not None and emb_num_resolved != parsed_emb:
                raise ValueError(f"entity_id={eid_clean!r} 与 alchemy_emblem_number={emb_num_resolved} 冲突")
            emb_num_resolved = parsed_emb
            dtype_alch = "atalanta_fugue_emblem"
            eid_clean = f"alchemy:atalanta_emblem:{emb_num_resolved:02d}"
        elif eid_clean in alch_map:
            dtype_alch = alch_map[eid_clean]
            if dtype_alch == "atalanta_fugue_emblem":
                emb_num_resolved = emb_num_resolved or 1
                eid_clean = f"alchemy:atalanta_emblem:{emb_num_resolved:02d}"
            elif emb_num_resolved is not None:
                raise ValueError("alchemy_emblem_number 仅适用于 Atalanta Fugiens 徽章赋格图版")
        else:
            raise ValueError(f"renaissance_alchemy 仅接受 {sorted(alch_map)} 或 alchemy:atalanta_emblem:01..50，收到 {entity_id!r}")
        if alchemy_symbols is not None and dtype_alch != "symbol_plate":
            raise ValueError("alchemy_symbols 仅适用于 entity_id='alchemy:symbol_plate'")
        prog = alch_render.compile_alchemy_stroke_program(
            CANON_DB_PATH,
            diagram_type=dtype_alch,
            symbols=alchemy_symbols,
            emblem_number=emb_num_resolved or 1,
        )
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", eid_clean).strip("_")
        params_sig["entity_id"] = eid_clean
        if emb_num_resolved is not None:
            params_sig["emblem_number"] = emb_num_resolved
        if alchemy_symbols is not None:
            params_sig["alchemy_symbols"] = list(alchemy_symbols)
    elif mode == "pgm":
        if not has_eid:
            eid_clean = "pgm:schema:custom" if has_any_pgm_custom else "pgm:schema:pterygoma_ablanathanalba"
        hom_dice = pgm_render.parse_homeromanteion_entity_id(eid_clean)
        if hom_dice is not None:
            if has_any_pgm_custom:
                raise ValueError("pgm:homeromanteion:* 不接受 pgm_custom_voces / pgm_charakter_ids 参数")
            prog = pgm_render.compile_homeromanteion_stroke_program(CANON_DB_PATH, dice=hom_dice)
        else:
            dtype_pgm = pgm_render.resolve_pgm_diagram_type(eid_clean)
            if has_any_pgm_custom and dtype_pgm != "custom_schema":
                raise ValueError("pgm_custom_voces / pgm_charakter_ids 仅适用于 entity_id='pgm:schema:custom'")
            prog = pgm_render.compile_pgm_stroke_program(
                CANON_DB_PATH,
                diagram_type=dtype_pgm,
                custom_voces=pgm_custom_voces,
                custom_schema_kind=pgm_custom_schema_kind,
                custom_charakter_ids=pgm_charakter_ids,
            )
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", prog["entity_id"]).strip("_")
        params_sig["entity_id"] = prog["entity_id"]
        if has_any_pgm_custom:
            params_sig.update({
                "pgm_custom_voces": pgm_custom_voces,
                "pgm_custom_schema_kind": pgm_custom_schema_kind,
                "pgm_charakter_ids": pgm_charakter_ids,
            })
    else:
        raise ValueError(f"不支持的 tradition_mode: {mode!r}")

    validate_stroke_program(prog)
    return prog, slug, params_sig


def compile_ritual_stroke_program(
    tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic", "kabbalah_sefer_yetzirah", "medieval_geomancy", "renaissance_alchemy", "pgm_ancient_papyri"] = "auto",
    entity_id: str | None = None,
    tradition_mode: Literal["auto", "solomon", "sigillum_dei", "behenian", "heptarchia", "agrippa_kamea", "old_norse_runic", "kabbalah", "geomancy", "alchemy", "pgm"] = "auto",
    planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None,
    canonical_name_or_hebrew: str | None = None,
    allow_custom_hebrew: StrictBool = False,
    gematria_mode: Literal["standard", "gadol"] = "standard",
    sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet", "woodcut_1533_seal_and_character"] = "hermetic_kamea_path",
    include_hebrew_header_strokes: StrictBool = True,
    verified_lemmas: list[str] | None = None,
    futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark", "medieval_futhork"] = "younger_long_branch",
    render_mode: Literal["inscription", "historical_ligature", "coaxial_stave"] = "historical_ligature",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    preserve_repeats: StrictBool = True,
    distinguish_nasal_ass: StrictBool = False,
    order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order",
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
    ornament_crosses: StrictBool = True,
    include_reverse_agla: StrictBool = True,
    geomancy_mothers: list[str] | None = None,
    deterministic_seed: str | None = None,
    house_mapping_mode: Literal["traditional_cattan", "agrippa_angular"] = "traditional_cattan",
    alchemy_symbols: list[str] | None = None,
    alchemy_emblem_number: StrictInt | None = None,
    pgm_custom_voces: str | None = None,
    pgm_custom_schema_kind: Literal["pterygoma_triangle", "climate_right_triangle", "vowel_7x7_square", "botrydon_diamond", "palindrome_ring"] = "pterygoma_triangle",
    pgm_charakter_ids: list[str] | None = None,
    write_ir_json: StrictBool = True,
    include_full_program: StrictBool = False,
) -> dict[str, Any]:
    """Unified Ritual Stroke Program IR compiler across all 9 canonical traditions (Tool #24)."""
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
        distinguish_nasal_ass=distinguish_nasal_ass,
        order_mode=order_mode,
        edition_variant=edition_variant,
        ornament_crosses=ornament_crosses,
        include_reverse_agla=include_reverse_agla,
        geomancy_mothers=geomancy_mothers,
        deterministic_seed=deterministic_seed,
        house_mapping_mode=house_mapping_mode,
        alchemy_symbols=alchemy_symbols,
        alchemy_emblem_number=alchemy_emblem_number,
        pgm_custom_voces=pgm_custom_voces,
        pgm_custom_schema_kind=pgm_custom_schema_kind,
        pgm_charakter_ids=pgm_charakter_ids,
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
    tradition: Literal["auto", "agrippa_1533", "solomon_clavicula_1889", "picatrix_latin_ms", "dee_enochian_1580s", "old_norse_runic", "kabbalah_sefer_yetzirah", "medieval_geomancy", "renaissance_alchemy", "pgm_ancient_papyri"] = "auto",
    entity_id: str | None = None,
    tradition_mode: Literal["auto", "solomon", "sigillum_dei", "behenian", "heptarchia", "agrippa_kamea", "old_norse_runic", "kabbalah", "geomancy", "alchemy", "pgm"] = "auto",
    planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None,
    canonical_name_or_hebrew: str | None = None,
    allow_custom_hebrew: StrictBool = False,
    gematria_mode: Literal["standard", "gadol"] = "standard",
    sigil_style: Literal["hermetic_kamea_path", "agrippa_ringlet", "woodcut_1533_seal_and_character"] = "hermetic_kamea_path",
    include_hebrew_header_strokes: StrictBool = True,
    verified_lemmas: list[str] | None = None,
    futhark_variant: Literal["younger_long_branch", "younger_short_twig", "elder_futhark", "medieval_futhork"] = "younger_long_branch",
    render_mode: Literal["inscription", "historical_ligature", "coaxial_stave"] = "historical_ligature",
    writing_direction: Literal["ltr", "rtl", "boustrophedon"] = "ltr",
    twig_ductus_mode: Literal["converging_downcut", "outward_branch"] = "converging_downcut",
    preserve_repeats: StrictBool = True,
    distinguish_nasal_ass: StrictBool = False,
    order_mode: Literal["physical_fabrication_order", "manuscript_dictation_order"] = "physical_fabrication_order",
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
    ornament_crosses: StrictBool = True,
    include_reverse_agla: StrictBool = True,
    geomancy_mothers: list[str] | None = None,
    deterministic_seed: str | None = None,
    house_mapping_mode: Literal["traditional_cattan", "agrippa_angular"] = "traditional_cattan",
    alchemy_symbols: list[str] | None = None,
    alchemy_emblem_number: StrictInt | None = None,
    pgm_custom_voces: str | None = None,
    pgm_custom_schema_kind: Literal["pterygoma_triangle", "climate_right_triangle", "vowel_7x7_square", "botrydon_diamond", "palindrome_ring"] = "pterygoma_triangle",
    pgm_charakter_ids: list[str] | None = None,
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
        distinguish_nasal_ass=distinguish_nasal_ass,
        order_mode=order_mode,
        edition_variant=edition_variant,
        ornament_crosses=ornament_crosses,
        include_reverse_agla=include_reverse_agla,
        geomancy_mothers=geomancy_mothers,
        deterministic_seed=deterministic_seed,
        house_mapping_mode=house_mapping_mode,
        alchemy_symbols=alchemy_symbols,
        alchemy_emblem_number=alchemy_emblem_number,
        pgm_custom_voces=pgm_custom_voces,
        pgm_custom_schema_kind=pgm_custom_schema_kind,
        pgm_charakter_ids=pgm_charakter_ids,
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



def query_kabbalah_sefer_yetzirah(
    chapter: StrictInt | None = None,
    letter_filter: str | None = None,
    recension: Literal["all", "short", "long", "gra", "saadia"] = "all",
    search_query: str | None = None,
    include_231_gates: StrictBool = False,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """Query Classical Kabbalah Sefer Yetzirah (Short/Long/Gra + Westcott 1887 PD), 22-letter multi-recension correspondences, and optional 231 Gates (Tool #26)."""
    chap = _check_strict_int("chapter", chapter, lo=1, hi=6, allow_none=True)
    lim = _check_strict_int("limit", limit, lo=1, hi=100)
    if not isinstance(include_231_gates, bool):
        raise ValueError("include_231_gates 必须为 bool")
    if recension not in ("all", "short", "long", "gra", "saadia"):
        raise ValueError(f"不支持的 recension: {recension!r}")

    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        verses = []
        if search_query and search_query.strip():
            fts_q = _sanitize_fts5_query(search_query.strip())
            sql = (
                "SELECT v.* FROM kabbalah_sy_fts f "
                "JOIN kabbalah_sefer_yetzirah_verses v ON f.verse_id = v.verse_id "
                "WHERE kabbalah_sy_fts MATCH ? "
            )
            params: list[Any] = [fts_q]
            if chap is not None:
                sql += "AND v.chapter = ? "
                params.append(chap)
            sql += "ORDER BY v.chapter, v.mishnah LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
        else:
            if chap is not None:
                rows = conn.execute(
                    "SELECT * FROM kabbalah_sefer_yetzirah_verses WHERE chapter = ? ORDER BY chapter, mishnah LIMIT ?",
                    (chap, lim),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM kabbalah_sefer_yetzirah_verses ORDER BY chapter, mishnah LIMIT ?",
                    (lim,),
                ).fetchall()

        for r in rows:
            d = dict(r)
            if recension == "short":
                d.pop("hebrew_long", None); d.pop("hebrew_gra", None)
            elif recension == "long":
                d.pop("hebrew_short", None); d.pop("hebrew_gra", None)
            elif recension == "gra":
                d.pop("hebrew_short", None); d.pop("hebrew_long", None)
            verses.append(d)

        letters_sql = "SELECT * FROM kabbalah_letter_correspondences"
        l_params: list[Any] = []
        if letter_filter and letter_filter.strip():
            lf = letter_filter.strip()
            letters_sql += " WHERE hebrew_letter = ? OR LOWER(letter_name) = ?"
            l_params.extend([lf, lf.lower()])
        letters_sql += " ORDER BY letter_index ASC"
        letters = []
        for r in conn.execute(letters_sql, l_params).fetchall():
            d = dict(r)
            gra_obj = json.loads(d.pop("gra_recension_json"))
            saa_obj = json.loads(d.pop("saadia_recension_json"))
            sho_obj = json.loads(d.pop("short_recension_json"))
            if recension in ("all", "long", "gra"):
                d["gra_recension"] = gra_obj
            if recension in ("all", "long", "saadia"):
                d["saadia_recension"] = saa_obj
            if recension in ("all", "long", "short"):
                d["short_recension"] = sho_obj
            letters.append(d)

        out: dict[str, Any] = {
            "tradition_id": "kabbalah_sefer_yetzirah",
            "recension_filter": recension,
            "verses_count": len(verses),
            "verses": verses,
            "letters_count": len(letters),
            "letter_correspondences": letters,
            "witnesses": ["sefer_yetzirah_pd_hebrew", "westcott_1887_sefer_yetzirah", "kalisch_1877_sepher_yezirah"],
        }
        if recension == "saadia":
            out["verses_recension_note"] = (
                "kabbalah_sefer_yetzirah_verses stores Short, Long, and Gra Hebrew recensions; "
                "Saadia Gaon (MS C) recension attributions are returned in letter_correspondences[*].saadia_recension."
            )
        elif recension == "long":
            out["verses_recension_note"] = (
                "Verses filtered to hebrew_long; letter_correspondences retains Gra, Saadia, and Short comparison columns."
            )
        if include_231_gates:
            g_rows = conn.execute("SELECT * FROM kabbalah_231_gates ORDER BY gate_id ASC LIMIT ?", (lim,)).fetchall()
            out["gates_231_total"] = conn.execute("SELECT COUNT(*) FROM kabbalah_231_gates").fetchone()[0]
            out["gates_231_sample"] = [dict(r) for r in g_rows]
        return out
    finally:
        conn.close()


def derive_kabbalah_shem_72_and_temurah(
    name_index: StrictInt | None = None,
    hebrew_query: str | None = None,
    temurah_cipher: Literal["atbash", "albam", "avgad", "wheel_22"] = "atbash",
    wheel_shift: StrictInt = 1,
    include_angelic_variant: StrictBool = False,
    render_diagram: Literal["none", "231_gates_k22", "shem_72_wheel", "tree_of_life_gra", "tree_of_life_ari", "tree_of_life_kircher_1652"] = "none",
    outline_text: StrictBool = True,
    theme: Literal["wax_parchment", "monochrome_etch"] = "wax_parchment",
) -> dict[str, Any]:
    """Query WLC Exod.14.19-21 derived 72 Shem HaMephorash names (strictly separating 3-letter WLC triplets from 5-letter Raziel/Kircher angelic variants), compute Temurah ciphers, and optionally render Kabbalah SVG diagrams (Tool #27)."""
    n_idx = _check_strict_int("name_index", name_index, lo=1, hi=72, allow_none=True)
    w_shift = _check_strict_int("wheel_shift", wheel_shift, lo=(1 if temurah_cipher == "wheel_22" else 0), hi=21)
    if not isinstance(include_angelic_variant, bool):
        raise ValueError("include_angelic_variant 必须为 bool")
    if not isinstance(outline_text, bool):
        raise ValueError("outline_text 必须为 bool")
    if render_diagram not in ("none", "231_gates_k22", "shem_72_wheel", "tree_of_life_gra", "tree_of_life_ari", "tree_of_life_kircher_1652"):
        raise ValueError(f"不支持的 render_diagram: {render_diagram!r}")

    temurah_res = None
    if hebrew_query is not None and hebrew_query.strip():
        temurah_res = heb_gem.compute_hebrew_temurah(hebrew_query.strip(), cipher=temurah_cipher, wheel_shift=w_shift)

    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        if n_idx is not None:
            rows = conn.execute("SELECT * FROM kabbalah_shem_72_names WHERE name_index = ?", (n_idx,)).fetchall()
        elif hebrew_query is not None and hebrew_query.strip():
            norm_q = heb_gem.normalize_hebrew_consonants(hebrew_query.strip())
            rows = conn.execute(
                "SELECT * FROM kabbalah_shem_72_names WHERE raw_wlc_triplet = ? OR orthographic_triplet = ? ORDER BY name_index",
                (norm_q, norm_q),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM kabbalah_shem_72_names ORDER BY name_index LIMIT 12").fetchall()

        shem_items = []
        for r in rows:
            d = dict(r)
            if not include_angelic_variant:
                d.pop("angelic_suffix_variant", None)
                d.pop("angelic_lineage_note", None)
            shem_items.append(d)

        total_shem = conn.execute("SELECT COUNT(*) FROM kabbalah_shem_72_names").fetchone()[0]
    finally:
        conn.close()

    render_res = None
    if render_diagram != "none":
        render_res = kab_render.render_kabbalah_diagram(
            CANON_DB_PATH,
            diagram_type=render_diagram,
            out_dir=OUTPUT_SVG_DIR / "kabbalah",
            outline_text=outline_text,
            theme=theme,
            emit_stroke_ir=False,
            use_param_hash_filename=True,
        )

    return {
        "tradition_id": "kabbalah_sefer_yetzirah",
        "shem_72_total_in_db": total_shem,
        "include_angelic_variant": include_angelic_variant,
        "lineage_separation_note": "Primary 3-letter names are derived strictly via boustrophedon from WLC Exod.14.19-21; 5-letter -iah/-el angelic forms (Sefer Raziel 1701 / Kircher) are omitted unless include_angelic_variant=True.",
        "shem_72_matches": shem_items,
        "temurah_result": temurah_res,
        "rendered_diagram": render_res,
    }


def lookup_geomancy_canon(
    figure_name: str | None = None,
    house_number: StrictInt | None = None,
    only_judge_figures: StrictBool = False,
    element: Literal["fire", "air", "water", "earth"] | None = None,
) -> dict[str, Any]:
    """Query Medieval & Renaissance Geomancy canonical 16 figures (8 even judge figures), 12 houses + 4 court positions, and 192 figure-in-house judgment rules (Tool #28)."""
    h_num = _check_strict_int("house_number", house_number, lo=1, hi=16, allow_none=True)
    if not isinstance(only_judge_figures, bool):
        raise ValueError("only_judge_figures 必须为 bool")
    if element is not None and element not in ("fire", "air", "water", "earth"):
        raise ValueError(f"非法 element: {element!r}")

    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        f_clauses, f_params = [], []
        if figure_name and figure_name.strip():
            key = figure_name.strip().lower().replace("geomancy:", "").replace(" ", "_").replace("-", "_")
            f_clauses.append("(figure_id = ? OR LOWER(latin_name) = ? OR LOWER(english_name) = ?)")
            f_params.extend([f"geomancy:{key}", figure_name.strip().lower(), figure_name.strip().lower()])
        if only_judge_figures:
            f_clauses.append("can_be_judge = 1")
        if element is not None:
            f_clauses.append("element = ?")
            f_params.append(element)
        f_sql = "SELECT * FROM geomancy_figures_16" + (" WHERE " + " AND ".join(f_clauses) if f_clauses else "") + " ORDER BY figure_id"
        figures = []
        for r in conn.execute(f_sql, f_params).fetchall():
            d = dict(r)
            d["rows_fire_air_water_earth"] = json.loads(d.pop("rows_json"))
            d["can_be_judge"] = bool(d["can_be_judge"])
            figures.append(d)

        if h_num is not None:
            houses = [dict(r) for r in conn.execute("SELECT * FROM geomancy_house_significations WHERE house_number = ?", (h_num,)).fetchall()]
        else:
            houses = [dict(r) for r in conn.execute("SELECT * FROM geomancy_house_significations ORDER BY house_number").fetchall()]

        rules = []
        if figures and h_num is not None and 1 <= h_num <= 12:
            for fig in figures:
                r = conn.execute(
                    "SELECT * FROM geomancy_figure_in_house_rules WHERE figure_id = ? AND house_number = ?",
                    (fig["figure_id"], h_num),
                ).fetchone()
                if r:
                    rules.append(dict(r))
        elif len(figures) == 1:
            rules = [
                dict(r) for r in conn.execute(
                    "SELECT * FROM geomancy_figure_in_house_rules WHERE figure_id = ? ORDER BY house_number",
                    (figures[0]["figure_id"],),
                ).fetchall()
            ]
        elif h_num is not None and 1 <= h_num <= 12:
            rules = [
                dict(r) for r in conn.execute(
                    "SELECT * FROM geomancy_figure_in_house_rules WHERE house_number = ? ORDER BY figure_id",
                    (h_num,),
                ).fetchall()
            ]

        res_g: dict[str, Any] = {
            "tradition_id": "medieval_geomancy",
            "witness_note": "Primary witness eebo_pseudo_agrippa_1655_a26563 explicitly records Pseudo-Agrippa spurious attribution (distinct from authentic 1533 Agrippa A26565), paired with Cattan 1591.",
            "figures_count": len(figures),
            "figures": figures,
            "houses_count": len(houses),
            "houses": houses,
            "rules_count": len(rules),
            "rules": rules,
        }
        if h_num is not None and 13 <= h_num <= 16:
            res_g["position_note"] = (
                "Positions 13-16 are Shield Court positions (Right Witness, Left Witness, Judge, Reconciler); "
                "the 192 figure-in-house rules apply strictly to Astrological Houses 1-12."
            )
        return res_g
    finally:
        conn.close()


def cast_geomancy_chart(
    mothers: list[str] | None = None,
    deterministic_seed: str | None = None,
    quesited_house: StrictInt = 7,
    house_mapping_mode: Literal["traditional_cattan", "agrippa_angular"] = "traditional_cattan",
    render_diagram: Literal["none", "shield_chart", "house_chart", "figures_16_reference"] = "none",
    outline_text: StrictBool = True,
    theme: Literal["wax_parchment", "monochrome_etch"] = "wax_parchment",
    querent_house: StrictInt = 1,
) -> dict[str, Any]:
    """Deterministically cast an F_2^4 Medieval Geomancy 15-position Shield Chart (+ Reconciler) & 12-House Chart with 128-combination Court Triad Judgment (Right Witness + Left Witness -> Judge), 4 Modes of Perfection, Via Puncti, Company of Houses, 96-point numerics, and optional SVG diagram rendering (Tool #29)."""
    qr_house = _check_strict_int("querent_house", querent_house, lo=1, hi=12)
    q_house = _check_strict_int("quesited_house", quesited_house, lo=1, hi=12)
    if not isinstance(outline_text, bool):
        raise ValueError("outline_text 必须为 bool")
    if render_diagram not in ("none", "shield_chart", "house_chart", "figures_16_reference"):
        raise ValueError(f"不支持的 render_diagram: {render_diagram!r}")

    chart = cast_geomantic_chart(
        mothers=mothers,
        deterministic_seed=deterministic_seed,
        querent_house=qr_house,
        quesited_house=q_house,
        house_mapping_mode=house_mapping_mode,
        sqlite_path=CANON_DB_PATH,
    )
    if render_diagram != "none":
        chart["rendered_diagram"] = geo_render.render_geomancy_diagram(
            CANON_DB_PATH,
            diagram_type=render_diagram,
            out_dir=OUTPUT_SVG_DIR / "geomancy",
            outline_text=outline_text,
            theme=theme,
            emit_stroke_ir=False,
            chart_data=chart,
            use_param_hash_filename=True,
        )
    return chart




_VALID_ALCHEMY_CATEGORIES = (
    "planetary_metals",
    "elements_and_tria_prima",
    "acids_and_waters",
    "salts_and_minerals",
    "substances_and_compounds",
    "processes_and_operations",
    "apparatus_and_vessels",
    "measures_and_time",
)


def query_alchemy_lexicon_and_symbols(
    mode: Literal["lexicon_fts", "symbols", "operations", "emlap_catalog"] = "lexicon_fts",
    query: str | None = None,
    witness_id: Literal["all", "ruland_1612_lexicon_alchemiae", "sommerhoff_1701_lexicon_chymicum"] = "all",
    category: Optional[Literal["planetary_metals", "elements_and_tria_prima", "acids_and_waters", "salts_and_minerals", "substances_and_compounds", "processes_and_operations", "apparatus_and_vessels", "measures_and_time"]] = None,
    planet: Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"] | None = None,
    year_min: StrictInt | None = None,
    year_max: StrictInt | None = None,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """Query Renaissance Alchemy canon tables: Ruland 1612 / Sommerhoff 1701 FTS5 lexicon, 123 classical symbols, Ripley 12 operations, and EMLAP 100 prints catalog (with CC-BY-SA-4.0 boundary tag) (Tool #30)."""
    if mode not in ("lexicon_fts", "symbols", "operations", "emlap_catalog"):
        raise ValueError(f"非法 mode: {mode!r}")
    if witness_id not in ("all", "ruland_1612_lexicon_alchemiae", "sommerhoff_1701_lexicon_chymicum"):
        raise ValueError(f"非法 witness_id: {witness_id!r}")
    if category is not None and category not in _VALID_ALCHEMY_CATEGORIES:
        raise ValueError(f"非法 category: {category!r}（有效值: {_VALID_ALCHEMY_CATEGORIES}）")
    if planet is not None and planet not in _VALID_PLANETS_7:
        raise ValueError(f"非法 planet: {planet!r}")
    lim = _check_strict_int("limit", limit, lo=1, hi=200)
    assert lim is not None
    y_min = _check_strict_int("year_min", year_min, lo=1400, hi=1900, allow_none=True)
    y_max = _check_strict_int("year_max", year_max, lo=1400, hi=1900, allow_none=True)
    if y_min is not None and y_max is not None and y_min > y_max:
        raise ValueError(f"year_min ({y_min}) 不能大于 year_max ({y_max})")

    conn = _ro_conn()
    try:
        if mode == "lexicon_fts":
            if query is None or not isinstance(query, str) or not query.strip():
                raise ValueError("mode='lexicon_fts' 需要非空 query")
            fts_q = _sanitize_fts5_query(query)
            sql = (
                "SELECT e.entry_id, e.headword, e.pos_or_type, e.language, e.definition, e.locator, e.witness_id "
                "FROM alchemy_lexicon_fts f JOIN alchemy_lexicon_entries e ON f.rowid = e.rowid "
                "WHERE alchemy_lexicon_fts MATCH ?"
            )
            params: list[Any] = [fts_q]
            if witness_id != "all":
                sql += " AND e.witness_id = ?"
                params.append(witness_id)
            sql += " LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            matches = [
                {
                    "entry_id": r[0], "headword": r[1], "pos_or_type": r[2],
                    "language": r[3], "definition": r[4], "locator": r[5], "witness_id": r[6],
                }
                for r in rows
            ]
            return {
                "tradition_id": "renaissance_alchemy",
                "mode": mode,
                "query": query,
                "witness_filter": witness_id,
                "count": len(matches),
                "matches": matches,
                "license": "CC-BY-4.0",
            }
        elif mode == "symbols":
            sql = (
                "SELECT symbol_id, codepoint, char, unicode_name, latin_name, english_name, chinese_name, "
                "category, agrippa_planet, sommerhoff_ref, l2_23_069r3_note, witness_id "
                "FROM alchemy_symbols_123 WHERE 1=1"
            )
            params = []
            if planet is not None:
                sql += " AND agrippa_planet = ?"
                params.append(planet)
            if category is not None:
                sql += " AND category = ?"
                params.append(category)
            if query is not None and query.strip():
                esc = f"%{_escape_like(query.strip())}%"
                sql += " AND (LOWER(symbol_id) LIKE LOWER(?) ESCAPE '\\' OR LOWER(codepoint) LIKE LOWER(?) ESCAPE '\\' OR LOWER(english_name) LIKE LOWER(?) ESCAPE '\\' OR LOWER(latin_name) LIKE LOWER(?) ESCAPE '\\' OR chinese_name LIKE ? ESCAPE '\\')"
                params.extend([esc, esc, esc, esc, esc])
            sql += " ORDER BY codepoint LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "symbol_id": r[0], "codepoint": r[1], "char": r[2], "unicode_name": r[3],
                    "latin_name": r[4], "english_name": r[5], "chinese_name": r[6],
                    "category": r[7], "agrippa_planet": r[8], "sommerhoff_ref": r[9],
                    "l2_23_069r3_note": r[10], "witness_id": r[11],
                }
                for r in rows
            ]
            return {
                "tradition_id": "renaissance_alchemy",
                "mode": mode,
                "count": len(items),
                "symbols": items,
                "license": "CC-BY-4.0",
            }
        elif mode == "operations":
            sql = (
                "SELECT operation_id, gate_order, latin_name, english_name, chinese_name, "
                "ripley_zodiac_sign, primary_symbol_id, ruland_definition_excerpt, description_en, description_zh, witness_id "
                "FROM alchemy_operations_12 WHERE 1=1"
            )
            params = []
            if query is not None and query.strip():
                esc = f"%{_escape_like(query.strip())}%"
                sql += " AND (LOWER(operation_id) LIKE LOWER(?) ESCAPE '\\' OR LOWER(english_name) LIKE LOWER(?) ESCAPE '\\' OR LOWER(latin_name) LIKE LOWER(?) ESCAPE '\\' OR chinese_name LIKE ? ESCAPE '\\')"
                params.extend([esc, esc, esc, esc])
            sql += " ORDER BY gate_order LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "operation_id": r[0], "gate_order": r[1], "latin_name": r[2],
                    "english_name": r[3], "chinese_name": r[4], "ripley_zodiac_sign": r[5],
                    "primary_symbol_id": r[6], "ruland_definition_excerpt": r[7],
                    "description_en": r[8], "description_zh": r[9], "witness_id": r[10],
                }
                for r in rows
            ]
            return {
                "tradition_id": "renaissance_alchemy",
                "mode": mode,
                "count": len(items),
                "operations": items,
                "license": "Public Domain (1591) / CC-BY-4.0",
            }
        else:
            sql = (
                "SELECT emlap_id, title_short, title_full, author, publication_year, publication_place, genre, source_url, witness_id "
                "FROM alchemy_emlap_catalog WHERE 1=1"
            )
            params = []
            if y_min is not None:
                sql += " AND publication_year >= ?"
                params.append(y_min)
            if y_max is not None:
                sql += " AND publication_year <= ?"
                params.append(y_max)
            if query is not None and query.strip():
                esc = f"%{_escape_like(query.strip())}%"
                sql += " AND (LOWER(title_short) LIKE LOWER(?) ESCAPE '\\' OR LOWER(title_full) LIKE LOWER(?) ESCAPE '\\' OR LOWER(author) LIKE LOWER(?) ESCAPE '\\' OR LOWER(publication_place) LIKE LOWER(?) ESCAPE '\\')"
                params.extend([esc, esc, esc, esc])
            sql += " ORDER BY publication_year ASC, emlap_id ASC LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "emlap_id": r[0], "title_short": r[1], "title_full": r[2], "author": r[3],
                    "publication_year": r[4], "publication_place": r[5], "genre": r[6],
                    "source_url": r[7], "witness_id": r[8],
                }
                for r in rows
            ]
            return {
                "tradition_id": "renaissance_alchemy",
                "mode": mode,
                "count": len(items),
                "prints": items,
                "table_license_boundary": "CC-BY-SA-4.0 (strictly isolated to alchemy_emlap_catalog; Zenodo 14765294)",
            }
    finally:
        conn.close()


def render_alchemy_diagram_svg(
    diagram_type: Literal["seven_metals_tria_prima", "symbols_123_table", "symbol_plate", "atalanta_fugue_emblem"] = "seven_metals_tria_prima",
    symbols: list[str] | None = None,
    emblem_number: StrictInt = 1,
    outline_text: StrictBool = True,
    theme: Literal["wax_parchment", "monochrome_etch"] = "wax_parchment",
    emit_stroke_ir: StrictBool = False,
) -> dict[str, Any]:
    """Deterministically render Renaissance Alchemy vector SVG plates (Seven Metals & Tria Prima, 123 Symbols Table, custom 1..12 Symbol Plate, or Michael Maier 1618 Atalanta Fugiens 3-voice canon fugue & 6-line Latin elegiac emblem 1..50) using ALCHEMICAL_123_DUCTUS single-stroke paths (Tool #31)."""
    if diagram_type not in ("seven_metals_tria_prima", "symbols_123_table", "symbol_plate", "atalanta_fugue_emblem"):
        raise ValueError(f"不支持的 diagram_type: {diagram_type!r}")
    emb_num = _check_strict_int("emblem_number", emblem_number, lo=1, hi=50)
    assert emb_num is not None
    if not isinstance(outline_text, bool):
        raise ValueError("outline_text 必须为 bool")
    if not isinstance(emit_stroke_ir, bool):
        raise ValueError("emit_stroke_ir 必须为 bool")
    if symbols is not None and diagram_type != "symbol_plate":
        raise ValueError("symbols 参数仅适用于 diagram_type='symbol_plate'")
    if emb_num != 1 and diagram_type != "atalanta_fugue_emblem":
        raise ValueError("emblem_number 仅适用于 diagram_type='atalanta_fugue_emblem'")
    if symbols is not None and (not isinstance(symbols, list) or not (1 <= len(symbols) <= 12)):
        raise ValueError("symbols 必须为长度 1..12 的非空字符串列表")

    res = alch_render.render_alchemy_diagram(
        CANON_DB_PATH,
        diagram_type=diagram_type,
        out_dir=OUTPUT_SVG_DIR / "alchemy",
        outline_text=outline_text,
        theme=theme,
        emit_stroke_ir=emit_stroke_ir,
        symbols=symbols,
        use_param_hash_filename=True,
        emblem_number=emb_num,
    )
    res["svg_sha256_prefix"] = _svg_fingerprint(Path(res["svg_path"]))
    return res




_VALID_PGM_MODES = ("spells_fts", "spell_detail", "voces_magicae", "schemata", "charakteres", "homeromanteion", "coptic", "coptic_magical")


def query_pgm_papyri_and_charakteres(
    mode: Literal["spells_fts", "spell_detail", "voces_magicae", "schemata", "charakteres", "homeromanteion", "coptic", "coptic_magical"] = "spells_fts",
    query: str | None = None,
    pgm_or_spell_id: str | None = None,
    ritual_category: str | None = None,
    target_isopsephy: StrictInt | None = None,
    palindromes_only: StrictBool = False,
    dice: list[StrictInt] | None = None,
    epic_source: Literal["all", "Iliad", "Odyssey", "lacuna", "unknown_lacuna"] = "all",
    coptic_dialect: str | None = None,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """Query Greek & Coptic Magical Papyri (PGM & Supplementum Magicum DCLP CC-BY-3.0, Kenyon 1893 PD), 216-throw Homeromanteion oracle verses, single-table ODbL-isolated Coptic magical texts, Voces Magicae, Schēmata, and 24 Charakteres (Tool #32)."""
    if mode not in _VALID_PGM_MODES:
        raise ValueError(f"非法 mode={mode!r}（允许: {_VALID_PGM_MODES}）")
    if not isinstance(palindromes_only, bool):
        raise ValueError("palindromes_only 必须为 bool")
    if epic_source not in ("all", "Iliad", "Odyssey", "lacuna", "unknown_lacuna"):
        raise ValueError(f"非法 epic_source={epic_source!r}")
    lim = _check_strict_int("limit", limit, lo=1, hi=250)
    assert lim is not None
    iso_target = _check_strict_int("target_isopsephy", target_isopsephy, lo=1, hi=100000, allow_none=True)

    conn = _ro_conn()
    try:
        if mode == "spells_fts":
            if query is not None and query.strip():
                fts_q = _sanitize_fts5_query(query.strip())
                sql = (
                    "SELECT t.spell_id, t.pgm_id, t.tm_id, t.shelfmark, t.dating_ce, t.provenance_place, "
                    "t.ritual_category, t.greek_excerpt, t.summary_en, t.summary_zh, t.locator, t.witness_id "
                    "FROM pgm_papyri_fts f JOIN pgm_papyri_texts t ON f.rowid = t.rowid "
                    "WHERE pgm_papyri_fts MATCH ?"
                )
                params: list[Any] = [fts_q]
                if ritual_category is not None and ritual_category.strip():
                    sql += " AND LOWER(t.ritual_category) = LOWER(?)"
                    params.append(ritual_category.strip())
                sql += " ORDER BY bm25(pgm_papyri_fts) LIMIT ?"
                params.append(lim)
            else:
                sql = (
                    "SELECT spell_id, pgm_id, tm_id, shelfmark, dating_ce, provenance_place, "
                    "ritual_category, greek_excerpt, summary_en, summary_zh, locator, witness_id "
                    "FROM pgm_papyri_texts WHERE 1=1"
                )
                params = []
                if pgm_or_spell_id is not None and pgm_or_spell_id.strip():
                    esc = f"%{_escape_like(pgm_or_spell_id.strip())}%"
                    sql += " AND (LOWER(spell_id) LIKE LOWER(?) ESCAPE '\\' OR LOWER(pgm_id) LIKE LOWER(?) ESCAPE '\\')"
                    params.extend([esc, esc])
                if ritual_category is not None and ritual_category.strip():
                    sql += " AND LOWER(ritual_category) = LOWER(?)"
                    params.append(ritual_category.strip())
                sql += " ORDER BY spell_id ASC LIMIT ?"
                params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "spell_id": r[0], "pgm_id": r[1], "tm_id": r[2], "shelfmark": r[3],
                    "dating_ce": r[4], "provenance_place": r[5], "ritual_category": r[6],
                    "greek_excerpt": r[7], "summary_en": r[8], "summary_zh": r[9],
                    "locator": r[10], "witness_id": r[11],
                }
                for r in rows
            ]
            return {
                "tradition_id": "pgm_ancient_papyri",
                "mode": mode,
                "count": len(items),
                "spells": items,
                "copyright_compliance": "DCLP EpiDoc (CC-BY-3.0) & Kenyon 1893 (PD); zero Betz 1986 translations, zero NC data",
            }

        if mode == "spell_detail":
            key = (pgm_or_spell_id or query or "").strip()
            if not key:
                raise ValueError("mode='spell_detail' 必须提供 pgm_or_spell_id 或 query")
            row = conn.execute(
                "SELECT spell_id, pgm_id, tm_id, shelfmark, dating_ce, provenance_place, "
                "ritual_category, greek_excerpt, summary_en, summary_zh, locator, witness_id "
                "FROM pgm_papyri_texts WHERE LOWER(spell_id) = LOWER(?) OR LOWER(pgm_id) = LOWER(?)",
                (key, key),
            ).fetchone()
            if row is None:
                raise ValueError(f"未找到 PGM 文献段落: {key!r}")
            sid = row[0]
            voces_linked = [
                {"voces_id": v[0], "greek_formula": v[1], "transliteration": v[2], "isopsephy_value": v[3], "is_palindrome": bool(v[4])}
                for v in conn.execute(
                    "SELECT voces_id, greek_formula, transliteration, isopsephy_value, is_palindrome "
                    "FROM pgm_voces_magicae WHERE attestation_spell_id = ? ORDER BY voces_id",
                    (sid,),
                ).fetchall()
            ]
            schem_linked = [
                {"schema_id": sc[0], "schema_kind": sc[1], "title_en": sc[2], "base_formula": sc[3]}
                for sc in conn.execute(
                    "SELECT schema_id, schema_kind, title_en, base_formula "
                    "FROM pgm_schemata_templates WHERE attestation_spell_id = ? ORDER BY schema_id",
                    (sid,),
                ).fetchall()
            ]
            char_linked = [
                {"charakter_id": ch[0], "name_en": ch[1], "pgm_locator": ch[2], "ringlet_count": ch[3]}
                for ch in conn.execute(
                    "SELECT charakter_id, name_en, pgm_locator, ringlet_count "
                    "FROM pgm_charakteres_catalog WHERE attestation_spell_id = ? ORDER BY charakter_id",
                    (sid,),
                ).fetchall()
            ]
            return {
                "tradition_id": "pgm_ancient_papyri",
                "mode": mode,
                "spell": {
                    "spell_id": row[0], "pgm_id": row[1], "tm_id": row[2], "shelfmark": row[3],
                    "dating_ce": row[4], "provenance_place": row[5], "ritual_category": row[6],
                    "greek_excerpt": row[7], "summary_en": row[8], "summary_zh": row[9],
                    "locator": row[10], "witness_id": row[11],
                },
                "attested_voces_magicae": voces_linked,
                "attested_schemata": schem_linked,
                "attested_charakteres": char_linked,
            }

        if mode == "voces_magicae":
            sql = (
                "SELECT voces_id, greek_formula, transliteration, letter_count, isopsephy_value, "
                "digital_root, is_palindrome, vowel_counts_json, associated_planet_or_deity, "
                "function_note_en, function_note_zh, attestation_spell_id, locator, witness_id "
                "FROM pgm_voces_magicae WHERE 1=1"
            )
            params = []
            if iso_target is not None:
                sql += " AND isopsephy_value = ?"
                params.append(iso_target)
            if palindromes_only:
                sql += " AND is_palindrome = 1"
            if query is not None and query.strip():
                esc = f"%{_escape_like(query.strip())}%"
                sql += (
                    " AND (LOWER(voces_id) LIKE LOWER(?) ESCAPE '\\' OR greek_formula LIKE ? ESCAPE '\\' "
                    "OR LOWER(transliteration) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(associated_planet_or_deity) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(function_note_en) LIKE LOWER(?) ESCAPE '\\')"
                )
                params.extend([esc, esc, esc, esc, esc])
            sql += " ORDER BY isopsephy_value ASC, voces_id ASC LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "voces_id": r[0], "greek_formula": r[1], "transliteration": r[2],
                    "letter_count": r[3], "isopsephy_value": r[4], "digital_root": r[5],
                    "is_palindrome": bool(r[6]), "vowel_counts": json.loads(r[7]),
                    "associated_planet_or_deity": r[8], "function_note_en": r[9],
                    "function_note_zh": r[10], "attestation_spell_id": r[11],
                    "locator": r[12], "witness_id": r[13],
                }
                for r in rows
            ]
            return {
                "tradition_id": "pgm_ancient_papyri",
                "mode": mode,
                "count": len(items),
                "voces_magicae": items,
            }

        if mode == "schemata":
            sql = (
                "SELECT schema_id, schema_kind, title_en, title_zh, voces_id, attestation_spell_id, "
                "base_formula, rows_json, row_count, total_chars, locator, witness_id "
                "FROM pgm_schemata_templates WHERE 1=1"
            )
            params = []
            if query is not None and query.strip():
                esc = f"%{_escape_like(query.strip())}%"
                sql += (
                    " AND (LOWER(schema_id) LIKE LOWER(?) ESCAPE '\\' OR LOWER(schema_kind) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(title_en) LIKE LOWER(?) ESCAPE '\\' OR base_formula LIKE ? ESCAPE '\\')"
                )
                params.extend([esc, esc, esc, esc])
            sql += " ORDER BY schema_id ASC LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "schema_id": r[0], "schema_kind": r[1], "title_en": r[2], "title_zh": r[3],
                    "voces_id": r[4], "attestation_spell_id": r[5], "base_formula": r[6],
                    "rows": json.loads(r[7]), "row_count": r[8], "total_chars": r[9],
                    "locator": r[10], "witness_id": r[11],
                }
                for r in rows
            ]
            return {
                "tradition_id": "pgm_ancient_papyri",
                "mode": mode,
                "count": len(items),
                "schemata": items,
            }

        if mode == "homeromanteion":
            sql = (
                "SELECT throw_index, die_1, die_2, die_3, greek_dice_label, attestation_status, "
                "papyrus_witness_note, epic_source, epic_book, epic_line, epic_locus, greek_hexameter, "
                "english_butler_pd, oracular_gist_en, oracular_gist_zh, witness_id, locator "
                "FROM pgm_homeromanteion_216 WHERE 1=1"
            )
            params = []
            if dice is not None:
                if not isinstance(dice, list) or len(dice) != 3 or any(isinstance(x, bool) or not isinstance(x, int) or not (1 <= x <= 6) for x in dice):
                    raise ValueError("dice 必须为包含 3 个 1..6 整数的列表")
                sql += " AND die_1 = ? AND die_2 = ? AND die_3 = ?"
                params.extend(dice)
            if epic_source != "all":
                if epic_source in ("lacuna", "unknown_lacuna"):
                    sql += " AND attestation_status = 'papyrus_lacuna'"
                else:
                    sql += " AND epic_source = ?"
                    params.append(epic_source)
            if query is not None and query.strip():
                esc = f"%{_escape_like(query.strip())}%"
                sql += (
                    " AND (greek_dice_label = ? OR LOWER(COALESCE(epic_locus, '')) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(COALESCE(greek_hexameter, '')) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(COALESCE(english_butler_pd, '')) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(oracular_gist_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(oracular_gist_zh) LIKE LOWER(?) ESCAPE '\\')"
                )
                params.extend([query.strip(), esc, esc, esc, esc, esc])
            sql += " ORDER BY throw_index ASC LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "throw_index": r[0], "dice": [r[1], r[2], r[3]], "greek_dice_label": r[4],
                    "attestation_status": r[5], "papyrus_witness_note": r[6], "epic_source": r[7],
                    "epic_book": r[8], "epic_line": r[9], "epic_locus": r[10], "greek_hexameter": r[11],
                    "english_butler_pd": r[12], "oracular_gist_en": r[13], "oracular_gist_zh": r[14],
                    "witness_id": r[15], "locator": r[16],
                }
                for r in rows
            ]
            return {
                "tradition_id": "pgm_ancient_papyri",
                "mode": mode,
                "count": len(items),
                "throws": items,
                "copyright_compliance": "P.Lond. I 121 / P.Oxy. LVI 3831 / P.Bon. 3 + Monro-Allen OCT (tlg0012) + Samuel Butler (1898/1900 PD)",
            }

        if mode in ("coptic", "coptic_magical"):
            if query is not None and query.strip():
                fts_q = '"' + query.strip().replace('"', '""') + '"'
                sql = (
                    "SELECT c.coptic_text_id, c.kyprianos_id, c.tm_id, c.shelfmark, c.dialect, "
                    "c.dating_ce, c.ritual_category, c.coptic_excerpt, c.summary_en, "
                    "c.summary_zh, c.locator, c.witness_id "
                    "FROM pgm_coptic_fts f JOIN pgm_coptic_magical_texts c ON f.rowid = c.rowid "
                    "WHERE pgm_coptic_fts MATCH ?"
                )
                params = [fts_q]
                if coptic_dialect is not None and coptic_dialect.strip():
                    sql += " AND LOWER(c.dialect) = LOWER(?)"
                    params.append(coptic_dialect.strip())
                if ritual_category is not None and ritual_category.strip():
                    sql += " AND LOWER(c.ritual_category) = LOWER(?)"
                    params.append(ritual_category.strip())
                sql += " ORDER BY bm25(pgm_coptic_fts) LIMIT ?"
                params.append(lim)
            else:
                sql = (
                    "SELECT coptic_text_id, kyprianos_id, tm_id, shelfmark, dialect, "
                    "dating_ce, ritual_category, coptic_excerpt, summary_en, "
                    "summary_zh, locator, witness_id "
                    "FROM pgm_coptic_magical_texts WHERE 1=1"
                )
                params = []
                if coptic_dialect is not None and coptic_dialect.strip():
                    sql += " AND LOWER(dialect) = LOWER(?)"
                    params.append(coptic_dialect.strip())
                if ritual_category is not None and ritual_category.strip():
                    sql += " AND LOWER(ritual_category) = LOWER(?)"
                    params.append(ritual_category.strip())
                sql += " ORDER BY coptic_text_id ASC LIMIT ?"
                params.append(lim)
            rows = conn.execute(sql, params).fetchall()
            items = [
                {
                    "coptic_text_id": r[0], "kyprianos_id": r[1], "tm_id": r[2],
                    "shelfmark": r[3], "dialect": r[4], "dating_ce": r[5],
                    "ritual_category": r[6], "coptic_excerpt": r[7], "summary_en": r[8],
                    "summary_zh": r[9], "locator": r[10], "witness_id": r[11],
                }
                for r in rows
            ]
            return {
                "tradition_id": "pgm_ancient_papyri",
                "mode": mode,
                "count": len(items),
                "coptic_texts": items,
                "table_license_boundary": "ODbL-1.0 (strictly isolated to pgm_coptic_magical_texts; Coptic Scriptorium & Kyprianos Database; zero NC files)",
            }

        # mode == "charakteres"
        sql = (
            "SELECT charakter_id, name_en, name_zh, attestation_spell_id, shelfmark, pgm_locator, "
            "stem_stroke_count, ringlet_count, geometry_sha256, ritual_usage_en, ritual_usage_zh, witness_id "
            "FROM pgm_charakteres_catalog WHERE 1=1"
        )
        params = []
        filter_tok = (pgm_or_spell_id or query or "").strip()
        if filter_tok:
            esc = f"%{_escape_like(filter_tok)}%"
            sql += (
                " AND (LOWER(charakter_id) LIKE LOWER(?) ESCAPE '\\' OR LOWER(name_en) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(attestation_spell_id) LIKE LOWER(?) ESCAPE '\\' OR LOWER(shelfmark) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(pgm_locator) LIKE LOWER(?) ESCAPE '\\')"
            )
            params.extend([esc, esc, esc, esc, esc])
        sql += " ORDER BY charakter_id ASC LIMIT ?"
        params.append(lim)
        rows = conn.execute(sql, params).fetchall()
        items = [
            {
                "charakter_id": r[0], "name_en": r[1], "name_zh": r[2],
                "attestation_spell_id": r[3], "shelfmark": r[4], "pgm_locator": r[5],
                "stem_stroke_count": r[6], "ringlet_count": r[7], "geometry_sha256": r[8],
                "ritual_usage_en": r[9], "ritual_usage_zh": r[10], "witness_id": r[11],
            }
            for r in rows
        ]
        return {
            "tradition_id": "pgm_ancient_papyri",
            "mode": mode,
            "count": len(items),
            "charakteres": items,
        }
    finally:
        conn.close()


def compute_greek_isopsephy_and_schema(
    greek_text: str | None = None,
    target_isopsephy: StrictInt | None = None,
    generate_schema: StrictBool = False,
    schema_kind: Literal["pterygoma_triangle", "climate_right_triangle", "vowel_7x7_square", "botrydon_diamond", "palindrome_ring"] = "pterygoma_triangle",
    find_matching_canon_voces: StrictBool = True,
) -> dict[str, Any]:
    """Deterministically compute Greek Milesian Isopsephy (24 classical capitals + archaic numerals Digamma/Stigma=6, Koppa=90, Sampi=900), palindrome status, seven-vowel distribution, optional PGM Schēma grid, and/or reverse-lookup equal-value canon Voces Magicae by target_isopsephy (Tool #33)."""
    if not isinstance(generate_schema, bool):
        raise ValueError("generate_schema 必须为 bool")
    if not isinstance(find_matching_canon_voces, bool):
        raise ValueError("find_matching_canon_voces 必须为 bool")
    if schema_kind not in VALID_SCHEMA_KINDS:
        raise ValueError(f"非法 schema_kind={schema_kind!r}（允许: {VALID_SCHEMA_KINDS}）")
    iso_target = _check_strict_int("target_isopsephy", target_isopsephy, lo=1, hi=1000000, allow_none=True)

    if greek_text is not None and (not isinstance(greek_text, str) or not greek_text.strip()):
        raise ValueError("greek_text 必须为非空希腊文字符串")
    if greek_text is None and iso_target is None:
        raise ValueError("greek_text 与 target_isopsephy 必须至少提供其一")
    if greek_text is None and generate_schema:
        raise ValueError("generate_schema=True 必须同时提供非空 greek_text")

    out: dict[str, Any] = {"tradition_id": "pgm_ancient_papyri"}
    lookup_val: int | None = iso_target

    if greek_text is not None:
        iso = compute_greek_isopsephy(greek_text)
        if iso["letter_count"] == 0:
            raise ValueError(f"输入字符串未包含任何有效希腊字母或古数符: {greek_text!r}")
        out["isopsephy"] = iso
        if generate_schema:
            out["schema_formation"] = generate_pgm_schema_grid(greek_text, schema_kind=schema_kind)
        if lookup_val is None:
            lookup_val = int(iso["total_value"])
        else:
            out["target_isopsephy"] = iso_target
            out["matches_target_isopsephy"] = (int(iso["total_value"]) == iso_target)
    else:
        out["target_isopsephy"] = iso_target

    if (find_matching_canon_voces or greek_text is None) and lookup_val is not None:
        conn = _ro_conn()
        try:
            peers = [
                {
                    "voces_id": r[0], "greek_formula": r[1], "transliteration": r[2],
                    "isopsephy_value": r[3], "is_palindrome": bool(r[4]),
                    "attestation_spell_id": r[5], "locator": r[6],
                }
                for r in conn.execute(
                    "SELECT voces_id, greek_formula, transliteration, isopsephy_value, is_palindrome, attestation_spell_id, locator "
                    "FROM pgm_voces_magicae WHERE isopsephy_value = ? ORDER BY voces_id",
                    (lookup_val,),
                ).fetchall()
            ]
            out["equal_isopsephy_canon_voces"] = peers
        finally:
            conn.close()
    return out


_VALID_PGM_DIAGRAM_TYPES = (*pgm_render.STANDARD_12_DIAGRAMS, "custom_schema")


def render_pgm_diagram_svg(
    diagram_type: Literal[
        "pterygoma_ablanathanalba",
        "pterygoma_akrammachamari",
        "vowel_square_7x7",
        "botrydon_iao",
        "ouroboros_59_palindrome",
        "stele_akephalos_pgm_v",
        "charakteres_pgm_i_apollo",
        "charakteres_pgm_iv_mithras",
        "charakteres_pgm_vii_homeromanteion",
        "charakteres_pgm_xii_ouroboros_ring",
        "charakteres_pgm_xiii_monad_ogdoad",
        "charakteres_table_24_reference",
        "custom_schema",
    ] = "pterygoma_ablanathanalba",
    custom_voces: str | None = None,
    custom_schema_kind: Literal["pterygoma_triangle", "climate_right_triangle", "vowel_7x7_square", "botrydon_diamond", "palindrome_ring"] = "pterygoma_triangle",
    custom_charakter_ids: list[str] | None = None,
    outline_text: StrictBool = True,
    theme: Literal["wax_parchment", "monochrome_etch"] = "wax_parchment",
    emit_stroke_ir: StrictBool = False,
) -> dict[str, Any]:
    """Deterministically render Greek Magical Papyri (PGM) vector SVG plates (12 canonical Schēmata, Akephalos Stele & Charakteres plates, or custom Greek Voces formation) using pure GREEK_27_DUCTUS and PGM_CHARAKTERES_DUCTUS single-line paths (Tool #34)."""
    if diagram_type not in _VALID_PGM_DIAGRAM_TYPES:
        raise ValueError(f"不支持的 PGM diagram_type: {diagram_type!r}")
    if not isinstance(outline_text, bool):
        raise ValueError("outline_text 必须为 bool")
    if not isinstance(emit_stroke_ir, bool):
        raise ValueError("emit_stroke_ir 必须为 bool")
    if theme not in ("wax_parchment", "monochrome_etch"):
        raise ValueError(f"不支持的 theme: {theme!r}")
    if diagram_type != "custom_schema" and (
        custom_voces is not None or custom_charakter_ids is not None or custom_schema_kind != "pterygoma_triangle"
    ):
        raise ValueError("custom_voces / custom_schema_kind / custom_charakter_ids 仅适用于 diagram_type='custom_schema'")
    if custom_charakter_ids is not None and (not isinstance(custom_charakter_ids, list) or len(custom_charakter_ids) > 8):
        raise ValueError("custom_charakter_ids 必须为长度 0..8 的列表")

    res = pgm_render.render_pgm_diagram(
        CANON_DB_PATH,
        diagram_type=diagram_type,
        out_dir=OUTPUT_SVG_DIR / "pgm",
        outline_text=outline_text,
        theme=theme,
        emit_stroke_ir=emit_stroke_ir,
        custom_voces=custom_voces,
        custom_schema_kind=custom_schema_kind,
        custom_charakter_ids=custom_charakter_ids,
        use_param_hash_filename=True,
    )
    res["svg_sha256_prefix"] = _svg_fingerprint(Path(res["svg_path"]))
    return res


def export_kicad_pcb_talisman(
    entity_id: str,
    diameter_mm: StrictNum = 80.0,
    board_shape: Literal["auto", "circle", "rounded_rect"] = "auto",
    corner_radius_mm: StrictNum = 3.0,
    bail_hole_mm: StrictNum = 3.2,
    duplex_back_entity_id: str | None = None,
    mirror_back: StrictBool = True,
    surface_finish: Literal["enig_exposed_gold", "solder_mask_relief", "silkscreen_art"] = "enig_exposed_gold",
    min_trace_width_mm: StrictNum = 0.18,
    edge_clearance_mm: StrictNum = 0.45,
    mask_expansion_mm: StrictNum = 0.05,
    chord_tol_mm: StrictNum = 0.03,
    ornament_crosses: StrictBool = True,
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
) -> dict[str, Any]:
    """Export factory-ready double-sided ENIG gold KiCad 7/8/9 .kicad_pcb (even-odd hole-preserving CDT polygons), RS-274X Gerber + Excellon drill .zip, and .pcb.audit.json across all 9 traditions / 160 addressable seals (100 baseline + 3 Tree of Life topologies + 7 agrippa:woodcut_1533:<planet> + 50 alchemy:atalanta_emblem:01..50) (Tool #35)."""
    diameter_mm = _check_finite_float("diameter_mm", diameter_mm)
    corner_radius_mm = _check_finite_float("corner_radius_mm", corner_radius_mm)
    bail_hole_mm = _check_finite_float("bail_hole_mm", bail_hole_mm)
    min_trace_width_mm = _check_finite_float("min_trace_width_mm", min_trace_width_mm)
    edge_clearance_mm = _check_finite_float("edge_clearance_mm", edge_clearance_mm)
    mask_expansion_mm = _check_finite_float("mask_expansion_mm", mask_expansion_mm)
    chord_tol_mm = _check_finite_float("chord_tol_mm", chord_tol_mm)
    if not isinstance(mirror_back, bool) or not isinstance(ornament_crosses, bool):
        raise ValueError("mirror_back / ornament_crosses 必须为布尔值")
    if board_shape not in ("auto", "circle", "rounded_rect"):
        raise ValueError(f"非法 board_shape={board_shape!r}")
    if surface_finish not in ("enig_exposed_gold", "solder_mask_relief", "silkscreen_art"):
        raise ValueError(f"非法 surface_finish={surface_finish!r}")
    if edition_variant not in ("sloane_3188_text", "sloane_3188_fol30r"):
        raise ValueError(f"非法 edition_variant={edition_variant!r}")
    fab_dir = OUTPUT_SVG_DIR / "fabrication"
    return _load_export_kicad_pcb().export_kicad_pcb_talisman(
        sqlite_path=CANON_DB_PATH,
        entity_id=entity_id,
        diameter_mm=diameter_mm,
        board_shape=board_shape,
        corner_radius_mm=corner_radius_mm,
        bail_hole_mm=bail_hole_mm,
        duplex_back_entity_id=duplex_back_entity_id,
        mirror_back=mirror_back,
        surface_finish=surface_finish,
        min_trace_width_mm=min_trace_width_mm,
        edge_clearance_mm=edge_clearance_mm,
        mask_expansion_mm=mask_expansion_mm,
        chord_tol_mm=chord_tol_mm,
        ornament_crosses=ornament_crosses,
        edition_variant=edition_variant,
        out_dir=fab_dir,
    )


def export_3d_talisman_stl(
    entity_id: str,
    artifact_mode: Literal["relief_talisman", "intaglio_mold", "wax_seal_stamp"] = "relief_talisman",
    diameter_mm: StrictNum | None = None,
    board_shape: Literal["auto", "circle", "rounded_rect"] = "auto",
    corner_radius_mm: StrictNum = 3.0,
    base_thickness_mm: StrictNum | None = None,
    relief_depth_mm: StrictNum | None = None,
    rim_bezel_width_mm: StrictNum = 1.4,
    bail_hole_mm: StrictNum = 0.0,
    duplex_back_entity_id: str | None = None,
    mirror_back: StrictBool = True,
    include_handle: StrictBool = False,
    handle_height_mm: StrictNum = 12.0,
    min_feature_width_mm: StrictNum = 0.28,
    chord_tol_mm: StrictNum = 0.04,
    ornament_crosses: StrictBool = True,
    edition_variant: Literal["sloane_3188_text", "sloane_3188_fol30r"] = "sloane_3188_text",
) -> dict[str, Any]:
    """Export strictly watertight 2-manifold binary 3D .stl (relief_talisman coin, intaglio_mold, or X-mirrored wax_seal_stamp) + .stl.audit.json across all 9 traditions / 160 addressable seals (100 baseline + 3 Tree of Life topologies + 7 agrippa:woodcut_1533:<planet> + 50 alchemy:atalanta_emblem:01..50) (Tool #36)."""
    diameter_mm = _check_finite_float("diameter_mm", diameter_mm, allow_none=True)
    corner_radius_mm = _check_finite_float("corner_radius_mm", corner_radius_mm)
    base_thickness_mm = _check_finite_float("base_thickness_mm", base_thickness_mm, allow_none=True)
    relief_depth_mm = _check_finite_float("relief_depth_mm", relief_depth_mm, allow_none=True)
    rim_bezel_width_mm = _check_finite_float("rim_bezel_width_mm", rim_bezel_width_mm)
    bail_hole_mm = _check_finite_float("bail_hole_mm", bail_hole_mm)
    handle_height_mm = _check_finite_float("handle_height_mm", handle_height_mm)
    min_feature_width_mm = _check_finite_float("min_feature_width_mm", min_feature_width_mm)
    chord_tol_mm = _check_finite_float("chord_tol_mm", chord_tol_mm)
    if not isinstance(mirror_back, bool) or not isinstance(include_handle, bool) or not isinstance(ornament_crosses, bool):
        raise ValueError("mirror_back / include_handle / ornament_crosses 必须为布尔值")
    if artifact_mode not in ("relief_talisman", "intaglio_mold", "wax_seal_stamp"):
        raise ValueError(f"非法 artifact_mode={artifact_mode!r}")
    if board_shape not in ("auto", "circle", "rounded_rect"):
        raise ValueError(f"非法 board_shape={board_shape!r}")
    if edition_variant not in ("sloane_3188_text", "sloane_3188_fol30r"):
        raise ValueError(f"非法 edition_variant={edition_variant!r}")
    fab_dir = OUTPUT_SVG_DIR / "fabrication"
    return _load_export_stl_3d().export_3d_talisman_stl(
        sqlite_path=CANON_DB_PATH,
        entity_id=entity_id,
        artifact_mode=artifact_mode,
        diameter_mm=diameter_mm,
        board_shape=board_shape,
        corner_radius_mm=corner_radius_mm,
        base_thickness_mm=base_thickness_mm,
        relief_depth_mm=relief_depth_mm,
        rim_bezel_width_mm=rim_bezel_width_mm,
        bail_hole_mm=bail_hole_mm,
        duplex_back_entity_id=duplex_back_entity_id,
        mirror_back=mirror_back,
        include_handle=include_handle,
        handle_height_mm=handle_height_mm,
        min_feature_width_mm=min_feature_width_mm,
        chord_tol_mm=chord_tol_mm,
        ornament_crosses=ornament_crosses,
        edition_variant=edition_variant,
        out_dir=fab_dir,
    )



def consult_pgm_homeromanteion(
    dice: list[StrictInt] | None = None,
    seed: str | None = None,
    question: str = "",
    day_of_month: StrictInt | None = None,
    time_of_day: Literal["morning", "midday", "afternoon_evening"] | None = None,
    search_query: str | None = None,
    epic_filter: Optional[Literal["Iliad", "Odyssey", "papyrus_lacuna"]] = None,
    limit: StrictInt = 20,
) -> dict[str, Any]:
    """Execute a read-only consultation or corpus search/filter of the 216-throw Greek Magical Papyri Homeromanteion (PGM VII.1-148 / P.Lond. I 121 + P.Oxy. LVI 3831 + P.Bon. 3) with 30-day Hemerologion timing validation (PGM VII.155-167), Athena acrostic metadata, Phoebus Apollo opening prayer, and line-verified Samuel Butler (1898/1900 PD) translation (Tool #37)."""
    from mcp_server.homeromanteion import HOMEROMANTEION_APOLLO_PRAYER, HOMEROMANTEION_ATHENA_ACROSTIC, consult_homeromanteion, evaluate_hemerologion

    if dice is not None:
        if not isinstance(dice, list) or len(dice) != 3 or any(isinstance(x, bool) or not isinstance(x, int) or not (1 <= x <= 6) for x in dice):
            raise ValueError("dice 必须为包含 3 个 1..6 整数的列表")
    dom = _check_strict_int("day_of_month", day_of_month, lo=1, hi=30, allow_none=True)
    lim = _check_strict_int("limit", limit, lo=1, hi=216)
    if time_of_day is not None and time_of_day not in ("morning", "midday", "afternoon_evening"):
        raise ValueError(f"非法 time_of_day={time_of_day!r}")
    if not isinstance(question, str):
        raise ValueError("question 必须为字符串")
    if search_query is not None and not isinstance(search_query, str):
        raise ValueError("search_query 必须为字符串或 None")
    if epic_filter is not None and epic_filter not in ("Iliad", "Odyssey", "papyrus_lacuna"):
        raise ValueError(f"非法 epic_filter={epic_filter!r}（仅支持 Iliad / Odyssey / papyrus_lacuna）")

    if search_query is not None or epic_filter is not None:
        if dice is not None or seed is not None:
            raise ValueError("search_query / epic_filter 检索过滤模式与 dice / seed 投骰占问模式互斥，请勿同时传入")
        if search_query is not None and not search_query.strip() and epic_filter is None:
            raise ValueError("search_query 不能为空白字符串")
        conn = _ro_conn()
        try:
            sql = (
                "SELECT throw_index, die_1, die_2, die_3, greek_dice_label, attestation_status, "
                "papyrus_witness_note, epic_source, epic_book, epic_line, epic_locus, greek_hexameter, "
                "english_butler_pd, oracular_gist_en, oracular_gist_zh, witness_id, locator "
                "FROM pgm_homeromanteion_216 WHERE 1=1"
            )
            params: list[Any] = []
            if epic_filter == "papyrus_lacuna":
                sql += " AND attestation_status = 'papyrus_lacuna'"
            elif epic_filter in ("Iliad", "Odyssey"):
                sql += " AND epic_source = ?"
                params.append(epic_filter)
            if search_query is not None and search_query.strip():
                esc = f"%{_escape_like(search_query.strip())}%"
                sql += (
                    " AND (LOWER(greek_dice_label) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(COALESCE(epic_locus, '')) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(COALESCE(greek_hexameter, '')) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(COALESCE(english_butler_pd, '')) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(oracular_gist_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(oracular_gist_zh) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(locator) LIKE LOWER(?) ESCAPE '\\')"
                )
                params.extend([esc] * 7)
            sql += " ORDER BY throw_index ASC LIMIT ?"
            params.append(lim)
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
        items = [
            {
                "throw_index": r[0], "dice": [r[1], r[2], r[3]], "greek_dice_label": r[4],
                "attestation_status": r[5], "papyrus_witness_note": r[6], "epic_source": r[7],
                "epic_book": r[8], "epic_line": r[9], "epic_locus": r[10], "greek_hexameter": r[11],
                "english_butler_pd": r[12], "oracular_gist_en": r[13], "oracular_gist_zh": r[14],
                "witness_id": r[15], "locator": r[16],
            }
            for r in rows
        ]
        return {
            "tradition_id": "pgm_ancient_papyri",
            "oracle_system": "Homeromanteion (PGM VII.1-148 / P.Lond. I 121 + P.Oxy. LVI 3831 + P.Bon. 3)",
            "casting_method": "corpus_search",
            "search_query": search_query,
            "epic_filter": epic_filter,
            "limit": lim,
            "count": len(items),
            "throws": items,
            "calendar_ruling": evaluate_hemerologion(day_of_month=dom, time_of_day=time_of_day),
            "apollo_opening_prayer": HOMEROMANTEION_APOLLO_PRAYER,
            "athena_acrostic": HOMEROMANTEION_ATHENA_ACROSTIC,
            "copyright_compliance": "P.Lond. I 121 / P.Oxy. LVI 3831 / P.Bon. 3 + Monro-Allen OCT (tlg0012) + Samuel Butler (1898/1900 PD)",
        }

    return consult_homeromanteion(
        CANON_DB_PATH,
        dice=dice,
        seed=seed,
        day_of_month=dom,
        time_of_day=time_of_day,
        question=question,
    )


def render_homeromanteion_oracle_svg(
    dice: list[StrictInt] | None = None,
    seed: str | None = None,
    question: str = "",
    day_of_month: StrictInt | None = None,
    time_of_day: Literal["morning", "midday", "afternoon_evening"] | None = None,
    theme: Literal["papyrus", "obsidian"] = "papyrus",
    outline_text: StrictBool = True,
    emit_stroke_ir: StrictBool = False,
) -> dict[str, Any]:
    """Render a deterministic Homeromanteion Oracle Stele SVG plate (3 classical dice with Milesian numerals α..ϛ, Apollo invocation, polytonic Homeric hexameter outlined to zero <text> paths, Butler PD translation, PGM VII Charakteres, and optional Ritual Stroke-IR JSON) (Tool #38)."""
    if not isinstance(outline_text, bool):
        raise ValueError("outline_text 必须为 bool")
    if not isinstance(emit_stroke_ir, bool):
        raise ValueError("emit_stroke_ir 必须为 bool")
    if theme not in ("papyrus", "obsidian"):
        raise ValueError(f"非法 theme={theme!r}（仅允许 'papyrus' 或 'obsidian'）")
    if dice is not None:
        if not isinstance(dice, list) or len(dice) != 3 or any(isinstance(x, bool) or not isinstance(x, int) or not (1 <= x <= 6) for x in dice):
            raise ValueError("dice 必须为包含 3 个 1..6 整数的列表")
    dom = _check_strict_int("day_of_month", day_of_month, lo=1, hi=30, allow_none=True)
    if time_of_day is not None and time_of_day not in ("morning", "midday", "afternoon_evening"):
        raise ValueError(f"非法 time_of_day={time_of_day!r}")
    res = pgm_render.render_homeromanteion_svg(
        CANON_DB_PATH,
        dice=dice,
        seed=seed,
        question=question,
        day_of_month=dom,
        time_of_day=time_of_day,
        out_dir=OUTPUT_SVG_DIR / "pgm",
        theme=theme,
        outline_text=outline_text,
        emit_stroke_ir=emit_stroke_ir,
        use_param_hash_filename=True,
    )
    res["svg_sha256_prefix"] = _svg_fingerprint(Path(res["svg_path"]))
    return res


def query_kabbalah_tree_and_advanced_gematria(
    topology: Literal["all", "gra", "ari", "kircher_1652"] = "all",
    sephirah_number: StrictInt | None = None,
    path_number_32: StrictInt | None = None,
    hebrew_letter: str | None = None,
    hebrew_text_for_gematria: str | None = None,
    include_ana_bekoach_42: StrictBool = False,
) -> dict[str, Any]:
    """Query the 10 Sephiroth, 22 Tree of Life Paths across 3 historical topologies (Gra, Ari/Lurianic, Kircher 1652 Oedipus Aegyptiacus), advanced Hebrew Gematria (Siduri/Kidmi/Perati/Aiq Beker/4-World Milui 72-63-45-52), and real-time 42-Letter Name Notarikon from Ana BeKoach (Tool #39, pure read-only)."""
    if topology not in ("all", "gra", "ari", "kircher_1652"):
        raise ValueError(f"非法 topology={topology!r}（仅允许 all / gra / ari / kircher_1652）")
    s_num = _check_strict_int("sephirah_number", sephirah_number, lo=1, hi=10, allow_none=True)
    p_num = _check_strict_int("path_number_32", path_number_32, lo=11, hi=32, allow_none=True)
    if not isinstance(include_ana_bekoach_42, bool):
        raise ValueError("include_ana_bekoach_42 必须为布尔值")

    adv_gem = None
    if hebrew_text_for_gematria is not None and hebrew_text_for_gematria.strip():
        adv_gem = heb_gem.compute_advanced_hebrew_gematria(hebrew_text_for_gematria.strip())

    ana_42 = heb_gem.derive_ana_bekoach_42_name() if include_ana_bekoach_42 else None

    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        s_sql = "SELECT * FROM kabbalah_sephiroth_10"
        s_params: list[Any] = []
        if s_num is not None:
            s_sql += " WHERE sephirah_number = ?"
            s_params.append(s_num)
        s_sql += " ORDER BY sephirah_number ASC"
        sephiroth = [dict(r) for r in conn.execute(s_sql, s_params).fetchall()]

        p_sql = "SELECT * FROM kabbalah_tree_paths_22 WHERE 1=1"
        p_params: list[Any] = []
        if p_num is not None:
            p_sql += " AND path_number_32 = ?"
            p_params.append(p_num)
        if hebrew_letter and hebrew_letter.strip():
            p_sql += " AND hebrew_letter = ?"
            p_params.append(hebrew_letter.strip())
        p_sql += " ORDER BY path_number_32 ASC"
        raw_paths = [dict(r) for r in conn.execute(p_sql, p_params).fetchall()]
    finally:
        conn.close()

    paths = []
    for rp in raw_paths:
        if topology == "all":
            paths.append(rp)
        elif topology == "gra":
            paths.append({
                "path_number_32": rp["path_number_32"],
                "letter_index": rp["letter_index"],
                "hebrew_letter": rp["hebrew_letter"],
                "letter_class": rp["letter_class"],
                "from_sephirah": rp["gra_from_sephirah"],
                "to_sephirah": rp["gra_to_sephirah"],
                "axis_kind": rp["gra_axis_kind"],
                "topology_divergence_note": rp["topology_divergence_note"],
                "witness_id": rp["witness_id"],
                "locator": rp["locator"],
            })
        elif topology == "ari":
            paths.append({
                "path_number_32": rp["path_number_32"],
                "letter_index": rp["letter_index"],
                "hebrew_letter": rp["hebrew_letter"],
                "letter_class": rp["letter_class"],
                "from_sephirah": rp["ari_from_sephirah"],
                "to_sephirah": rp["ari_to_sephirah"],
                "axis_kind": rp["ari_axis_kind"],
                "topology_divergence_note": rp["topology_divergence_note"],
                "witness_id": rp["witness_id"],
                "locator": rp["locator"],
            })
        else:
            paths.append({
                "path_number_32": rp["path_number_32"],
                "letter_index": rp["letter_index"],
                "hebrew_letter": rp["hebrew_letter"],
                "letter_class": rp["letter_class"],
                "from_sephirah": rp["kircher_from_sephirah"],
                "to_sephirah": rp["kircher_to_sephirah"],
                "axis_kind": rp["kircher_axis_kind"],
                "topology_divergence_note": rp["topology_divergence_note"],
                "witness_id": rp["kircher_witness_id"],
                "locator": rp["locator"],
            })

    out: dict[str, Any] = {
        "tradition_id": "kabbalah_sefer_yetzirah",
        "topology": topology,
        "sephiroth_count": len(sephiroth),
        "sephiroth": sephiroth,
        "paths_count": len(paths),
        "paths": paths,
        "witnesses": ["sefer_yetzirah_pd_hebrew", "kalisch_1877_sepher_yezirah", "kircher_1652_oedipus_aegyptiacus"],
    }
    if adv_gem is not None:
        out["advanced_gematria"] = adv_gem
    if ana_42 is not None:
        out["ana_bekoach_42"] = ana_42
    return out


def query_solomon_codices_and_book1(
    section: Literal["both", "book1", "variants"] = "both",
    chapter_number: StrictInt | None = None,
    category: str | None = None,
    pentacle_id: str | None = None,
    variant_category: Literal[
        "all",
        "hebrew_orthography_scribal",
        "versicle_scripture_diff",
        "color_and_metal_diff",
        "geometry_or_name_diff",
        "hebrew_maphteah_parallel",
    ] = "all",
    witness_filter: Literal["all", "mathers_1889_key_of_solomon", "gollancz_1914_maphteah_shelomo"] = "all",
    keyword: str | None = None,
    limit: StrictInt = 60,
) -> dict[str, Any]:
    """Query complete 18-chapter Key of Solomon Book I (with dynamically joined WLC Hebrew verses) and multi-manuscript / Gollancz 1914 Sepher Maphteah Shelomo pentacle variant collations (Tool #40, pure read-only; tip: for Book II's complete 23 ritual chapters and WLC Hebrew consecration verses, call `lookup_solomon_book2_rituals`)."""
    if section not in ("both", "book1", "variants"):
        raise ValueError(f"非法 section={section!r}（仅允许 both / book1 / variants）")
    ch_num = _check_strict_int("chapter_number", chapter_number, lo=1, hi=18, allow_none=True)
    lim = _check_strict_int("limit", limit, lo=1, hi=100)
    valid_vcats = {
        "all", "hebrew_orthography_scribal", "versicle_scripture_diff",
        "color_and_metal_diff", "geometry_or_name_diff", "hebrew_maphteah_parallel",
    }
    if variant_category not in valid_vcats:
        raise ValueError(f"非法 variant_category={variant_category!r}")
    if witness_filter not in ("all", "mathers_1889_key_of_solomon", "gollancz_1914_maphteah_shelomo"):
        raise ValueError(f"非法 witness_filter={witness_filter!r}")

    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        b1_list: list[dict[str, Any]] = []
        mv_list: list[dict[str, Any]] = []
        esc_kw = f"%{_escape_like(keyword.strip())}%" if (keyword and keyword.strip()) else None

        if section in ("both", "book1"):
            b1_sql = "SELECT * FROM solomon_book1_chapters WHERE 1=1"
            b1_params: list[Any] = []
            if ch_num is not None:
                b1_sql += " AND chapter_number = ?"
                b1_params.append(ch_num)
            if category and category.strip():
                b1_sql += " AND category = ?"
                b1_params.append(category.strip())
            if esc_kw is not None:
                b1_sql += " AND (title LIKE ? ESCAPE '\\' OR summary_en LIKE ? ESCAPE '\\' OR summary_zh LIKE ? ESCAPE '\\' OR excerpt_en LIKE ? ESCAPE '\\')"
                b1_params.extend([esc_kw] * 4)
            b1_sql += " ORDER BY chapter_number ASC LIMIT ?"
            b1_params.append(lim)
            for r in conn.execute(b1_sql, b1_params).fetchall():
                d = dict(r)
                d["divine_names_invoked"] = json.loads(d.pop("divine_names_invoked_json"))
                v_rows = conn.execute(
                    "SELECT v.seq_order, v.osis_id, v.mathers_citation, h.consonantal_hebrew "
                    "FROM solomon_book1_chapter_verses v JOIN hebrew_verses h ON v.osis_id = h.osis_id "
                    "WHERE v.chapter_id = ? ORDER BY v.seq_order ASC",
                    (d["entity_id"],),
                ).fetchall()
                d["biblical_verses"] = [dict(vr) for vr in v_rows]
                b1_list.append(d)

        if section in ("both", "variants"):
            mv_sql = (
                "SELECT m.*, h.consonantal_hebrew AS wlc_consonantal_hebrew "
                "FROM solomon_manuscript_variants m "
                "LEFT JOIN hebrew_verses h ON m.wlc_osis_id = h.osis_id WHERE 1=1"
            )
            mv_params: list[Any] = []
            if pentacle_id and pentacle_id.strip():
                mv_sql += " AND m.pentacle_id = ?"
                mv_params.append(pentacle_id.strip())
            if variant_category != "all":
                mv_sql += " AND m.variant_category = ?"
                mv_params.append(variant_category)
            if witness_filter != "all":
                mv_sql += " AND m.witness_id = ?"
                mv_params.append(witness_filter)
            if esc_kw is not None:
                mv_sql += (
                    " AND (m.manuscript_siglum LIKE ? ESCAPE '\\' OR m.mathers_1889_reading LIKE ? ESCAPE '\\' "
                    "OR m.wlc_or_manuscript_reading LIKE ? ESCAPE '\\' OR m.philological_note_en LIKE ? ESCAPE '\\' "
                    "OR m.philological_note_zh LIKE ? ESCAPE '\\')"
                )
                mv_params.extend([esc_kw] * 5)
            mv_sql += " ORDER BY m.variant_id ASC LIMIT ?"
            mv_params.append(lim)
            mv_list = [dict(r) for r in conn.execute(mv_sql, mv_params).fetchall()]
    finally:
        conn.close()

    return {
        "tradition_id": "solomon_clavicula_1889",
        "section": section,
        "book1_chapters_count": len(b1_list),
        "book1_chapters": b1_list,
        "manuscript_variants_count": len(mv_list),
        "manuscript_variants": mv_list,
        "witnesses": ["mathers_1889_key_of_solomon", "gollancz_1914_maphteah_shelomo"],
    }


def query_enochian_hierarchy_and_loagaeth(
    query_scope: Literal["all", "watchtower_hierarchy", "loagaeth_leaves", "governor_geography"] = "all",
    recension: Literal["all", "1584_original", "1587_raphael_recensed"] = "1587_raphael_recensed",
    tower: Literal["all", "air", "water", "earth", "fire"] = "all",
    hierarchy_tier: Literal[
        "all",
        "three_holy_names",
        "great_king",
        "six_seniors",
        "calvary_cross_calling",
        "calvary_cross_commanding",
        "kerubic_angel",
        "servient_angel",
    ] = "all",
    include_post_1888_synthesis: StrictBool = False,
    leaf_number: StrictInt | None = None,
    governor_query: str | None = None,
    toponym_status: Literal[
        "all",
        "ptolemaic_classical_attested",
        "ptolemaic_renaissance_orthographic_variant",
        "dee_angelic_chorographic_unmapped",
    ] = "all",
    limit: StrictInt = 100,
) -> dict[str, Any]:
    """Query materialized 400-entity Watchtower hierarchy (strictly isolating Dee 1584/1587 manuscripts from post-1888 Golden Dawn synthesis), BL Sloane MS 3189 Liber Loagaeth 49-leaf codicological catalog, and 91 Governors Ptolemaic geography mappings (Tool #41, pure read-only)."""
    if query_scope not in ("all", "watchtower_hierarchy", "loagaeth_leaves", "governor_geography"):
        raise ValueError(f"非法 query_scope={query_scope!r}")
    if recension not in ("all", "1584_original", "1587_raphael_recensed"):
        raise ValueError(f"非法 recension={recension!r}")
    if tower not in ("all", "air", "water", "earth", "fire"):
        raise ValueError(f"非法 tower={tower!r}")
    valid_tiers = {
        "all", "three_holy_names", "great_king", "six_seniors",
        "calvary_cross_calling", "calvary_cross_commanding", "kerubic_angel", "servient_angel",
    }
    if hierarchy_tier not in valid_tiers:
        raise ValueError(f"非法 hierarchy_tier={hierarchy_tier!r}")
    if not isinstance(include_post_1888_synthesis, bool):
        raise ValueError("include_post_1888_synthesis 必须为布尔值")
    l_num = _check_strict_int("leaf_number", leaf_number, lo=1, hi=49, allow_none=True)
    if toponym_status not in ("all", "ptolemaic_classical_attested", "ptolemaic_renaissance_orthographic_variant", "dee_angelic_chorographic_unmapped"):
        raise ValueError(f"非法 toponym_status={toponym_status!r}")
    lim = _check_strict_int("limit", limit, lo=1, hi=400)

    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        wt_items: list[dict[str, Any]] = []
        loag_items: list[dict[str, Any]] = []
        geo_items: list[dict[str, Any]] = []

        if query_scope in ("all", "watchtower_hierarchy"):
            w_sql = "SELECT * FROM enochian_watchtower_hierarchy WHERE 1=1"
            w_params: list[Any] = []
            if recension != "all":
                w_sql += " AND recension_id = ?"
                w_params.append(recension)
            if tower != "all":
                w_sql += " AND tower = ?"
                w_params.append(tower)
            if hierarchy_tier != "all":
                w_sql += " AND hierarchy_tier = ?"
                w_params.append(hierarchy_tier)
            w_sql += " ORDER BY entity_key ASC LIMIT ?"
            w_params.append(lim)
            for r in conn.execute(w_sql, w_params).fetchall():
                d = dict(r)
                d["coords"] = json.loads(d.pop("coords_json"))
                d["touches_1587_patch"] = bool(d["touches_1587_patch"])
                if not include_post_1888_synthesis:
                    d.pop("post_1888_synthesis_note", None)
                wt_items.append(d)

        if query_scope in ("all", "loagaeth_leaves"):
            l_sql = "SELECT * FROM enochian_loagaeth_leaves WHERE 1=1"
            l_params: list[Any] = []
            if l_num is not None:
                l_sql += " AND leaf_number = ?"
                l_params.append(l_num)
            l_sql += " ORDER BY leaf_number ASC LIMIT ?"
            l_params.append(lim)
            loag_items = [dict(r) for r in conn.execute(l_sql, l_params).fetchall()]

        if query_scope in ("all", "governor_geography"):
            g_sql = (
                "SELECT gg.*, a.name AS aethyr_name, g.home_domain, g.ministers "
                "FROM enochian_governor_geography_91 gg "
                "JOIN enochian_governors g ON gg.governor_number = g.governor_number "
                "JOIN enochian_aethyrs a ON gg.aethyr_number = a.aethyr_number WHERE 1=1"
            )
            g_params: list[Any] = []
            if toponym_status != "all":
                g_sql += " AND gg.toponym_status = ?"
                g_params.append(toponym_status)
            if governor_query and governor_query.strip():
                gq = governor_query.strip()
                if gq.isdigit():
                    g_sql += " AND gg.governor_number = ?"
                    g_params.append(int(gq))
                else:
                    esc_g = f"%{_escape_like(gq)}%"
                    g_sql += (
                        " AND (UPPER(gg.governor_name) = ? OR UPPER(a.name) = ? "
                        "OR gg.manuscript_region LIKE ? ESCAPE '\\' OR gg.ptolemaic_province_latin LIKE ? ESCAPE '\\' "
                        "OR gg.modern_region_equiv LIKE ? ESCAPE '\\')"
                    )
                    g_params.extend([gq.upper(), gq.upper(), esc_g, esc_g, esc_g])
            g_sql += " ORDER BY gg.governor_number ASC LIMIT ?"
            g_params.append(lim)
            geo_items = [dict(r) for r in conn.execute(g_sql, g_params).fetchall()]
    finally:
        conn.close()

    return {
        "tradition_id": "dee_enochian_1580s",
        "query_scope": query_scope,
        "include_post_1888_synthesis": include_post_1888_synthesis,
        "watchtower_hierarchy_count": len(wt_items),
        "watchtower_hierarchy": wt_items,
        "loagaeth_leaves_count": len(loag_items),
        "loagaeth_leaves": loag_items,
        "governor_geography_count": len(geo_items),
        "governor_geography": geo_items,
        "witnesses": ["bl_sloane_ms_3191_dee", "eebo_casaubon_1659_a37357", "bl_sloane_ms_3189_loagaeth"],
    }


_VALID_AGRIPPA_BODIES_11 = ("saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon", "fire", "air", "water", "earth")
_VALID_AGRIPPA_DOMAIN_CATS = ("animal_bird", "herb_plant", "humor_organ", "metal_mineral", "planetary_suffumigation", "stone_gem", "tree_resin")
_VALID_AGRIPPA_ARTIFACT_KINDS = ("planetary_seal", "intelligence_character", "spirit_character")


def query_agrippa_natural_magic_and_1533_seals(
    mode: Literal["natural_correspondences", "woodcut_seals_21", "planet_full_dossier"] = "planet_full_dossier",
    planet_or_element: str | None = None,
    domain_category: Optional[Literal["animal_bird", "herb_plant", "humor_organ", "metal_mineral", "planetary_suffumigation", "stone_gem", "tree_resin"]] = None,
    artifact_kind: Optional[Literal["planetary_seal", "intelligence_character", "spirit_character"]] = None,
    query: str | None = None,
    limit: StrictInt = 50,
) -> dict[str, Any]:
    """Query Agrippa 1533 Cologne Latin De Occulta Philosophia parallel natural magic correspondences (Book I stones, herbs, animals, suffumigations, metals/humours) and Book II Ch. 22 woodcut planetary seals, intelligence characters, and daemon characters (Tool #42, pure read-only)."""
    if mode not in ("natural_correspondences", "woodcut_seals_21", "planet_full_dossier"):
        raise ValueError(f"非法 mode={mode!r}（仅允许 natural_correspondences / woodcut_seals_21 / planet_full_dossier）")
    if domain_category is not None and domain_category not in _VALID_AGRIPPA_DOMAIN_CATS:
        raise ValueError(f"非法 domain_category={domain_category!r}")
    if artifact_kind is not None and artifact_kind not in _VALID_AGRIPPA_ARTIFACT_KINDS:
        raise ValueError(f"非法 artifact_kind={artifact_kind!r}")
    lim = _check_strict_int("limit", limit, lo=1, hi=100)
    assert lim is not None

    body_norm: str | None = None
    if planet_or_element is not None and planet_or_element.strip():
        body_norm = planet_or_element.strip().lower()
        if body_norm not in _VALID_AGRIPPA_BODIES_11:
            raise ValueError(f"非法 planet_or_element={planet_or_element!r}（允许: {_VALID_AGRIPPA_BODIES_11}）")
    if mode == "woodcut_seals_21" and body_norm is not None and body_norm not in _VALID_PLANETS_7:
        raise ValueError(f"woodcut_seals_21 仅适用于七曜行星，收到四元素 {body_norm!r}")

    esc_q = f"%{_escape_like(query.strip())}%" if (query is not None and query.strip()) else None
    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        corr_items: list[dict[str, Any]] = []
        seal_items: list[dict[str, Any]] = []
        kamea_summary: dict[str, Any] | None = None

        if mode in ("natural_correspondences", "planet_full_dossier"):
            c_sql = (
                "SELECT c.*, s.char AS alchemy_symbol_char, s.codepoint AS alchemy_symbol_codepoint "
                "FROM agrippa_natural_correspondences c "
                "LEFT JOIN alchemy_symbols_123 s ON c.alchemy_symbol_id = s.symbol_id WHERE 1=1"
            )
            c_params: list[Any] = []
            if body_norm is not None:
                c_sql += " AND c.governing_body = ?"
                c_params.append(body_norm)
            if domain_category is not None:
                c_sql += " AND c.domain_category = ?"
                c_params.append(domain_category)
            if esc_q is not None:
                c_sql += (
                    " AND (LOWER(c.entity_name_latin) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(c.entity_name_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR c.entity_name_zh LIKE ? ESCAPE '\\' "
                    "OR LOWER(c.latin_1533_excerpt) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(c.english_1651_excerpt) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(c.natural_virtue_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR c.natural_virtue_zh LIKE ? ESCAPE '\\')"
                )
                c_params.extend([esc_q] * 7)
            c_sql += " ORDER BY c.correspondence_id ASC LIMIT ?"
            c_params.append(lim)
            corr_items = [dict(r) for r in conn.execute(c_sql, c_params).fetchall()]

        if mode in ("woodcut_seals_21", "planet_full_dossier") and (body_norm is None or body_norm in _VALID_PLANETS_7):
            s_sql = "SELECT * FROM agrippa_planetary_seals_and_characters WHERE 1=1"
            s_params: list[Any] = []
            if body_norm is not None:
                s_sql += " AND planet = ?"
                s_params.append(body_norm)
            if artifact_kind is not None:
                s_sql += " AND artifact_kind = ?"
                s_params.append(artifact_kind)
            if esc_q is not None:
                s_sql += (
                    " AND (LOWER(COALESCE(associated_transliteration, '')) LIKE LOWER(?) ESCAPE '\\' "
                    "OR COALESCE(associated_hebrew_name, '') LIKE ? ESCAPE '\\' "
                    "OR LOWER(latin_1533_rubric) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(structural_description_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR structural_description_zh LIKE ? ESCAPE '\\')"
                )
                s_params.extend([esc_q] * 5)
            s_sql += " ORDER BY seal_id ASC LIMIT ?"
            s_params.append(lim)
            for r in conn.execute(s_sql, s_params).fetchall():
                d = dict(r)
                d["primitives"] = json.loads(d.pop("primitives_json"))
                seal_items.append(d)

        if mode == "planet_full_dossier" and body_norm in _VALID_PLANETS_7:
            kr = conn.execute(
                "SELECT entity_id, planet, grid_order, magic_constant, sum_total, witness_id, locator "
                "FROM agrippa_kameas WHERE planet = ?",
                (body_norm,),
            ).fetchone()
            if kr:
                kd = dict(kr)
                kd["canonical_names"] = [
                    dict(nr)
                    for nr in conn.execute(
                        "SELECT role, transliteration, hebrew_consonants, gematria_mode, gematria_value, locator "
                        "FROM agrippa_canonical_names WHERE entity_id = ? ORDER BY rowid ASC",
                        (kd["entity_id"],),
                    ).fetchall()
                ]
                kamea_summary = kd
    finally:
        conn.close()

    out: dict[str, Any] = {
        "tradition_id": "agrippa_1533",
        "mode": mode,
        "planet_or_element": body_norm,
        "natural_correspondences_count": len(corr_items),
        "natural_correspondences": corr_items,
        "woodcut_seals_count": len(seal_items),
        "woodcut_seals": seal_items,
        "witnesses": ["agrippa_1533_cologne_latin", "eebo_agrippa_1651_a26565"],
    }
    if kamea_summary is not None:
        out["kamea_summary"] = kamea_summary
    return out


def query_picatrix_planetary_magic_and_hermes_stars(
    mode: Literal["planetary_images", "planetary_petitions", "hermes_15_stars", "planet_talisman_dossier"] = "planet_talisman_dossier",
    planet: Optional[Literal["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"]] = None,
    star_index: StrictInt | None = None,
    sage_or_keyword: str | None = None,
    limit: StrictInt = 50,
) -> dict[str, Any]:
    """Query Picatrix Latin MS Kraków BJ 793 Book II Ch. 10 planetary talismanic images (49 forms), Book III Ch. 7 planetary petitions/suffumigations (7 planets), and Liber Hermetis de XV Stellis (Venice 1508 Latin) 15 Behenian fixed-star concordance (Tool #43, pure read-only)."""
    if mode not in ("planetary_images", "planetary_petitions", "hermes_15_stars", "planet_talisman_dossier"):
        raise ValueError(f"非法 mode={mode!r}")
    if planet is not None and planet not in _VALID_PLANETS_7:
        raise ValueError(f"非法 planet={planet!r}")
    s_idx = _check_strict_int("star_index", star_index, lo=1, hi=15, allow_none=True)
    lim = _check_strict_int("limit", limit, lo=1, hi=100)
    assert lim is not None

    esc_kw = f"%{_escape_like(sage_or_keyword.strip())}%" if (sage_or_keyword is not None and sage_or_keyword.strip()) else None
    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        img_items: list[dict[str, Any]] = []
        pet_items: list[dict[str, Any]] = []
        star_items: list[dict[str, Any]] = []

        if mode in ("planetary_images", "planet_talisman_dossier"):
            i_sql = "SELECT * FROM picatrix_planetary_images WHERE 1=1"
            i_params: list[Any] = []
            if planet is not None:
                i_sql += " AND planet = ?"
                i_params.append(planet)
            if esc_kw is not None:
                i_sql += (
                    " AND (LOWER(attributed_sage) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(latin_excerpt) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(iconography_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR iconography_zh LIKE ? ESCAPE '\\' "
                    "OR LOWER(ritual_purpose_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR ritual_purpose_zh LIKE ? ESCAPE '\\')"
                )
                i_params.extend([esc_kw] * 6)
            i_sql += " ORDER BY planet ASC, image_index_in_planet ASC LIMIT ?"
            i_params.append(lim)
            img_items = [dict(r) for r in conn.execute(i_sql, i_params).fetchall()]

        if mode in ("planetary_petitions", "planet_talisman_dossier"):
            p_sql = "SELECT * FROM picatrix_planetary_petitions WHERE 1=1"
            p_params: list[Any] = []
            if planet is not None:
                p_sql += " AND planet = ?"
                p_params.append(planet)
            if esc_kw is not None:
                p_sql += (
                    " AND (LOWER(suffumigation_recipe_latin) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(suffumigation_summary_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR suffumigation_summary_zh LIKE ? ESCAPE '\\' "
                    "OR LOWER(oration_latin_incipit) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(petition_domains_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR petition_domains_zh LIKE ? ESCAPE '\\')"
                )
                p_params.extend([esc_kw] * 6)
            p_sql += " ORDER BY petition_id ASC LIMIT ?"
            p_params.append(lim)
            for r in conn.execute(p_sql, p_params).fetchall():
                d = dict(r)
                d["planetary_names_invoked"] = json.loads(d.pop("planetary_names_invoked_json"))
                pet_items.append(d)

        if mode in ("hermes_15_stars", "planet_talisman_dossier"):
            h_sql = (
                "SELECT h.*, b.entity_id AS behenian_entity_id, b.traditional_name, b.bayer_designation, "
                "b.ra_deg_j2000, b.dec_deg_j2000, b.planetary_nature_json "
                "FROM behenian_hermes_latin_concordance h "
                "JOIN behenian_fixed_stars b ON h.star_index = b.star_index WHERE 1=1"
            )
            h_params: list[Any] = []
            if s_idx is not None:
                h_sql += " AND h.star_index = ?"
                h_params.append(s_idx)
            if esc_kw is not None:
                h_sql += (
                    " AND (LOWER(h.hermes_star_name_latin) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(b.traditional_name) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(h.hermes_stone_latin) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(h.hermes_herb_latin) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(h.hermes_latin_excerpt) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(h.talisman_operation_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR h.talisman_operation_zh LIKE ? ESCAPE '\\')"
                )
                h_params.extend([esc_kw] * 7)
            h_sql += " ORDER BY h.star_index ASC"
            for r in conn.execute(h_sql, h_params).fetchall():
                d = dict(r)
                rulers = [str(x).lower() for x in json.loads(d.pop("planetary_nature_json"))]
                if planet is not None and planet not in rulers:
                    continue
                d["planetary_rulers"] = rulers
                d["arabic_translit_variants"] = json.loads(d.pop("arabic_translit_variants_json"))
                star_items.append(d)
                if len(star_items) >= lim:
                    break
    finally:
        conn.close()

    return {
        "tradition_id": "picatrix_latin_ms",
        "mode": mode,
        "planet": planet,
        "planetary_images_count": len(img_items),
        "planetary_images": img_items,
        "planetary_petitions_count": len(pet_items),
        "planetary_petitions": pet_items,
        "hermes_stars_count": len(star_items),
        "hermes_stars": star_items,
        "witnesses": ["ms_krakow_bj793_picatrix", "hermes_de_xv_stellis_latin_1508", "agrippa_1533_cologne_latin"],
    }


def _normalize_geomancy_fig_id(raw: str) -> str:
    s = raw.strip().lower().replace(" ", "_")
    if not s.startswith("geomancy:"):
        s = f"geomancy:{s}"
    return s


def evaluate_astronomical_geomancy_and_court_triads(
    mode: Literal["court_triad_lookup", "astronomical_geomancy_projection"] = "astronomical_geomancy_projection",
    right_witness: str | None = None,
    left_witness: str | None = None,
    judge_figure: str | None = None,
    witness_parity_class: Literal["all", "even_pair", "odd_pair"] = "all",
    perfection_verdict: Literal["all", "favorable", "delayed_favorable", "contested_mixed", "unfavorable"] = "all",
    mothers: list[str] | None = None,
    deterministic_seed: str | None = None,
    utc_iso: str = "2026-03-20T12:00:00Z",
    latitude: StrictNum = 51.5074,
    longitude: StrictNum = -0.1278,
    house_system: Literal["whole_sign", "alcabitius", "regiomontanus"] = "regiomontanus",
    ephemeris_backend: Literal["auto", "astronomy_engine", "skyfield_jpl", "swisseph"] = "auto",
    querent_house: StrictInt = 1,
    quesited_house: StrictInt = 7,
    limit: StrictInt = 128,
) -> dict[str, Any]:
    """Query the 128 lawful GF(2)^4 Geomancy Court Triads (Right Witness + Left Witness -> Judge) or execute Gerard of Cremona's Astronomical Geomancy projection coupling the 12-house shield chart with real-time MIT planetary positions, True Lunar Nodes, 5-level dignities, and Ptolemaic aspects (for mode='astronomical_geomancy_projection', supply exactly one of `mothers` or `deterministic_seed`) (Tool #44, pure read-only)."""
    if mode not in ("court_triad_lookup", "astronomical_geomancy_projection"):
        raise ValueError(f"非法 mode={mode!r}")

    if mode == "court_triad_lookup":
        if witness_parity_class not in ("all", "even_pair", "odd_pair"):
            raise ValueError(f"非法 witness_parity_class={witness_parity_class!r}")
        if perfection_verdict not in ("all", "favorable", "delayed_favorable", "contested_mixed", "unfavorable"):
            raise ValueError(f"非法 perfection_verdict={perfection_verdict!r}")
        lim = _check_strict_int("limit", limit, lo=1, hi=128)
        assert lim is not None

        conn = _ro_conn()
        try:
            conn.row_factory = sqlite3.Row
            valid_figs = {r[0] for r in conn.execute("SELECT figure_id FROM geomancy_figures_16").fetchall()}
            sql = "SELECT * FROM geomancy_court_triads_128 WHERE 1=1"
            params: list[Any] = []
            if right_witness is not None and right_witness.strip():
                rw_id = _normalize_geomancy_fig_id(right_witness)
                if rw_id not in valid_figs:
                    raise ValueError(f"未知 right_witness 卦象: {right_witness!r}")
                sql += " AND right_witness_id = ?"
                params.append(rw_id)
            if left_witness is not None and left_witness.strip():
                lw_id = _normalize_geomancy_fig_id(left_witness)
                if lw_id not in valid_figs:
                    raise ValueError(f"未知 left_witness 卦象: {left_witness!r}")
                sql += " AND left_witness_id = ?"
                params.append(lw_id)
            if judge_figure is not None and judge_figure.strip():
                jg_id = _normalize_geomancy_fig_id(judge_figure)
                if jg_id not in valid_figs:
                    raise ValueError(f"未知 judge_figure 卦象: {judge_figure!r}")
                sql += " AND judge_figure_id = ?"
                params.append(jg_id)
            if witness_parity_class != "all":
                sql += " AND witness_parity_class = ?"
                params.append(witness_parity_class)
            if perfection_verdict != "all":
                sql += " AND perfection_verdict = ?"
                params.append(perfection_verdict)
            sql += " ORDER BY triad_id ASC LIMIT ?"
            params.append(lim)
            triads = [dict(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()
        return {
            "tradition_id": "medieval_geomancy",
            "mode": mode,
            "count": len(triads),
            "court_triads": triads,
            "witnesses": ["cattan_1591_geomancie", "eebo_pseudo_agrippa_1655_a26563"],
        }

    # mode == "astronomical_geomancy_projection"
    if house_system not in _VALID_HOUSE_SYSTEMS:
        raise ValueError(f"非法 house_system={house_system!r}")
    if ephemeris_backend not in _VALID_EPHEMERIS_BACKENDS:
        raise ValueError(f"非法 ephemeris_backend={ephemeris_backend!r}")
    lat_f, lon_f = _check_lat_lon_pair(latitude, longitude, allow_none=False)
    assert lat_f is not None and lon_f is not None
    qr_h = _check_strict_int("querent_house", querent_house, lo=1, hi=12)
    qs_h = _check_strict_int("quesited_house", quesited_house, lo=1, hi=12)
    assert qr_h is not None and qs_h is not None
    _parse_utc(utc_iso)
    return project_astronomical_geomancy_chart(
        mothers=mothers,
        deterministic_seed=deterministic_seed,
        utc_iso=utc_iso,
        lat=lat_f,
        lon=lon_f,
        house_system=house_system,
        ephemeris_backend=ephemeris_backend,
        querent_house=qr_h,
        quesited_house=qs_h,
        sqlite_path=CANON_DB_PATH,
    )


_VALID_DECKNAMEN_DOMAINS = (
    "botanical_aqueous",
    "mythological_royal",
    "philosophical_stage",
    "planetary_metallurgical",
    "zoological",
)
_VALID_ATALANTA_STAGES = (
    "nigredo_putrefactio",
    "ablutio_albedo",
    "conjunctio_rebis",
    "citrinitas_fermentatio",
    "rubedo_lapis",
)


def query_alchemy_decknamen_and_atalanta_emblems(
    mode: Literal["decknamen_search", "atalanta_emblem", "atalanta_fugues_by_stage"] = "decknamen_search",
    query: str | None = None,
    allegorical_domain: Optional[Literal["botanical_aqueous", "mythological_royal", "philosophical_stage", "planetary_metallurgical", "zoological"]] = None,
    emblem_number: StrictInt | None = None,
    alchemical_stage: Optional[Literal["nigredo_putrefactio", "ablutio_albedo", "conjunctio_rebis", "citrinitas_fermentatio", "rubedo_lapis"]] = None,
    limit: StrictInt = 50,
) -> dict[str, Any]:
    """Query Renaissance Alchemy Decknamen (cover-name to chemical substance disambiguation graph, Ruland 1612 / Sommerhoff 1701 / Gessmann 1906, zero CC-BY-SA-4.0) and Michael Maier's 1618 Oppenheim Atalanta Fugiens 50 emblems, 6-line Latin elegiac epigrams, and 3-voice canon fugues (Tool #45, pure read-only)."""
    if mode not in ("decknamen_search", "atalanta_emblem", "atalanta_fugues_by_stage"):
        raise ValueError(f"非法 mode={mode!r}")
    if allegorical_domain is not None and allegorical_domain not in _VALID_DECKNAMEN_DOMAINS:
        raise ValueError(f"非法 allegorical_domain={allegorical_domain!r}")
    if alchemical_stage is not None and alchemical_stage not in _VALID_ATALANTA_STAGES:
        raise ValueError(f"非法 alchemical_stage={alchemical_stage!r}")
    emb_num = _check_strict_int("emblem_number", emblem_number, lo=1, hi=50, allow_none=True)
    lim = _check_strict_int("limit", limit, lo=1, hi=100)
    assert lim is not None

    esc_q = f"%{_escape_like(query.strip())}%" if (query is not None and query.strip()) else None
    conn = _ro_conn()
    try:
        conn.row_factory = sqlite3.Row
        if mode == "decknamen_search":
            sql = (
                "SELECT d.*, s.char AS symbol_char, s.codepoint AS symbol_codepoint, s.english_name AS symbol_english_name "
                "FROM alchemy_decknamen_concordance d "
                "LEFT JOIN alchemy_symbols_123 s ON d.symbol_id = s.symbol_id WHERE 1=1"
            )
            params: list[Any] = []
            if allegorical_domain is not None:
                sql += " AND d.allegorical_domain = ?"
                params.append(allegorical_domain)
            if esc_q is not None:
                sql += (
                    " AND (LOWER(d.deckname_latin) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(d.deckname_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR d.deckname_zh LIKE ? ESCAPE '\\' "
                    "OR LOWER(d.chemical_referent_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR d.chemical_referent_zh LIKE ? ESCAPE '\\' "
                    "OR LOWER(d.modern_formula_or_substance) LIKE LOWER(?) ESCAPE '\\' "
                    "OR LOWER(d.disambiguation_note_en) LIKE LOWER(?) ESCAPE '\\' "
                    "OR d.disambiguation_note_zh LIKE ? ESCAPE '\\')"
                )
                params.extend([esc_q] * 8)
            sql += " ORDER BY d.deckname_id ASC LIMIT ?"
            params.append(lim)
            items = [dict(r) for r in conn.execute(sql, params).fetchall()]
            return {
                "tradition_id": "renaissance_alchemy",
                "mode": mode,
                "count": len(items),
                "decknamen": items,
                "witnesses": ["ruland_1612_lexicon_alchemiae", "sommerhoff_1701_lexicon_chymicum", "gessmann_1906_geheimsymbole"],
                "license": "Public Domain / CC-BY-4.0 (zero CC-BY-SA-4.0)",
            }

        e_sql = "SELECT * FROM alchemy_atalanta_emblems_50 WHERE 1=1"
        e_params: list[Any] = []
        if emb_num is not None:
            e_sql += " AND emblem_number = ?"
            e_params.append(emb_num)
        if alchemical_stage is not None:
            e_sql += " AND alchemical_stage = ?"
            e_params.append(alchemical_stage)
        if esc_q is not None:
            e_sql += (
                " AND (LOWER(latin_motto) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(german_1618_motto) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(english_motto) LIKE LOWER(?) ESCAPE '\\' "
                "OR chinese_motto LIKE ? ESCAPE '\\' "
                "OR LOWER(latin_epigram_6lines) LIKE LOWER(?) ESCAPE '\\' "
                "OR LOWER(iconography_en) LIKE LOWER(?) ESCAPE '\\' "
                "OR iconography_zh LIKE ? ESCAPE '\\' "
                "OR LOWER(discourse_gist_en) LIKE LOWER(?) ESCAPE '\\' "
                "OR discourse_gist_zh LIKE ? ESCAPE '\\')"
            )
            e_params.extend([esc_q] * 9)
        e_sql += " ORDER BY emblem_number ASC LIMIT ?"
        e_params.append(lim)

        emblems: list[dict[str, Any]] = []
        for r in conn.execute(e_sql, e_params).fetchall():
            d = dict(r)
            d["fugue_spec"] = json.loads(d.pop("fugue_spec_json"))
            d["associated_symbols"] = json.loads(d.pop("associated_symbols_json"))
            emblems.append(d)

        stage_counts = dict(
            conn.execute("SELECT alchemical_stage, COUNT(*) FROM alchemy_atalanta_emblems_50 GROUP BY alchemical_stage ORDER BY alchemical_stage").fetchall()
        )
    finally:
        conn.close()

    out_e: dict[str, Any] = {
        "tradition_id": "renaissance_alchemy",
        "mode": mode,
        "count": len(emblems),
        "emblems": emblems,
        "stage_distribution_50": stage_counts,
        "witness_id": "maier_1618_atalanta_fugiens",
        "license": "Public Domain Mark 1.0 (1618 Oppenheim J. T. de Bry; zero modern NC/ND)",
    }
    return out_e


def resource_canon_inventory() -> str: return json.dumps(get_canon_inventory(), ensure_ascii=False, indent=2)
def resource_canon_witnesses() -> str: return json.dumps(get_canon_inventory()["witnesses"], ensure_ascii=False, indent=2)
def resource_canon_traditions() -> str: return json.dumps(get_canon_inventory()["traditions"], ensure_ascii=False, indent=2)
def resource_canon_certifications() -> str: return json.dumps(get_canon_inventory()["tradition_certifications"], ensure_ascii=False, indent=2)
def ritual_sigil_workflow(user_wish: str, tradition: str = "auto", location_hint: str = "") -> str:
    return f"请严格按确定性规程响应用户愿望「{user_wish}」（偏好体系：{tradition}；地点：{location_hint or '未提供'}），先调 plan_ritual_from_intent 再调单体系渲染器。"

ALL_TOOLS = [get_canon_inventory, plan_ritual_from_intent, evaluate_classical_election, find_next_electional_windows, search_lunar_mansions, lookup_agrippa_kamea, render_agrippa_kamea_svg, search_solomon_pentacles, render_solomon_pentacle_svg, query_and_render_enochian, verify_old_norse_lexicon, render_old_norse_runic_svg, export_fabrication_bundle, compute_and_search_gematria, lookup_solomon_book2_rituals, lookup_agrippa_scales_and_alphabets, search_picatrix_decans_and_stars, evaluate_behenian_star_election, render_behenian_star_sigil_svg, search_runic_canon_corpus, render_bindrune_svg, query_enochian_keys_and_lexicon, query_and_render_heptarchia, compile_ritual_stroke_program, render_ritual_ductus_svg, query_kabbalah_sefer_yetzirah, derive_kabbalah_shem_72_and_temurah, lookup_geomancy_canon, cast_geomancy_chart, query_alchemy_lexicon_and_symbols, render_alchemy_diagram_svg, query_pgm_papyri_and_charakteres, compute_greek_isopsephy_and_schema, render_pgm_diagram_svg, export_kicad_pcb_talisman, export_3d_talisman_stl, consult_pgm_homeromanteion, render_homeromanteion_oracle_svg, query_kabbalah_tree_and_advanced_gematria, query_solomon_codices_and_book1, query_enochian_hierarchy_and_loagaeth, query_agrippa_natural_magic_and_1533_seals, query_picatrix_planetary_magic_and_hermes_stars, evaluate_astronomical_geomancy_and_court_triads, query_alchemy_decknamen_and_atalanta_emblems]


def _ann(title: str, *, read_only: bool) -> dict[str, Any]:
    return {
        "title": title,
        "readOnlyHint": read_only,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }


TOOL_ANNOTATIONS: dict[str, dict[str, Any]] = {
    # 28 Pure Read-Only Query & Zero-Mental-Math Computation Tools
    "get_canon_inventory": _ann("Canon Database Inventory & Certifications", read_only=True),
    "plan_ritual_from_intent": _ann("9-Tradition Canonical Semantic Ritual Planner", read_only=True),
    "evaluate_classical_election": _ann("Evaluate Classical Election (Whole-Sign & Quadrant)", read_only=True),
    "find_next_electional_windows": _ann("Find Upcoming Classical Electional Windows", read_only=True),
    "search_lunar_mansions": _ann("Search 28 Picatrix Lunar Mansions", read_only=True),
    "lookup_agrippa_kamea": _ann("Look Up Agrippa 1533 Planetary Kamea", read_only=True),
    "search_solomon_pentacles": _ann("Search 44 Key of Solomon Pentacles", read_only=True),
    "verify_old_norse_lexicon": _ann("Verify Old Norse Zoega 1910 Lexicon", read_only=True),
    "compute_and_search_gematria": _ann("Compute & Search Biblical Hebrew Gematria", read_only=True),
    "lookup_solomon_book2_rituals": _ann("Look Up Key of Solomon Book II Rituals", read_only=True),
    "lookup_agrippa_scales_and_alphabets": _ann("Look Up Agrippa Divine Scales & Alphabets", read_only=True),
    "search_picatrix_decans_and_stars": _ann("Search Picatrix 36 Decans & 15 Behenian Stars", read_only=True),
    "evaluate_behenian_star_election": _ann("Evaluate Behenian Fixed-Star Election", read_only=True),
    "search_runic_canon_corpus": _ann("Search Attested Runic Inscriptions & Poems", read_only=True),
    "query_enochian_keys_and_lexicon": _ann("Query 48 Enochian Angelic Keys & Lexicon", read_only=True),
    "query_kabbalah_sefer_yetzirah": _ann("Query Sefer Yetzirah Verses & Recensions", read_only=True),
    "lookup_geomancy_canon": _ann("Look Up Medieval Geomancy Figures & Rules", read_only=True),
    "query_alchemy_lexicon_and_symbols": _ann("Query Renaissance Alchemy Lexica & 123 Symbols", read_only=True),
    "query_pgm_papyri_and_charakteres": _ann("Query Greek Magical Papyri & 24 Charakteres", read_only=True),
    "compute_greek_isopsephy_and_schema": _ann("Compute Greek Milesian Isopsephy & Schēmata", read_only=True),
    "consult_pgm_homeromanteion": _ann("Consult 216-Throw PGM Homeromanteion Oracle", read_only=True),
    "query_kabbalah_tree_and_advanced_gematria": _ann("Query 3-Topology Tree of Life, Milui & 42-Letter Name", read_only=True),
    "query_solomon_codices_and_book1": _ann("Query Key of Solomon Book I & Multi-MS/Gollancz Variants", read_only=True),
    "query_enochian_hierarchy_and_loagaeth": _ann("Query 400 Watchtower Entities, Loagaeth & 91 Governor Geography", read_only=True),
    "query_agrippa_natural_magic_and_1533_seals": _ann("Query Agrippa 1533 Latin Natural Magic & 21 Woodcut Seals", read_only=True),
    "query_picatrix_planetary_magic_and_hermes_stars": _ann("Query Picatrix Planetary Images, Petitions & Hermes XV Stars", read_only=True),
    "evaluate_astronomical_geomancy_and_court_triads": _ann("Evaluate 128 Court Triads & Gerard Astronomical Geomancy", read_only=True),
    "query_alchemy_decknamen_and_atalanta_emblems": _ann("Query Alchemy Decknamen & 1618 Atalanta Fugiens 50 Emblems", read_only=True),
    # 17 Artifact-Writing / Optional-Render Tools (confined to OUTPUT_SVG_DIR)
    "render_agrippa_kamea_svg": _ann("Render Agrippa Planetary Kamea SVG", read_only=False),
    "render_solomon_pentacle_svg": _ann("Render Key of Solomon Pentacle SVG", read_only=False),
    "query_and_render_enochian": _ann("Query & Render Dee Enochian Tables & Sigillum", read_only=False),
    "render_old_norse_runic_svg": _ann("Render Verified Old Norse Runic SVG", read_only=False),
    "export_fabrication_bundle": _ann("Export CNC DXF, G-code, HPGL & 1:1 PDF Bundle", read_only=False),
    "render_behenian_star_sigil_svg": _ann("Render Picatrix Behenian Fixed-Star Sigil SVG", read_only=False),
    "render_bindrune_svg": _ann("Render Deterministic Old Norse Bindrune SVG", read_only=False),
    "query_and_render_heptarchia": _ann("Query & Render Dee Heptarchia Mystica SVG", read_only=False),
    "compile_ritual_stroke_program": _ann("Compile 9-Tradition Ritual Stroke Program IR", read_only=False),
    "render_ritual_ductus_svg": _ann("Render Animated Ritual Ductus SVG & G-code", read_only=False),
    "derive_kabbalah_shem_72_and_temurah": _ann("Derive 72 Shem HaMephorash, Temurah & Wheel SVG", read_only=False),
    "cast_geomancy_chart": _ann("Cast Deterministic F_2^4 Medieval Geomancy Chart", read_only=False),
    "render_alchemy_diagram_svg": _ann("Render Renaissance Alchemy Single-Line SVG", read_only=False),
    "render_pgm_diagram_svg": _ann("Render Greek Magical Papyri Schēma & Stele SVG", read_only=False),
    "export_kicad_pcb_talisman": _ann("Export Double-Sided ENIG KiCad PCB & Gerber Bundle", read_only=False),
    "export_3d_talisman_stl": _ann("Export Watertight 2-Manifold 3D Relief & Wax Seal STL", read_only=False),
    "render_homeromanteion_oracle_svg": _ann("Render Homeromanteion 3-Dice Oracle Stele SVG", read_only=False),
}

TOOL_UI_META: dict[str, dict[str, Any]] = {
    t_name: build_sep1865_tool_meta(u_uri)
    for t_name, u_uri in TOOL_UI_RESOURCE_MAP.items()
}


def _coerce_sdk_tool_annotations(raw_ann: dict[str, Any]) -> Any:
    try:
        from mcp.types import ToolAnnotations
        return ToolAnnotations(
            title=raw_ann["title"],
            read_only_hint=raw_ann["readOnlyHint"],
            destructive_hint=raw_ann["destructiveHint"],
            idempotent_hint=raw_ann["idempotentHint"],
            open_world_hint=raw_ann["openWorldHint"],
        )
    except Exception:
        return dict(raw_ann)


def build_mcp_app():
    app = sdk_used = None
    for mod_path, cls_name in (("mcp.server", "MCPServer"), ("mcp.server.mcpserver", "MCPServer"), ("fastmcp", "FastMCP"), ("mcp.server.fastmcp", "FastMCP")):
        try:
            cls = getattr(__import__(mod_path, fromlist=[cls_name]), cls_name)
            init_params = inspect.signature(cls.__init__).parameters
            init_kw: dict[str, Any] = {"instructions": SERVER_INSTRUCTIONS}
            if "version" in init_params:
                init_kw["version"] = PACKAGE_VERSION
            app = cls("hermetic-canon-mcp", **init_kw)
            sdk_used = f"{mod_path}.{cls_name}"
            break
        except (ImportError, AttributeError):
            continue
    if app is None:
        return None, None

    tool_params = inspect.signature(app.tool).parameters
    for fn in ALL_TOOLS:
        t_kw: dict[str, Any] = {}
        ann_dict = TOOL_ANNOTATIONS[fn.__name__]
        if "annotations" in tool_params:
            t_kw["annotations"] = _coerce_sdk_tool_annotations(ann_dict)
        if "title" in tool_params:
            t_kw["title"] = ann_dict["title"]
        ui_meta = TOOL_UI_META.get(fn.__name__)
        if ui_meta is not None:
            if "meta" in tool_params:
                t_kw["meta"] = ui_meta
            elif "_meta" in tool_params:
                t_kw["_meta"] = ui_meta
        app.tool(**t_kw)(fn)

    app.resource("canon://inventory")(resource_canon_inventory)
    app.resource("canon://witnesses")(resource_canon_witnesses)
    app.resource("canon://traditions")(resource_canon_traditions)
    app.resource("canon://certifications")(resource_canon_certifications)

    res_params = inspect.signature(app.resource).parameters
    for uri, (r_name, r_title, r_desc, r_fn) in UI_RESOURCES.items():
        r_kw: dict[str, Any] = {}
        if "name" in res_params:
            r_kw["name"] = r_name
        if "title" in res_params:
            r_kw["title"] = r_title
        if "description" in res_params:
            r_kw["description"] = r_desc
        if "mime_type" in res_params:
            r_kw["mime_type"] = MCP_APP_MIME_TYPE
        app.resource(uri, **r_kw)(r_fn)

    app.prompt()(ritual_sigil_workflow)
    return app, sdk_used


mcp, MCP_SDK_USED = build_mcp_app()


def fetch_canon_database(
    db_url: str | None = None,
    expected_sha256: str | None = None,
    dest_path: Path | None = None,
) -> dict[str, Any]:
    """Download & LZMA-decompress canon.sqlite.xz with fail-closed SHA-256 + PRAGMA integrity_check atomic swap."""
    url = (db_url or DEFAULT_RELEASE_DB_XZ_URL).strip()
    if not url:
        raise ValueError("db_url 不能为空")
    exp_hex: str | None = None
    if expected_sha256 is not None:
        exp_clean = expected_sha256.strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", exp_clean):
            raise ValueError(f"expected_sha256 必须为 64 位十六进制 SHA-256 字符串: {expected_sha256!r}")
        exp_hex = exp_clean

    target = (dest_path or get_xdg_cache_db_path()).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.parent / f".canon.sqlite.tmp.{os.getpid()}"

    parsed = urllib.parse.urlparse(url)
    xz_hasher = hashlib.sha256()
    db_hasher = hashlib.sha256()
    decomp = lzma.LZMADecompressor()
    compressed_bytes = 0
    decompressed_bytes = 0

    try:
        if parsed.scheme in ("", "file"):
            local_src = Path(urllib.request.url2pathname(parsed.path) if parsed.scheme == "file" else url).resolve()
            if not local_src.is_file():
                raise FileNotFoundError(f"未找到本地数据库压缩包: {local_src}")
            stream_cm: Any = local_src.open("rb")
        elif parsed.scheme in ("http", "https"):
            req = urllib.request.Request(url, headers={"User-Agent": _HTTP_USER_AGENT})
            stream_cm = urllib.request.urlopen(req, timeout=120)
        else:
            raise ValueError(f"不支持的 URL 协议: {parsed.scheme!r}")

        with stream_cm as src_stream, tmp_path.open("wb") as out_f:
            while True:
                chunk = src_stream.read(256 * 1024)
                if not chunk:
                    break
                compressed_bytes += len(chunk)
                xz_hasher.update(chunk)
                raw_out = decomp.decompress(chunk)
                if raw_out:
                    decompressed_bytes += len(raw_out)
                    db_hasher.update(raw_out)
                    out_f.write(raw_out)
            out_f.flush()
            os.fsync(out_f.fileno())

        if compressed_bytes == 0 or not decomp.eof or decomp.unused_data:
            raise ValueError("LZMA 流不完整或存在非法尾部字节")

        xz_sha256 = xz_hasher.hexdigest()
        sqlite_sha256 = db_hasher.hexdigest()
        if exp_hex is not None and exp_hex not in (sqlite_sha256, xz_sha256):
            raise ValueError(
                f"SHA-256 校验失败: expected={exp_hex}, sqlite_sha256={sqlite_sha256}, xz_sha256={xz_sha256}"
            )

        with tmp_path.open("rb") as hdr_f:
            if hdr_f.read(16) != b"SQLite format 3\x00":
                raise ValueError("解压产物不是合法的 SQLite 3 数据库头")

        chk_conn = sqlite3.connect(f"file:{tmp_path}?mode=ro", uri=True)
        try:
            ic_rows = chk_conn.execute("PRAGMA integrity_check;").fetchall()
            if ic_rows != [("ok",)]:
                raise ValueError(f"SQLite PRAGMA integrity_check 失败: {ic_rows!r}")
            tbl_cnt = chk_conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            if tbl_cnt < 1:
                raise ValueError("SQLite 数据库不包含任何数据表")
        finally:
            chk_conn.close()

        os.replace(tmp_path, target)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    return {
        "dest_path": str(target),
        "source_url": url,
        "compressed_bytes": compressed_bytes,
        "decompressed_bytes": decompressed_bytes,
        "xz_sha256": xz_sha256,
        "sqlite_sha256": sqlite_sha256,
        "integrity_check": "ok",
    }


def _build_cli_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hermetic-canon-mcp",
        description=f"Hermetic Canon Unified Anti-Hallucination MCP Server ({CANON_RELEASE_TAG} / {PACKAGE_VERSION})",
    )
    p.add_argument(
        "--version",
        action="version",
        version=f"hermetic-canon-db {PACKAGE_VERSION} ({CANON_RELEASE_TAG})",
    )
    p.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
        help="MCP transport mode (default: stdio)",
    )
    p.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host for streamable-http (default: 127.0.0.1 loopback only)",
    )
    p.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Bind TCP port 1..65535 for streamable-http (default: 8000)",
    )
    p.add_argument(
        "--stateless",
        action="store_true",
        help="Enable stateless Streamable HTTP request handling",
    )
    p.add_argument(
        "--fetch-db",
        action="store_true",
        help=f"Download & verify canon.sqlite.xz into XDG cache (~/.cache/hermetic-canon-db/{CANON_RELEASE_TAG}/canon.sqlite)",
    )
    p.add_argument(
        "--db-url",
        default=None,
        help="Override canon.sqlite.xz URL or file:// path for --fetch-db",
    )
    p.add_argument(
        "--expected-sha256",
        default=None,
        help="Expected 64-hex SHA-256 checksum (matches either .sqlite.xz or decompressed canon.sqlite)",
    )
    p.add_argument(
        "--print-db-path",
        action="store_true",
        help="Print resolved CANON_DB_PATH and exit",
    )
    return p


def _run_streamable_http_server(app: Any, *, host: str, port: int, stateless: bool) -> None:
    if hasattr(app, "run_streamable_http_async"):
        sig = inspect.signature(app.run_streamable_http_async).parameters
        if "host" in sig and "port" in sig:
            kw: dict[str, Any] = {"host": host, "port": port}
            if "stateless_http" in sig:
                kw["stateless_http"] = stateless
            app.run(transport="streamable-http", **kw)
            return
    if hasattr(app, "settings"):
        for attr, val in (("host", host), ("port", port), ("stateless_http", stateless)):
            if hasattr(app.settings, attr):
                setattr(app.settings, attr, val)
    if hasattr(app, "streamable_http_app"):
        import uvicorn
        app_sig = inspect.signature(app.streamable_http_app).parameters
        s_kw: dict[str, Any] = {}
        if "stateless_http" in app_sig:
            s_kw["stateless_http"] = stateless
        if "host" in app_sig:
            s_kw["host"] = host
        uvicorn.run(app.streamable_http_app(**s_kw), host=host, port=port, log_level="info")
        return
    app.run(transport="streamable-http")


def main(argv: list[str] | None = None) -> None:
    global CANON_DB_PATH
    parser = _build_cli_parser()
    args = parser.parse_args(argv)

    if not (1 <= int(args.port) <= 65535):
        print(f"[hermetic-canon-mcp] 错误：--port 必须位于 1..65535，收到 {args.port}", file=sys.stderr)
        sys.exit(2)

    if args.fetch_db:
        try:
            info = fetch_canon_database(db_url=args.db_url, expected_sha256=args.expected_sha256)
            CANON_DB_PATH = resolve_canon_db_path()
            print(json.dumps(info, ensure_ascii=False))
            return
        except Exception as exc:
            print(f"[hermetic-canon-mcp] --fetch-db 失败: {exc}", file=sys.stderr)
            sys.exit(1)

    CANON_DB_PATH = resolve_canon_db_path()
    if args.print_db_path:
        print(str(CANON_DB_PATH))
        return

    if mcp is None:
        print("[hermetic-canon-mcp] 错误：未安装 mcp 或 fastmcp", file=sys.stderr)
        sys.exit(1)

    print(
        f"[hermetic-canon-mcp] v{PACKAGE_VERSION} ({CANON_RELEASE_TAG}) | "
        f"SDK={MCP_SDK_USED} | transport={args.transport} | DB={CANON_DB_PATH} | OUT={OUTPUT_SVG_DIR}",
        file=sys.stderr,
    )
    if args.transport == "streamable-http":
        _run_streamable_http_server(mcp, host=args.host, port=int(args.port), stateless=bool(args.stateless))
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
