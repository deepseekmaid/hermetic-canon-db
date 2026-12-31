"""注册迪伊手稿/Casaubon 1659 文献源，生成 21 以诺字母表、大表与真神之印种子数据（v3.8.2 / 0.10.2）。"""
import argparse, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WITNESSES_PATH, ENOCH_DIR = ROOT / "sources" / "witnesses.json", ROOT / "traditions" / "dee_enochian_1580s"
ENOCHIAN_WITNESSES = [
    {"witness_id": "bl_sloane_ms_3188_dee", "work_title": "Mysteriorum Libri Quinque (John Dee Spiritual Diaries 1581-1583)", "author": "John Dee & Edward Kelley", "date_composed": 1582, "date_witness": 1583, "language": "en-EarlyModern", "archive": "British Library (Sloane Collection)", "identifier": "Sloane MS 3188", "license": "PD", "url": "https://www.bl.uk/"},
    {"witness_id": "bl_sloane_ms_3189_loagaeth", "work_title": "Liber Loagaeth (Book of Enoch / Liber Mysteriorum Sextus et Sanctus)", "author": "John Dee & Edward Kelley", "date_composed": 1583, "date_witness": 1583, "language": "enochian/la/en-EarlyModern", "archive": "British Library (Sloane Collection)", "identifier": "Sloane MS 3189", "license": "PD", "attribution_notice": "1583 autograph manuscript of Liber Loagaeth (fol. 2r-50v, 49 physical leaves) in British Library Sloane MS 3189.", "url": "https://www.bl.uk/"},
    {"witness_id": "bl_sloane_ms_3191_dee", "work_title": "De Heptarchia Mystica / 48 Claves Angelicae / Liber Scientiae", "author": "John Dee", "date_composed": 1584, "date_witness": 1584, "language": "la/en-EarlyModern", "archive": "British Library (Sloane Collection)", "identifier": "Sloane MS 3191", "license": "PD", "url": "https://www.bl.uk/"},
    {"witness_id": "eebo_casaubon_1659_a37357", "work_title": "A True & Faithful Relation of What Passed for Many Yeers Between Dr. John Dee and Some Spirits", "author": "John Dee (edited by Meric Casaubon)", "date_composed": 1587, "date_witness": 1659, "language": "en-EarlyModern", "archive": "EEBO-TCP Phase I (Oxford Text Archive)", "identifier": "A37357", "license": "CC0-1.0", "url": "https://ota.bodleian.ox.ac.uk/"},
]
ENOCHIAN_21_ALPHABET = {
    "tradition_id": "dee_enochian_1580s", "witness_id": "bl_sloane_ms_3188_dee", "locator": "Liber Mysteriis Sextus / 26 March 1583", "canonical_count": 21,
    "latin_folding_aliases": {"K": "C", "J": "I", "Y": "I", "V": "U", "W": "U"},
    "letters": [
        {"order": 1, "family": "Pa", "canonical_latin": "B", "name": "Pa", "alt_names": ["Pe"], "aliases": []},
        {"order": 2, "family": "Pa", "canonical_latin": "C", "name": "Veh", "alt_names": [], "aliases": ["K"]},
        {"order": 3, "family": "Pa", "canonical_latin": "G", "name": "Ged", "alt_names": [], "aliases": ["J"]},
        {"order": 4, "family": "Pa", "canonical_latin": "D", "name": "Gal", "alt_names": [], "aliases": []},
        {"order": 5, "family": "Pa", "canonical_latin": "F", "name": "Or", "alt_names": ["Orth"], "aliases": []},
        {"order": 6, "family": "Pa", "canonical_latin": "A", "name": "Un", "alt_names": [], "aliases": []},
        {"order": 7, "family": "Pa", "canonical_latin": "E", "name": "Graph", "alt_names": [], "aliases": []},
        {"order": 8, "family": "Tal", "canonical_latin": "M", "name": "Tal", "alt_names": [], "aliases": []},
        {"order": 9, "family": "Tal", "canonical_latin": "I", "name": "Gon", "alt_names": [], "aliases": ["J", "Y"]},
        {"order": 10, "family": "Tal", "canonical_latin": "H", "name": "Na", "alt_names": ["Na-hath"], "aliases": []},
        {"order": 11, "family": "Tal", "canonical_latin": "L", "name": "Ur", "alt_names": [], "aliases": []},
        {"order": 12, "family": "Tal", "canonical_latin": "P", "name": "Mals", "alt_names": [], "aliases": []},
        {"order": 13, "family": "Tal", "canonical_latin": "Q", "name": "Ger", "alt_names": [], "aliases": []},
        {"order": 14, "family": "Tal", "canonical_latin": "N", "name": "Drux", "alt_names": ["Drun"], "aliases": []},
        {"order": 15, "family": "Pal", "canonical_latin": "X", "name": "Pal", "alt_names": [], "aliases": []},
        {"order": 16, "family": "Pal", "canonical_latin": "O", "name": "Med", "alt_names": [], "aliases": []},
        {"order": 17, "family": "Pal", "canonical_latin": "R", "name": "Don", "alt_names": [], "aliases": []},
        {"order": 18, "family": "Pal", "canonical_latin": "Z", "name": "Ceph", "alt_names": [], "aliases": []},
        {"order": 19, "family": "Pal", "canonical_latin": "U", "name": "Van", "alt_names": ["Vau"], "aliases": ["V", "W"]},
        {"order": 20, "family": "Pal", "canonical_latin": "S", "name": "Fam", "alt_names": [], "aliases": []},
        {"order": 21, "family": "Pal", "canonical_latin": "T", "name": "Gisg", "alt_names": ["Gisa"], "aliases": []},
    ],
}
CANONICAL_21_LIST = [item["canonical_latin"] for item in ENOCHIAN_21_ALPHABET["letters"]]

