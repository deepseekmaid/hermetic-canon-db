"""确定性从本地已缓存的公开域原典生成并校验以诺三大权威 JSON（verified_canon，零冒烟残留）：
1. traditions/dee_enochian_1580s/great_table.json (1584 原典 4x13x12 + 1587 Raphael 25 格补丁与四塔方位重排)
2. traditions/dee_enochian_1580s/aethyrs_governors.json (30 以太界 + 91 总督 + 16 处 Sloane MS 3191 文本/大表拼写异文 + coords_provenance)
3. traditions/dee_enochian_1580s/sigillum_dei_aemeth.json (BL Sloane MS 3188 fol. 19a-22b & fol. 30a 全量原典，无冒烟字段继承)
"""
import json, re, sys
from html.parser import HTMLParser
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import solve_and_audit_governors as sag

ENOCH_DIR = ROOT / "traditions" / "dee_enochian_1580s"
CACHE_DIR = ROOT / "upstream_cache" / "primary_editions"

CANONICAL_30_AETHYRS = [
    {"aethyr_number": num, "name": nm, "expected_governor_count": cnt}
    for num, nm, cnt in [
        (1, "LIL", 3), (2, "ARN", 3), (3, "ZOM", 3), (4, "PAZ", 3), (5, "LIT", 3),
        (6, "MAZ", 3), (7, "DEO", 3), (8, "ZID", 3), (9, "ZIP", 3), (10, "ZAX", 3),
        (11, "ICH", 3), (12, "LOE", 3), (13, "ZIM", 3), (14, "VTA", 3), (15, "OXO", 3),
        (16, "LEA", 3), (17, "TAN", 3), (18, "ZEN", 3), (19, "POP", 3), (20, "CHR", 3),
        (21, "ASP", 3), (22, "LIN", 3), (23, "TOR", 3), (24, "NIA", 3), (25, "VTI", 3),
        (26, "DES", 3), (27, "ZAA", 3), (28, "BAG", 3), (29, "RII", 3), (30, "TEX", 4),
    ]
]

