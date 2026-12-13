"""初始化 30 以太界与 91 总督结构化源码，并支持从核校 TSV 导入全量 91 位总督。"""
import argparse, csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "traditions" / "dee_enochian_1580s" / "aethyrs_governors.json"
CANONICAL_30_AETHYRS = [(1, "LIL", 3), (2, "ARN", 3), (3, "ZOM", 3), (4, "PAZ", 3), (5, "LIT", 3), (6, "MAZ", 3), (7, "DEO", 3), (8, "ZID", 3), (9, "ZIP", 3), (10, "ZAX", 3), (11, "ICH", 3), (12, "LOE", 3), (13, "ZIM", 3), (14, "VTA", 3), (15, "OXO", 3), (16, "LEA", 3), (17, "TAN", 3), (18, "ZEN", 3), (19, "POP", 3), (20, "CHR", 3), (21, "ASP", 3), (22, "LIN", 3), (23, "TOR", 3), (24, "NIA", 3), (25, "VTI", 3), (26, "DES", 3), (27, "ZAA", 3), (28, "BAG", 3), (29, "RII", 3), (30, "TEX", 4)]
SMOKE_GOVERNORS = [
    {"governor_number": 1, "name": "OCCODON", "table_spelling_variant": None, "aethyr_number": 1, "aethyr_name": "LIL", "home_domain": "air", "earth_region": "Egypt", "ministers": 7209, "canonical_coords": None},
    {"governor_number": 2, "name": "PASCOMB", "table_spelling_variant": None, "aethyr_number": 1, "aethyr_name": "LIL", "home_domain": "fire", "earth_region": "Syria", "ministers": 2360, "canonical_coords": None},
    {"governor_number": 3, "name": "VALGARS", "table_spelling_variant": None, "aethyr_number": 1, "aethyr_name": "LIL", "home_domain": "fire", "earth_region": "Northern Iraq", "ministers": 5362, "canonical_coords": None},
    {"governor_number": 28, "name": "LEXARPH", "table_spelling_variant": None, "aethyr_number": 10, "aethyr_name": "ZAX", "home_domain": "black_cross", "earth_region": "Caspis", "ministers": 8880, "canonical_coords": None, "discrepancy_note": "首字母 L 来自边界剩余格，其余 EXARPH 位于黑十字竖脊。"},
    {"governor_number": 29, "name": "COMANAN", "table_spelling_variant": None, "aethyr_number": 10, "aethyr_name": "ZAX", "home_domain": "black_cross", "earth_region": "Germania", "ministers": 1230, "canonical_coords": None, "discrepancy_note": "由黑十字竖脊下臂 COMA 衔接横梁左臂 NAN。"},
    {"governor_number": 30, "name": "TABITOM", "table_spelling_variant": None, "aethyr_number": 10, "aethyr_name": "ZAX", "home_domain": "black_cross", "earth_region": "Trenam", "ministers": 1617, "canonical_coords": None, "discrepancy_note": "由黑十字横梁左臂 TA 跨越中心衔接右臂 BITOM。"},
    {"governor_number": 88, "name": "TAOAGLA", "table_spelling_variant": None, "aethyr_number": 30, "aethyr_name": "TEX", "home_domain": "air", "earth_region": "Region 88 (TEX-1)", "ministers": 4632, "canonical_coords": None},
    {"governor_number": 89, "name": "GEMNIMB", "table_spelling_variant": None, "aethyr_number": 30, "aethyr_name": "TEX", "home_domain": "earth", "earth_region": "Region 89 (TEX-2)", "ministers": 9636, "canonical_coords": None},
    {"governor_number": 90, "name": "ADVORPT", "table_spelling_variant": None, "aethyr_number": 30, "aethyr_name": "TEX", "home_domain": "fire", "earth_region": "Region 90 (TEX-3)", "ministers": 7632, "canonical_coords": None},
    {"governor_number": 91, "name": "DOZINAL", "table_spelling_variant": "DOXMAEL", "aethyr_number": 30, "aethyr_name": "TEX", "home_domain": "water", "earth_region": "Region 91 (TEX-4)", "ministers": 5632, "canonical_coords": None, "discrepancy_note": "Sloane MS 3191 记作 DOZINAL，大表实为 DOXMAEL。"},
]

def _is_verified_canon(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("data_status") == "verified_canon"
    except Exception:
        return False

def load_governors_from_tsv(tsv_path: Path):
    rows = []
    with tsv_path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            item = {"governor_number": int(r["governor_number"]), "name": r["name"].strip().upper(), "table_spelling_variant": (r.get("table_spelling_variant") or "").strip().upper() or None, "aethyr_number": int(r["aethyr_number"]), "aethyr_name": r["aethyr_name"].strip().upper(), "home_domain": r["home_domain"].strip().lower(), "earth_region": r["earth_region"].strip(), "ministers": int(r["ministers"]), "canonical_coords": None}
            if (r.get("discrepancy_note") or "").strip(): item["discrepancy_note"] = r["discrepancy_note"].strip()
            rows.append(item)
    return rows

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-tsv", type=Path)
    parser.add_argument("--mark-verified", action="store_true")
    parser.add_argument("--force", action="store_true", help="强制覆写已存在且处于 verified_canon 状态的目标文件")
    args = parser.parse_args()
    if not args.from_tsv and not args.force and _is_verified_canon(OUT_PATH):
        return
    aethyrs = [{"aethyr_number": num, "name": nm, "expected_governor_count": cnt} for num, nm, cnt in CANONICAL_30_AETHYRS]
    governors = load_governors_from_tsv(args.from_tsv) if args.from_tsv else SMOKE_GOVERNORS
    status = "verified_canon" if (args.from_tsv and args.mark_verified) else "synthetic_smoke_fixture"
    payload = {"entity_id": "enochian:aethyrs_governors:91", "tradition_id": "dee_enochian_1580s", "data_status": status, "witness_id": "bl_sloane_ms_3191_dee", "locator": "Liber Scientiae, Auxilii, et Victoriae Terrestris (Sloane MS 3191)", "aethyrs": aethyrs, "governors": governors}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True); OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main()