DEFAULT_FULL_SEAL_LAYERS = {
    "outer_heptagon_49_cells": [
        ["Z", "l", "l", "R", "H", "i", "a"],
        ["a", "Z", "C", "a", "a", "c", "b"],
        ["p", "a", "u", "p", "n", "h", "r"],
        ["h", "d", "m", "h", "i", "a", "i"],
        ["k", "k", "a", "a", "a", "e", "e"],
        ["i", "i", "e", "e", "l", "l", "l"],
        ["e", "e", "l", "l", "M", "G", "+"],
    ],
    "secret_names_inscribed": [
        {"side_index": 0, "canonical_name": "SAAIEME", "segments": [{"type": "text", "value": "SAAI"}, {"type": "stacked_fraction", "top": "21", "bottom": "8"}, {"type": "text", "value": "EME"}, {"type": "subscript", "value": "8"}]},
        {"side_index": 1, "canonical_name": "BTZKASE", "segments": [{"type": "text", "value": "BTZKASE"}, {"type": "subscript", "value": "30"}]},
        {"side_index": 2, "canonical_name": "HEIDENE", "segments": [{"type": "text", "value": "HEIDENE"}]},
        {"side_index": 3, "canonical_name": "DEIMOLA", "segments": [{"type": "text", "value": "DEIMO"}, {"type": "subscript", "value": "30"}, {"type": "text", "value": "A"}]},
        {"side_index": 4, "canonical_name": "IMEGCBE", "segments": [{"type": "text", "value": "I"}, {"type": "subscript", "value": "26"}, {"type": "text", "value": "MEGCBE"}]},
        {"side_index": 5, "canonical_name": "ILAOIVN", "segments": [{"type": "text", "value": "ILAOI"}, {"type": "stacked_fraction", "top": "21", "bottom": "8"}, {"type": "text", "value": "VN"}]},
        {"side_index": 6, "canonical_name": "IHRLAAL", "segments": [{"type": "text", "value": "IHRLAA"}, {"type": "stacked_fraction", "top": "21", "bottom": "8"}]},
    ],
    "four_orders_28_angels": {
        "filiae_filiarum_lucis": ["El", "Me", "Ese", "Iana", "Akele", "Azdobn", "Stimcul"],
        "filiae_lucis": ["I", "Heeoa", "Ih", "Beigia", "Ilr", "Stimcul", "Dmal"],
        "filii_filiorum_lucis": ["S", "Ab", "Ath", "Ized", "Ekiei", "Madimi", "Esemeli"],
        "filii_lucis": {
            "sloane_3188_text": ["E", "An", "Ave", "Liba", "Rocle", "Hagonel", "Ilemese"],
            "sloane_3188_fol30r": ["El", "An", "Ave", "Liba", "Rocle", "Hagonel", "Ilemese"],
        },
    },
    "innermost_heptagon_zabathiel": ["Z", "A", "B", "A", "T", "H", "I_21_8"],
    "pentagram_split_archangels": [["Z", "EDEKIEIL"], ["M", "ADIMIEL"], ["S", "EMELIEL"], ["N", "OGAHEL"], ["C", "ORABIEL"]],
    "central_cross_levanael": {"top": "VA", "left": "LE", "right": "NA", "bottom": "el"},
    "edition_variants": {
        "sloane_3188_text": {
            "label": "Sloane MS 3188 Diary Text Tradition (Whitby 1982)",
            "witness_note": "BL Sloane MS 3188 fol. 19a-22b dictated text: unvisited outer slots 6='n'(6), 21='y'(14), 35='o'(19); Filii Lucis top='E'.",
            "slot_6": {"char": "n", "jump_number": 6},
            "slot_21": {"char": "y", "jump_number": 14},
            "slot_35": {"char": "o", "jump_number": 19},
            "filii_lucis_first": "E",
        },
        "sloane_3188_fol30r": {
            "label": "Sloane MS 3188 fol. 30r Full-Page Diagram Tradition (Clay Holden 1996)",
            "witness_note": "BL Sloane MS 3188 fol. 30r full diagram: unvisited outer slots 6='m'(6), 21='y'(15), 35='o'(17); Filii Lucis top='El'. All 7 derived God names invariant.",
            "slot_6": {"char": "m", "jump_number": 6},
            "slot_21": {"char": "y", "jump_number": 15},
            "slot_35": {"char": "o", "jump_number": 17},
            "filii_lucis_first": "El",
        },
    },
    "manuscript_header_fol30r": {
        "title_left": "SIGILLVM DEI; ÆMÆTH:",
        "title_emeth": "EMETH",
        "subtitle_top": "nuncupatum:",
        "subtitle_dei": "DEI",
        "hebrew_lines": ["אֱמֶת", "אֵמֶת"],
        "hebrew_gloss": "hebraicæ",
        "locator": "BL Sloane MS 3188, fol. 30r",
    },
    "reverse_agla_seal": {
        "cross_type": "cross_crosslet_five_crosses",
        "quadrant_letters": {"top_left": "A", "top_right": "G", "bottom_left": "L", "bottom_right": "A"},
        "witness_id": "bl_sloane_ms_3188_dee",
        "locator": "BL Sloane MS 3188, fol. 10a; corroborated by British Museum wax discs P&E 1838,1232.90a-c",
    },
}