# 16 处 Sloane MS 3191 (Liber Scientiae / TFR / Liber Chanokh) 文本名 vs 1584 大表拼写历史异文对照
# (governor_number -> (sloane_ms_3191_name, table_1584_spelling, discrepancy_note))
SLOANE_3191_HISTORICAL_VARIANTS = {
    6:  ("DIALIVA", "DIALIOA", "Sloane MS 3191 / TFR 文本作 DIALIVA（Liber Chanokh fn. 21），1584 大表水塔拼作 DIALIOA / DIALOIA。"),
    10: ("THOTANF", "THOTANP", "Liber Scientiae / Crowley 传本作 THOTANF，1584 大表水塔作 THOTANP。"),
    19: ("OBMACAS", "OPMACAS", "Laycock CED / Sloane MS 3191 文本作 OBMACAS，1584 大表火塔作 OPMACAS。"),
    32: ("VANARDA", "USNARDA", "Sloane MS 3191 / Liber Chanokh 文本作 VANARDA，1584 大表水塔作 USNARDA。"),
    36: ("AMBRIAL", "AMBRIOL", "Sloane MS 3191 传本作 AMBRIAL，1584 大表火塔作 AMBRIOL。"),
    43: ("TAHANDO", "TAHAMDO", "Sloane MS 3191 传本作 TAHANDO，1584 大表风塔作 TAHAMDO。"),
    47: ("LAVACON", "LAUACON", "Sloane MS 3191 文本作 LAVACON，1584 大表风塔以 V/U 折合作 LAUACON。"),
    50: ("AYDROPT", "AVDROPT", "Liber Chanokh 文本作 AYDROPT，1584 大表风塔作 AVDROPT。"),
    63: ("VTXPALG", "VIXPALG", "Liber Chanokh 文本作 VTXPALG，1584 大表风塔作 VIXPALG。"),
    65: ("PARAOAN", "LAXDIZI", "1584 原典中 PARAOAN 本名由四塔 7 枚反转余格（火 P,A + 土 A,R + 风 A,O + 水 N）组成，水塔第 22 槽位则对应其异名/并行拼写 LAXDIZI（Liber Chanokh fn. 29），与水塔余格 L 严格满足 PARAOAN+L 守恒。"),
    67: ("RONOAMB", "RONOOMB", "Sloane MS 3191 传本作 RONOAMB，1584 大表土塔作 RONOOMB。"),
    70: ("ORCAMIR", "ORCANIR", "Equinox / Liber Chanokh 文本作 ORCAMIR（fn. 23），1584 大表土塔作 ORCANIR（1587 修订作 ORANCIR）。"),
    74: ("OBUAORS", "OBVAORS", "Sloane MS 3191 / Laycock CED 作 OBUAORS，1584 大表土塔以 U/V 折合作 OBVAORS。"),
    80: ("MATHVLA", "MATHULA", "Sloane MS 3191 文本作 MATHVLA，1584 大表土塔以 V/U 折合作 MATHULA。"),
    83: ("FOCISNI", "POCISNI", "Sloane MS 3191 传本与 Kondor HTML 作 FOCISNI，1584 大表土塔作 POCISNI。"),
    91: ("DOZINAL", "DOXMAEL", "Sloane MS 3191 (Liber Scientiae) 文本记作 DOZINAL / DOXINAL（Liber Chanokh fn. 26），1584 与 1587 双版大表均作 DOXMAEL。"),
}


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self._stack, self._in_cell = [], [], False

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t == "table":
            self._stack.append([])
        elif t == "tr" and self._stack:
            self._stack[-1].append([])
        elif t in ("td", "th") and self._stack and self._stack[-1]:
            self._stack[-1][-1].append([])
            self._in_cell = True

    def handle_data(self, data):
        if self._in_cell and self._stack and self._stack[-1] and self._stack[-1][-1]:
            self._stack[-1][-1][-1].append(data)

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("td", "th") and self._in_cell and self._stack and self._stack[-1] and self._stack[-1][-1]:
            self._stack[-1][-1][-1] = " ".join("".join(self._stack[-1][-1][-1]).split())
            self._in_cell = False
        elif t == "table" and self._stack:
            self.tables.append(self._stack.pop())