def _is_verified_canon(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("data_status") == "verified_canon"
    except Exception:
        return False

def _make_smoke_tower_grid(row6_holy_12: str, seed_offset: int):
    return [list(row6_holy_12) if r == 6 else [CANONICAL_21_LIST[(seed_offset + r * 7 + c * 3) % 21] for c in range(12)] for r in range(13)]

def build_smoke_great_table():
    air_grid, water_grid, earth_grid, fire_grid = _make_smoke_tower_grid("OROIBAHAOZPI", 0), _make_smoke_tower_grid("MPHARSLGAIOL", 5), _make_smoke_tower_grid("MORDIALHCTGA", 11), _make_smoke_tower_grid("OIPTEAAPDOCE", 17)
    sample_from = air_grid[0][0]; sample_to = "R" if sample_from != "R" else "Z"
    return {
        "entity_id": "enochian:great_table:earth", "tradition_id": "dee_enochian_1580s", "data_status": "synthetic_smoke_fixture", "alphabet_policy": "strict_21_canonical",
        "base_recension": {"recension_id": "1584_original", "date_received": "1584-06-25", "place": "Krakow", "witness_id": "bl_sloane_ms_3191_dee", "locator": "Liber Scientiae / Cotton App. XLVI (25 June 1584)"},
        "tablet_of_union": {"rows": 4, "cols": 5, "grid": [list("EXARP"), list("HCOMA"), list("NANTA"), list("BITOM")], "witness_id": "eebo_casaubon_1659_a37357", "locator": "Book of Mysteries / Black Cross of Union"},
        "watchtowers_1584": {
            "air": {"element": "air", "compass_1584": "east", "three_holy_names": ["ORO", "IBAH", "AOZPI"], "rows": 13, "cols": 12, "grid": air_grid},
            "water": {"element": "water", "compass_1584": "west", "three_holy_names": ["MPH", "ARSL", "GAIOL"], "rows": 13, "cols": 12, "grid": water_grid},
            "earth": {"element": "earth", "compass_1584": "north", "three_holy_names": ["MOR", "DIAL", "HCTGA"], "rows": 13, "cols": 12, "grid": earth_grid},
            "fire": {"element": "fire", "compass_1584": "south", "three_holy_names": ["OIP", "TEAA", "PDOCE"], "rows": 13, "cols": 12, "grid": fire_grid},
        },
        "recension_1587_raphael": {
            "recension_id": "1587_raphael_recensed", "date_received": "1587-04-20", "place": "Trebona", "witness_id": "eebo_casaubon_1659_a37357", "locator": "A True & Faithful Relation (20 April 1587, Tabula Recensa)",
            "tower_compass_assignment": {"air": "east", "water": "west", "earth": "north", "fire": "south"},
            "subquadrant_rearrangement": [{"tower": "air", "from_quadrant": "TL", "to_quadrant": "TL", "note": "冒烟占位置换"}],
            "cell_patches": [{"tower": "air", "row": 0, "col": 0, "from_letter": sample_from, "to_letter": sample_to, "witness_id": "eebo_casaubon_1659_a37357", "locator": "Tabula Recensa (20 April 1587)", "rationale": "冒烟补丁示例"}],
        },
        "transcription_variants": [{"recension_id": "1587_raphael_recensed", "tower": "air", "row": 0, "col": 0, "reading": sample_from, "witness_id": "bl_sloane_ms_3191_dee", "locator": "Sloane MS 3191 collation note", "note": "区分修订与刊本排印异文"}],
    }

def build_smoke_sigillum_dei():
    slots = [None] * 40
    def place_chain(coords_chars, jump_dir, connect_to=None):
        for i, (idx, ch, is_cap) in enumerate(coords_chars):
            nxt = coords_chars[i + 1][0] if i < len(coords_chars) - 1 else connect_to
            j_num, j_dir = (None, None) if nxt is None else (((nxt - idx) % 40, "above_cw") if jump_dir == "above_cw" else ((idx - nxt) % 40, "below_ccw"))
            slots[idx] = {"slot_index": idx, "char": ch, "is_capital_start": is_cap, "is_unused_anchor": False, "jump_number": j_num, "jump_direction": j_dir}
    place_chain([(0, "T", True), (4, "h", False), (8, "a", False), (12, "a", False), (16, "o", False), (20, "t", False), (24, "h", False)], "above_cw")
    place_chain([(1, "A", True), (5, "a", False)], "above_cw", connect_to=16)
    place_chain([(2, "G", True), (38, "a", False), (34, "l", False), (30, "a", False), (26, "a", False), (22, "s", False)], "below_ccw")
    place_chain([(3, "G", True), (7, "e", False), (11, "t", False), (15, "h", False), (19, "o", False), (23, "g", False)], "above_cw")
    place_chain([(6, "G", True), (10, "a", False), (14, "l", False), (18, "e", False), (21, "t", False), (25, "h", False), (29, "o", False), (33, "g", False)], "above_cw")
    place_chain([(9, "H", True), (13, "o", False), (17, "r", False), (27, "l", False), (31, "o", False), (35, "n", False)], "above_cw")
    place_chain([(28, "I", True), (32, "n", False), (36, "n", False), (37, "o", False)], "below_ccw", connect_to=35)
    slots[39] = {"slot_index": 39, "char": "A", "display_char": "ω", "is_capital_start": False, "is_unused_anchor": True, "jump_number": None, "jump_direction": None, "glyph_note": "Sloane MS 3188 外环唯一不参与推导的大号 A"}
    rows_7 = ["SAAIEME", "BTZKASE", "HEIDENE", "DEIMOLA", "IMEGCBE", "ILAOIVE", "IHRLAAL"]
    arc_specs = [
        ("G", "G", 5, "g_top_cross"),
        ("A", "A", 24, "a_right_cross"),
        ("L", "L", 30, "l_cross"),
        ("E", "XE", 21, "xe_cross"),
        ("T", "T", 9, "t_cross"),
        ("H", "H", 14, "h_double_cross"),
        ("O", "OG", None, "og_shield_cross"),
    ]
    return {
        "entity_id": "enochian:sigillum_dei_aemeth", "tradition_id": "dee_enochian_1580s", "data_status": "synthetic_smoke_fixture", "witness_id": "bl_sloane_ms_3188_dee",
        "locator": "Liber II (Mysteriorum Libri Quinque), fol. 17r-20v, 19-21 March 1582", "outer_ring_40": slots,
        "derived_seven_god_names": [{"start_slot": 0, "raw_derived": "Thaaoth", "canonical_pronunciation": "Thaoth", "planet_attribution": "saturn"}, {"start_slot": 2, "raw_derived": "Galaas", "canonical_pronunciation": "Galas", "planet_attribution": "sun"}, {"start_slot": 3, "raw_derived": "Gethog", "canonical_pronunciation": "Gethog", "planet_attribution": "moon"}, {"start_slot": 9, "raw_derived": "Horlon", "canonical_pronunciation": "Horlon", "planet_attribution": "mars"}, {"start_slot": 28, "raw_derived": "Innon", "canonical_pronunciation": "Innon", "planet_attribution": "mercury"}, {"start_slot": 1, "raw_derived": "Aaoth", "canonical_pronunciation": "Aoth", "planet_attribution": "jupiter"}, {"start_slot": 6, "raw_derived": "Galethog", "canonical_pronunciation": "Galethog", "planet_attribution": "venus"}],
        "outer_heptagon_arcs": [{"arc_index": i, "base_letter": b, "manuscript_glyph_text": mg, "sigil_style": st, "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": mn} for i, (b, mg, mn, st) in enumerate(arc_specs)],
        "tabula_collecta_7x7": {"rows": 7, "cols": 7, "grid": [list(r) for r in rows_7], "row_secret_names": rows_7},
        "planetary_archangels": [{"planet": "saturn", "dee_spelling": "Zabathiel", "placement_zone": "innermost_heptagon", "special_ligature_note": "末尾 E 与 L 合写为复合字符"}, {"planet": "jupiter", "dee_spelling": "Zedekiel", "placement_zone": "pentagram_perimeter", "special_ligature_note": "五芒星外周五天使之一 (Z)"}, {"planet": "mars", "dee_spelling": "Madimiel", "placement_zone": "pentagram_perimeter", "special_ligature_note": "五芒星外周五天使之一 (M)"}, {"planet": "sun", "dee_spelling": "Semeliel", "placement_zone": "pentagram_perimeter", "special_ligature_note": "五芒星外周五天使之一 (S)"}, {"planet": "venus", "dee_spelling": "Nogahiel", "placement_zone": "pentagram_perimeter", "special_ligature_note": "五芒星外周五天使之一 (N)"}, {"planet": "mercury", "dee_spelling": "Corabiel", "placement_zone": "pentagram_perimeter", "special_ligature_note": "五芒星外周五天使之一 (C)"}, {"planet": "moon", "dee_spelling": "Levanael", "placement_zone": "central_cross", "special_ligature_note": "环绕最中心十字架排列"}],
        "full_seal_layers": json.loads(json.dumps(DEFAULT_FULL_SEAL_LAYERS)),
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--force", action="store_true", help="强制覆写已存在且处于 verified_canon 状态的目标文件")
    args = parser.parse_args()
    witnesses = json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))
    existing = {w["witness_id"] for w in witnesses}
    for w in ENOCHIAN_WITNESSES:
        if w["witness_id"] not in existing: witnesses.append(w)
    WITNESSES_PATH.write_text(json.dumps(witnesses, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    ENOCH_DIR.mkdir(parents=True, exist_ok=True)
    (ENOCH_DIR / "enochian_alphabet.json").write_text(json.dumps(ENOCHIAN_21_ALPHABET, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    if args.smoke_test:
        gt_path = ENOCH_DIR / "great_table.json"
        sda_path = ENOCH_DIR / "sigillum_dei_aemeth.json"
        if args.force or not _is_verified_canon(gt_path):
            gt_path.write_text(json.dumps(build_smoke_great_table(), ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        if args.force or not _is_verified_canon(sda_path):
            sda_path.write_text(json.dumps(build_smoke_sigillum_dei(), ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main()