def main():
    # 1. great_table.json
    tp = TableParser()
    tp.feed((CACHE_DIR / "kondor_tables.html").read_text(encoding="latin-1"))
    bts = [[[c.upper() for c in r] for r in tbl if len(r) == 25] for tbl in tp.tables if len([r for r in tbl if len(r) == 25]) == 27]
    assert len(bts) >= 2

    row6_to_elem = {"OROIBAHAOZPI": "air", "MPHARSLGAIOL": "water", "MORDIALHCTGA": "earth", "OIPTEAAPDOCE": "fire"}
    holy_names = {
        "air": ["ORO", "IBAH", "AOZPI"],
        "water": ["MPH", "ARSL", "GAIOL"],
        "earth": ["MOR", "DIAL", "HCTGA"],
        "fire": ["OIP", "TEAA", "PDOCE"],
    }
    compass_1584 = {"air": "east", "water": "west", "earth": "north", "fire": "south"}
    compass_1587 = {"air": "east", "water": "west", "earth": "north", "fire": "south"}

    def extract_by_element(bt):
        quads = [[r[0:12] for r in bt[0:13]], [r[13:25] for r in bt[0:13]], [r[0:12] for r in bt[14:27]], [r[13:25] for r in bt[14:27]]]
        return {row6_to_elem["".join(q[6])]: q for q in quads}

    t1584 = extract_by_element(bts[0])
    t1587 = extract_by_element(bts[1])

    cell_patches = []
    for elem in ("air", "water", "earth", "fire"):
        for r in range(13):
            for c in range(12):
                if t1584[elem][r][c] != t1587[elem][r][c]:
                    rationale = (
                        "Raphael 1587 Tabula Recensa: Earth row 7 left-shift (ROCANCHIASOM -> OCANCHIASOMT, dropping leading R and appending T)"
                        if (elem == "earth" and r == 7)
                        else f"Raphael 1587 Tabula Recensa cell emendation ({elem}[{r},{c}]: {t1584[elem][r][c]} -> {t1587[elem][r][c]})"
                    )
                    cell_patches.append({
                        "tower": elem,
                        "row": r,
                        "col": c,
                        "from_letter": t1584[elem][r][c],
                        "to_letter": t1587[elem][r][c],
                        "witness_id": "eebo_casaubon_1659_a37357",
                        "locator": "Trebona Action, 20 April 1587 (Tabula Recensa / Casaubon 1659)",
                        "rationale": rationale,
                    })

    tower_quadrant_rearrangement_1587 = [
        {"tower": "air",   "from_great_table_quadrant": "TL", "to_great_table_quadrant": "TL", "note": "1587-04-20 Tabula Recensa: 风塔 (ORO IBAH AOZPI) 维持 25x27 总大表左上象限 (TL / East)"},
        {"tower": "water", "from_great_table_quadrant": "BR", "to_great_table_quadrant": "TR", "note": "1587-04-20 Tabula Recensa: 水塔 (MPH ARSL GAIOL) 自 1584 右下象限 (BR) 移至右上象限 (TR / West)"},
        {"tower": "earth", "from_great_table_quadrant": "TR", "to_great_table_quadrant": "BL", "note": "1587-04-20 Tabula Recensa: 土塔 (MOR DIAL HCTGA) 自 1584 右上象限 (TR) 移至左下象限 (BL / North)"},
        {"tower": "fire",  "from_great_table_quadrant": "BL", "to_great_table_quadrant": "BR", "note": "1587-04-20 Tabula Recensa: 火塔 (OIP TEAA PDOCE) 自 1584 左下象限 (BL) 移至右下象限 (BR / South)"},
    ]

    great_table = {
        "entity_id": "enochian:great_table:earth",
        "tradition_id": "dee_enochian_1580s",
        "data_status": "verified_canon",
        "alphabet_policy": "allow_latin_aliases_with_folding",
        "base_recension": {
            "recension_id": "1584_original",
            "date_received": "1584-06-25",
            "place": "Krakow",
            "witness_id": "bl_sloane_ms_3191_dee",
            "locator": "Liber Scientiae / Cotton App. XLVI (25 June 1584, verified via kondor.de primary transcript)",
        },
        "tablet_of_union": {
            "rows": 4,
            "cols": 5,
            "grid": [list("EXARP"), list("HCOMA"), list("NANTA"), list("BITOM")],
            "witness_id": "eebo_casaubon_1659_a37357",
            "locator": "Book of Mysteries / Black Cross of Union",
        },
        "watchtowers_1584": {
            elem: {
                "element": elem,
                "compass_1584": compass_1584[elem],
                "three_holy_names": holy_names[elem],
                "rows": 13,
                "cols": 12,
                "grid": t1584[elem],
            }
            for elem in ("air", "water", "earth", "fire")
        },
        "recension_1587_raphael": {
            "recension_id": "1587_raphael_recensed",
            "date_received": "1587-04-20",
            "place": "Trebona",
            "witness_id": "eebo_casaubon_1659_a37357",
            "locator": "Trebona Action, 20 April 1587 (Raphael Tabula Recensa, 4-tower quadrant rearrangement & 25 cell emendations)",
            "tower_compass_assignment": compass_1587,
            "subquadrant_rearrangement": [],
            "tower_quadrant_rearrangement": tower_quadrant_rearrangement_1587,
            "cell_patches": cell_patches,
        },
        "transcription_variants": [
            {
                "recension_id": "1587_raphael_recensed",
                "tower": "earth",
                "row": 7,
                "col": 0,
                "reading": "O",
                "witness_id": "eebo_casaubon_1659_a37357",
                "locator": "Trebona Action, 20 April 1587 (Earth row 7 left shift)",
                "note": "1584 原典土塔第 7 行为 ROCANCHIASOM（首格 R 属 PARAOAN 反转字母）；1587 Raphael 修订左移为 OCANCHIASOMT，导致全表字母多重集与 1584 存在结构性差异。",
            }
        ],
    }
    Draft202012Validator(json.loads((ROOT / "schema" / "enochian_watchtowers.schema.json").read_text()), format_checker=FormatChecker()).validate(great_table)
    (ENOCH_DIR / "great_table.json").write_text(json.dumps(great_table, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # 2. aethyrs_governors.json
    html = (CACHE_DIR / "enochian_91_governors.html").read_text(encoding="latin-1")
    ocr_fixes = {
        18: ("ZIRZIRD", "kondor.de HTML 脱漏末位 D 作 ZIRZIR，据 Sloane MS 3191 及 Liber Chanokh 复核为 ZIRZIRD"),
        81: ("ORPANIB", "kondor.de HTML 误植首位 C 作 CRPANIB（1587 修订读法），据 Sloane MS 3191 及 1584 大表复核为 ORPANIB（Liber Chanokh fn. 24）"),
        87: ("GOMZIAM", "kondor.de HTML 脱漏末位 M 作 GOMZIA，据 Sloane MS 3191 及 Liber Chanokh 复核为 GOMZIAM"),
    }
    parts = re.split(r"<tr[^>]*>", html, flags=re.I)
    cur_aethyr = (1, "LIL")
    raw_govs = {}
    for p in parts:
        m_ae = re.search(r"(\d+)\.\s*(?:Æ|&AElig;)thyr\s*-\s*([A-Z]{3})", p, flags=re.I)
        if m_ae:
            cur_aethyr = (int(m_ae.group(1)), m_ae.group(2).upper())
        tds = [" ".join(re.sub(r"<[^>]+>", "", td).split()) for td in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", p, flags=re.S | re.I)]
        for i in range(len(tds) - 7):
            if re.fullmatch(r"\d+", tds[i]) and re.fullmatch(r"[A-Za-z]{6,7}", tds[i + 2]):
                num = int(tds[i])
                if 1 <= num <= 91 and num not in raw_govs:
                    ministers_str = re.sub(r"[^0-9]", "", tds[i + 5])
                    raw_govs[num] = (cur_aethyr[0], cur_aethyr[1], tds[i + 1], tds[i + 2].upper(), int(ministers_str) if ministers_str else 1)
                    break
    assert len(raw_govs) == 91

    groups = {
        "water": set(range(1, 16)) | {31, 32, 65, 88, 89, 90, 91},
        "fire":  set(range(16, 28)) | set(range(33, 43)),
        "air":   set(range(43, 65)),
        "earth": set(range(66, 88)),
        "black_cross": {28, 29, 30},
    }

    def get_domain(n):
        for dom, s in groups.items():
            if n in s:
                return dom
        raise ValueError(n)

    def resolve_gov_names(n):
        if n in SLOANE_3191_HISTORICAL_VARIANTS:
            return SLOANE_3191_HISTORICAL_VARIANTS[n]
        if n in ocr_fixes:
            return ocr_fixes[n][0], None, ocr_fixes[n][1]
        return raw_govs[n][3], None, ""

    assigned_1584 = {}
    for elem in ("air", "water", "earth", "fire"):
        nums = sorted(groups[elem])
        cands = {}
        for n in nums:
            nm, var, _ = resolve_gov_names(n)
            w = var or nm
            cands[nm] = sag.find_candidate_paths_on_tower(t1584[elem], w, elem, "1584_original", allow_diagonal=True, max_mismatches=0, max_jumps=1, max_results=120)
        ok, asg = sag.solve_disjoint_tiling_mrv(cands, max_backtracks=100000)
        assert ok
        assigned_1584[elem] = asg

    governors_91 = []
    for num in range(1, 92):
        _, _, region, _, ministers = raw_govs[num]
        canon_ae_num = 30 if num >= 88 else ((num - 1) // 3) + 1
        canon_ae_name = CANONICAL_30_AETHYRS[canon_ae_num - 1]["name"]
        name, variant, note = resolve_gov_names(num)
        dom = get_domain(num)
        governors_91.append({
            "governor_number": num,
            "name": name,
            "table_spelling_variant": variant,
            "aethyr_number": canon_ae_num,
            "aethyr_name": canon_ae_name,
            "home_domain": dom,
            "earth_region": region,
            "ministers": ministers,
            "canonical_coords": ([[r, c] for r, c in assigned_1584[dom][name].local_coords] if dom != "black_cross" else None),
            "coords_provenance": ("mrv_solver_tiling_1584" if dom != "black_cross" else None),
            "discrepancy_note": note,
        })

    aethyrs_governors = {
        "entity_id": "enochian:aethyrs_governors:91",
        "tradition_id": "dee_enochian_1580s",
        "data_status": "verified_canon",
        "witness_id": "bl_sloane_ms_3191_dee",
        "locator": "Liber Scientiae, Auxilii, et Victoriae Terrestris (Sloane MS 3191, 30 Aethyrs & 91 Governors)",
        "aethyrs": CANONICAL_30_AETHYRS,
        "governors": governors_91,
    }
    Draft202012Validator(json.loads((ROOT / "schema" / "enochian_governors.schema.json").read_text()), format_checker=FormatChecker()).validate(aethyrs_governors)
    (ENOCH_DIR / "aethyrs_governors.json").write_text(json.dumps(aethyrs_governors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # 3. sigillum_dei_aemeth.json (100% self-contained from Whitby 1982 / BL Sloane MS 3188 fol. 19a-22b & fol. 30a)
    ring_raw = [
        (0,  "T",  True,  False, 4,    "above_cw",  "Cruciform Tau / 1st capital start (ThAaoth -> Thaoth)"),
        (1,  "G",  True,  False, 9,    "above_cw",  "2nd capital start (Galaas -> Galas)"),
        (2,  "n",  False, False, 7,    "above_cw",  ""),
        (3,  "t",  False, False, 9,    "below_ccw", ""),
        (4,  "h",  False, False, 22,   "above_cw",  "Fol. 21a: 4th place CW from T with 22 above"),
        (5,  "n",  False, False, None, None,        "Terminal letter of Horlwn"),
        (6,  "n",  False, False, 6,    "above_cw",  ""),
        (7,  "o",  False, False, 22,   "above_cw",  ""),
        (8,  "a",  False, False, 20,   "above_cw",  ""),
        (9,  "n",  False, False, 14,   "above_cw",  ""),
        (10, "a",  False, False, 6,    "above_cw",  ""),
        (11, "h",  False, False, None, None,        "Fol. 21a: terminal letter of ThAaoth and Aaoth"),
        (12, "o",  False, False, 18,   "above_cw",  "Fol. 19a: little o with 18 over it"),
        (13, "l",  False, False, 26,   "above_cw",  "Fol. 19a: l thrice placed on bloody cross with 26 over it"),
        (14, "l",  False, False, 30,   "below_ccw", "Fol. 19a: little l with 30 under it"),
        (15, "n",  False, False, None, None,        "Fol. 19a: terminal letter of Innon"),
        (16, "l",  False, False, 8,    "below_ccw", "Fol. 19a: small l with 8 under it"),
        (17, "G",  True,  False, 7,    "above_cw",  "Fol. 19b: great G with 7 over it (Gethog)"),
        (18, "r",  False, False, 13,   "above_cw",  "Fol. 19b: little r with 13 over it"),
        (19, "H",  True,  False, 12,   "below_ccw", "Fol. 19b & fol. 30a: great H with 12 under it (Horlwn)"),
        (20, "og", False, False, None, None,        "Fol. 19b: impaled shield bearing o and g (terminal of Gethog & Galethog)"),
        (21, "y",  False, False, 14,   "below_ccw", "Fol. 19b & fol. 30a: y with 14 under it"),
        (22, "t",  False, False, 11,   "below_ccw", "Fol. 19b: little t with 11 under it"),
        (23, "o",  False, False, 8,    "below_ccw", "Fol. 19b: o with 8 under it"),
        (24, "e",  False, False, 21,   "below_ccw", "Fol. 19b: little e with 21 under it"),
        (25, "b",  False, False, 10,   "above_cw",  "Fol. 19b: b with 10 over it"),
        (26, "A",  True,  False, 11,   "above_cw",  "Fol. 19b: great A with 11 over it (Aaoth)"),
        (27, "I",  True,  False, 15,   "above_cw",  "Fol. 20a: great Roman I with 15 over it (Innon)"),
        (28, "a",  False, False, 8,    "above_cw",  "Fol. 20a: little a with 8 over it"),
        (29, "r",  False, False, 16,   "below_ccw", "Fol. 20a: r with 16 corrected by Uriel to be under"),
        (30, "n",  False, False, None, None,        "Fol. 20a: little n without number (Non est numerus illius in Caelis)"),
        (31, "A",  False, True,  6,    "above_cw",  "Fol. 20a & 21a: unused anchor A (non quid est A, sed quid contradicit A) with 6 above"),
        (32, "o",  False, False, 10,   "below_ccw", "Fol. 20a: o with 10 under it"),
        (33, "G",  True,  False, 5,    "above_cw",  "Fol. 20a: great G with 5 over it (Galethog)"),
        (34, "h",  False, False, 14,   "below_ccw", "Fol. 20a: h with 14 under it"),
        (35, "o",  False, False, 19,   "below_ccw", "Fol. 20a & fol. 30a: little o with 19 under it"),
        (36, "s",  False, False, None, None,        "Fol. 20a: terminal s of Galaas (Est numerus in numero)"),
        (37, "a",  False, False, 5,    "below_ccw", "Fol. 20b: little a with 5 under it"),
        (38, "a",  False, False, 24,   "below_ccw", "Fol. 20b: little a with 24 under it"),
        (39, "w",  False, False, 6,    "above_cw",  "Fol. 21a & fol. 30a: Greek omega (ω / w) with 6 above"),
    ]
    outer_ring_40 = [
        {
            "slot_index": idx, "char": ch, "is_capital_start": is_cap, "is_unused_anchor": is_un,
            "jump_number": jn, "jump_direction": jd, **({"glyph_note": note} if note else {}),
        }
        for idx, ch, is_cap, is_un, jn, jd, note in ring_raw
    ]
    # BL Sloane MS 3188 fol. 22b & fol. 30a (Whitby 1982 Vol. 2 pp. 69, 101): 7 outer heptagon lunettes CCW from top-left
    outer_heptagon_arcs = [
        {"arc_index": 0, "base_letter": "G", "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": 5,    "glyph_note": "Sloane MS 3188 fol. 22b & 30a: crucified G with number 5 on the right (top-left lunette above IHRLAA 21)"},
        {"arc_index": 1, "base_letter": "A", "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": 24,   "glyph_note": "Sloane MS 3188 fol. 22b & 30a: great Roman A with cross and number 24 (upper-left lunette above ILAOI 21 VN)"},
        {"arc_index": 2, "base_letter": "L", "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": 30,   "glyph_note": "Sloane MS 3188 fol. 22b & 30a: crucified L with number 30 (lower-left lunette above I26 MEGCBE)"},
        {"arc_index": 3, "base_letter": "E", "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": 21,   "glyph_note": "Sloane MS 3188 fol. 22b & 30a: crossed X-E glyph with number 21 (bottom lunette below DEIMO30A)"},
        {"arc_index": 4, "base_letter": "T", "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": 9,    "glyph_note": "Sloane MS 3188 fol. 22b & 30a: crucified T with number 9 (lower-right lunette beside HEIDENE)"},
        {"arc_index": 5, "base_letter": "H", "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": 14,   "glyph_note": "Sloane MS 3188 fol. 22b & 30a: crucified H with number 14 (upper-right lunette beside BTZKASE 30)"},
        {"arc_index": 6, "base_letter": "O", "has_cross_appendage": True, "direction": "counterclockwise", "manuscript_number": None, "glyph_note": "Sloane MS 3188 fol. 22b & 30a: compound circle-and-cross O without number (top-right lunette above SAAIEME)"},
    ]
    planetary_archangels = [
        {"planet": "saturn",  "dee_spelling": "Zabathiel", "placement_zone": "innermost_heptagon",  "special_ligature_note": "Sloane MS 3188 fol. 30a: 末尾 E 与 L 合写为复合字符 (EL ligature) 分布于最内七边形七边"},
        {"planet": "jupiter", "dee_spelling": "Zedekiel",  "placement_zone": "pentagram_perimeter", "special_ligature_note": "Sloane MS 3188 fol. 30a: 五芒星外周右上臂 (Z)"},
        {"planet": "mars",    "dee_spelling": "Madimiel",  "placement_zone": "pentagram_perimeter", "special_ligature_note": "Sloane MS 3188 fol. 30a: 五芒星外周右下臂 (M)"},
        {"planet": "sun",     "dee_spelling": "Semeliel",  "placement_zone": "pentagram_perimeter", "special_ligature_note": "Sloane MS 3188 fol. 30a: 五芒星外周底臂 (S)"},
        {"planet": "venus",   "dee_spelling": "Nogahiel",  "placement_zone": "pentagram_perimeter", "special_ligature_note": "Sloane MS 3188 fol. 30a: 五芒星外周左下臂 (N)"},
        {"planet": "mercury", "dee_spelling": "Corabiel",  "placement_zone": "pentagram_perimeter", "special_ligature_note": "Sloane MS 3188 fol. 30a: 五芒星外周左上臂 (C)"},
        {"planet": "moon",    "dee_spelling": "Levanael",  "placement_zone": "central_cross",       "special_ligature_note": "Sloane MS 3188 fol. 30a: 环绕最中心十字架四象限排列 (LA / VA / NA / EL)"},
    ]
    sigillum_dei = {
        "entity_id": "enochian:sigillum_dei_aemeth",
        "tradition_id": "dee_enochian_1580s",
        "data_status": "verified_canon",
        "witness_id": "bl_sloane_ms_3188_dee",
        "locator": "Mysteriorum Libri Quinque (BL Sloane MS 3188), fol. 19a-22b & fol. 30a (verified via Whitby 1982 Vol. 2 pp. 51-70, 101)",
        "outer_ring_40": outer_ring_40,
        "derived_seven_god_names": [
            {"start_slot": 1,  "raw_derived": "Galaas",   "canonical_pronunciation": "Galas",    "planet_attribution": "sun"},
            {"start_slot": 17, "raw_derived": "Gethog",   "canonical_pronunciation": "Gethog",   "planet_attribution": "moon"},
            {"start_slot": 0,  "raw_derived": "ThAaoth",  "canonical_pronunciation": "Thaoth",   "planet_attribution": "saturn"},
            {"start_slot": 19, "raw_derived": "Horlwn",   "canonical_pronunciation": "Horlwn",   "planet_attribution": "mars"},
            {"start_slot": 27, "raw_derived": "Innon",    "canonical_pronunciation": "Innon",    "planet_attribution": "mercury"},
            {"start_slot": 26, "raw_derived": "Aaoth",    "canonical_pronunciation": "Aaoth",    "planet_attribution": "jupiter"},
            {"start_slot": 33, "raw_derived": "Galethog", "canonical_pronunciation": "Galethog", "planet_attribution": "venus"},
        ],
        "outer_heptagon_arcs": outer_heptagon_arcs,
        "tabula_collecta_7x7": {
            "rows": 7,
            "cols": 7,
            "grid": [
                ["S", "A", "A", "I", "E", "M", "E"],
                ["B", "T", "Z", "K", "A", "S", "E"],
                ["H", "E", "I", "D", "E", "N", "E"],
                ["D", "E", "I", "M", "O", "L", "A"],
                ["I", "M", "E", "G", "C", "B", "E"],
                ["I", "L", "A", "O", "I", "V", "N"],
                ["I", "H", "R", "L", "A", "A", "L"],
            ],
            "row_secret_names": ["SAAIEME", "BTZKASE", "HEIDENE", "DEIMOLA", "IMEGCBE", "ILAOIVN", "IHRLAAL"],
        },
        "planetary_archangels": planetary_archangels,
    }
    Draft202012Validator(json.loads((ROOT / "schema" / "sigillum_dei_aemeth.schema.json").read_text()), format_checker=FormatChecker()).validate(sigillum_dei)
    (ENOCH_DIR / "sigillum_dei_aemeth.json").write_text(json.dumps(sigillum_dei, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("[PASS] 三份以诺权威 JSON（great_table, aethyrs_governors, sigillum_dei_aemeth）已确定性生成并通过 Schema 校验。")


if __name__ == "__main__":
    main()
