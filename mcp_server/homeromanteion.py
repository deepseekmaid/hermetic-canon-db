#!/usr/bin/env python3
"""
古典《荷马神谕》（Homeromanteion，PGM VII.1-148 & 155-167 / P.Lond. I 121 + P.Oxy. LVI 3831 + P.Bon. 3）
三骰 216 组（6×6×6，ααα..ϛϛϛ）占断、语料检索与 30 日吉凶时刻表（Hemerologion）确定性引擎（v6.0.0 / 3.0.0）。

核心原典依据：
  1. 大英图书馆 P.Lond. I 121（= PGM VII.1-148, 155-167; TM 60204; Kenyon 1893 pp. 83-89, Public Domain）
  2. 奥克西林库斯纸莎草 P.Oxy. LVI 3831（TM 61274，含开篇五句阿波罗集句祷文及 111..253 补遗）
  3. 博洛尼亚纸莎草 P.Bon. 3（= Suppl.Mag. II 77; TM 61273，与 P.Oxy. 3831 共同印证前五签 ΑΘΗΝΑ 雅典娜藏头诗）
  4. 荷马希腊语校勘底本 Monro & Allen (1908-1920, tlg0012) 与 Samuel Butler (1898/1900, Public Domain) 逐行核校英译
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import unicodedata
from pathlib import Path
from typing import Any, Literal

CANON_RELEASE_TAG = "v6.0.0"
ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()


def get_xdg_cache_db_path() -> Path:
    xdg_raw = os.getenv("XDG_CACHE_HOME", "").strip()
    cache_root = Path(xdg_raw).expanduser() if xdg_raw else (Path.home() / ".cache")
    return (cache_root / "hermetic-canon-db" / CANON_RELEASE_TAG / "canon.sqlite").resolve()


def resolve_canon_db_path() -> Path:
    """Resolve default canon.sqlite path in strict 4-tier priority without ever pointing into site-packages/."""
    env_raw = os.getenv("HERMETIC_CANON_DB", "").strip()
    if env_raw:
        return Path(env_raw).expanduser().resolve()
    base_dir = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()
    local_dist = (base_dir / "dist" / "canon.sqlite").resolve()
    if local_dist.is_file():
        return local_dist
    cached_db = get_xdg_cache_db_path()
    if cached_db.is_file():
        return cached_db
    return local_dist


DEFAULT_SQLITE = resolve_canon_db_path()

TimeOfDay = Literal["morning", "midday", "afternoon_evening"]
EpicFilter = Literal["Iliad", "Odyssey", "papyrus_lacuna"]

GREEK_DICE_DIGITS: dict[int, str] = {
    1: "α",
    2: "β",
    3: "γ",
    4: "δ",
    5: "ε",
    6: "ϛ",
}

GREEK_DIGIT_TO_INT: dict[str, int] = {
    "α": 1,
    "Α": 1,
    "β": 2,
    "Β": 2,
    "γ": 3,
    "Γ": 3,
    "δ": 4,
    "Δ": 4,
    "ε": 5,
    "Ε": 5,
    "ϛ": 6,
    "Ϛ": 6,
    "ς": 6,
    "σ": 6,
    "Σ": 6,
}

HOMEROMANTEION_ATHENA_ACROSTIC = "ΑΘΗΝΑ"

# P.Oxy. LVI 3831 开篇五句荷马集句阿波罗祈祷文（Homeric Cento Prayer to Phoebus Apollo）
# 英译严格采自 Samuel Butler 1898 Iliad / 1900 Odyssey 公有领域原典。
HOMEROMANTEION_APOLLO_PRAYER: list[dict[str, str]] = [
    {
        "line_key": "a",
        "epic_locus": "Il. 16.514",
        "greek_hexameter": "κλῦθι ἄναξ ὅς που Λυκίης ἐν πίονι δήμῳ",
        "english_butler_pd": "Hear me O king from your seat, may be in the rich land of Lycia,",
    },
    {
        "line_key": "b",
        "epic_locus": "Il. 16.515",
        "greek_hexameter": "εἲς ἢ ἐνὶ Τροίῃ· δύνασαι δὲ σὺ πάντοσ’ ἀκούειν",
        "english_butler_pd": "or may be in Troy, for in all places you can hear the prayer",
    },
    {
        "line_key": "c",
        "epic_locus": "Il. 16.516",
        "greek_hexameter": "ἀνέρι κηδομένῳ, ὡς νῦν ἐμὲ κῆδος ἱκάνει·",
        "english_butler_pd": "of one who is in distress, as I now am.",
    },
    {
        "line_key": "d",
        "epic_locus": "Od. 1.174",
        "greek_hexameter": "καί μοι τοῦτ’ ἀγόρευσον ἐτήτυμον, ὄφρ’ ἐὺ εἰδῶ,",
        "english_butler_pd": "Moreover tell me truly, that I may be assured,",
    },
    {
        "line_key": "e",
        "epic_locus": "Od. 18.113*",
        "greek_hexameter": "ὅττι μάλιστ’ ἐθέλω καί μοι φίλον ἔπλετο θυμῷ.",
        "english_butler_pd": "may Jove and the other gods grant you your heart’s desire.",
    },
]

# PGM VII.155-167 (P.Lond. I 121 col. V; Kenyon 1893 p. 89) 三十日问卜吉凶时刻表（Hemerologion）
PGM_VII_155_167_HEMEROLOGION: dict[int, dict[str, Any]] = {
    1:  {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    2:  {"greek_rubric": "μεσημβρίας", "window": "midday", "permitted": ("midday",)},
    3:  {"greek_rubric": "μὴ χρῶ", "window": "forbidden", "permitted": ()},
    4:  {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    5:  {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    6:  {"greek_rubric": "μὴ χρῶ", "window": "forbidden", "permitted": ()},
    7:  {"greek_rubric": "μεσημβρίας", "window": "midday", "permitted": ("midday",)},
    8:  {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    9:  {"greek_rubric": "μὴ χρῶ", "window": "forbidden", "permitted": ()},
    10: {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    11: {"greek_rubric": "δείλης", "window": "afternoon_evening", "permitted": ("afternoon_evening",)},
    12: {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    13: {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    14: {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    15: {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    16: {"greek_rubric": "μὴ χρῶ", "window": "forbidden", "permitted": ()},
    17: {"greek_rubric": "μὴ χρῶ", "window": "forbidden", "permitted": ()},
    18: {"greek_rubric": "ἕωθεν καὶ δείλης", "window": "morning_and_afternoon", "permitted": ("morning", "afternoon_evening")},
    19: {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    20: {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    21: {"greek_rubric": "δείλης", "window": "afternoon_evening", "permitted": ("afternoon_evening",)},
    22: {"greek_rubric": "δείλης", "window": "afternoon_evening", "permitted": ("afternoon_evening",)},
    23: {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    24: {"greek_rubric": "ἕωθεν", "window": "morning", "permitted": ("morning",)},
    25: {"greek_rubric": "μὴ χρῶ", "window": "forbidden", "permitted": ()},
    26: {"greek_rubric": "δείλης", "window": "afternoon_evening", "permitted": ("afternoon_evening",)},
    27: {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    28: {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    29: {"greek_rubric": "δι’ ὅλης ἡμέρας", "window": "all_day", "permitted": ("morning", "midday", "afternoon_evening")},
    30: {"greek_rubric": "δείλης", "window": "afternoon_evening", "permitted": ("afternoon_evening",)},
}

_WINDOW_NOTES_EN: dict[str, str] = {
    "morning": "Consult solely at dawn or morning (ἕωθεν).",
    "midday": "Consult solely at solar noon or midday (μεσημβρίας).",
    "afternoon_evening": "Consult solely in late afternoon or evening (δείλης).",
    "morning_and_afternoon": "Consult in the morning or late afternoon, avoiding midday (ἕωθεν καὶ δείλης).",
    "all_day": "Auspicious throughout the entire day (δι’ ὅλης ἡμέρας).",
    "forbidden": "Prohibited day: do not cast the Homeric dice (μὴ χρῶ).",
}

_WINDOW_NOTES_ZH: dict[str, str] = {
    "morning": "唯宜平旦清晨问卜（ἕωθεν）。",
    "midday": "唯宜正午日中之时问卜（μεσημβρίας）。",
    "afternoon_evening": "唯宜申酉日晡傍晚问卜（δείλης）。",
    "morning_and_afternoon": "清晨与日晡皆可问卜，忌正午（ἕωθεν καὶ δείλης）。",
    "all_day": "全日皆吉，随时可投骰求示（δι’ ὅλης ἡμέρας）。",
    "forbidden": "禁忌之日：原典明示切勿用卜（μὴ χρῶ）。",
}


def _escape_like(raw: str) -> str:
    return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def validate_die(val: int, name: str = "die") -> int:
    if isinstance(val, bool) or not isinstance(val, int) or not (1 <= val <= 6):
        raise ValueError(f"{name} must be an integer in 1..6, got {val!r}")
    return val


def throw_to_index(d1: int, d2: int, d3: int) -> int:
    """Map ordered 3-dice cast (d1, d2, d3) in (1,1,1)..(6,6,6) to canonical index 1..216."""
    validate_die(d1, "die_1")
    validate_die(d2, "die_2")
    validate_die(d3, "die_3")
    return (d1 - 1) * 36 + (d2 - 1) * 6 + d3


def index_to_throw(throw_index: int) -> tuple[int, int, int]:
    """Map canonical throw_index 1..216 back to ordered (die_1, die_2, die_3)."""
    if isinstance(throw_index, bool) or not isinstance(throw_index, int) or not (1 <= throw_index <= 216):
        raise ValueError(f"throw_index must be an integer in 1..216, got {throw_index!r}")
    z = throw_index - 1
    d1 = (z // 36) + 1
    d2 = ((z % 36) // 6) + 1
    d3 = (z % 6) + 1
    return (d1, d2, d3)


def format_greek_dice_label(d1: int, d2: int, d3: int) -> str:
    """Format (d1, d2, d3) into Milesian Greek dice numerals ααα..ϛϛϛ."""
    validate_die(d1, "die_1")
    validate_die(d2, "die_2")
    validate_die(d3, "die_3")
    return f"{GREEK_DICE_DIGITS[d1]}{GREEK_DICE_DIGITS[d2]}{GREEK_DICE_DIGITS[d3]}"


def parse_greek_dice_label(label: str) -> tuple[int, int, int]:
    if not isinstance(label, str):
        raise ValueError(f"Invalid Milesian 3-dice label: {label!r}")
    clean = label.strip()
    if len(clean) != 3 or any(ch not in GREEK_DIGIT_TO_INT for ch in clean):
        raise ValueError(f"Invalid Milesian 3-dice label: {label!r}")
    return (GREEK_DIGIT_TO_INT[clean[0]], GREEK_DIGIT_TO_INT[clean[1]], GREEK_DIGIT_TO_INT[clean[2]])


def derive_dice_from_seed(seed: str) -> tuple[int, int, int]:
    """Deterministically map a string seed to an unbiased 3-dice throw (1..6, 1..6, 1..6) via SHA-256."""
    if not isinstance(seed, str) or not seed.strip():
        raise ValueError("seed must be a non-empty string")
    limit = 216 * 1193046
    counter = 0
    while True:
        digest = hashlib.sha256(f"homeromanteion:v5.2.0:{seed}:{counter}".encode("utf-8")).digest()
        val = int.from_bytes(digest[:4], "big")
        if val < limit:
            return index_to_throw((val % 216) + 1)
        counter += 1


def _first_greek_base_upper(text: str) -> str:
    for ch in text:
        nfd = unicodedata.normalize("NFD", ch)
        base = nfd[0].upper()
        if "\u0391" <= base <= "\u03a9":
            return base
    return ""


def extract_acrostic_first_five(rows: list[dict[str, Any]]) -> str:
    """Extract the 5-letter acrostic from throws 1..5 (ααα..ααε), verifying ΑΘΗΝΑ."""
    by_idx = {int(r["throw_index"]): r for r in rows}
    letters = [_first_greek_base_upper(by_idx[i]["greek_hexameter"]) for i in range(1, 6)]
    return "".join(letters)


def evaluate_hemerologion(
    day_of_month: int | None = None,
    time_of_day: str | None = None,
) -> dict[str, Any]:
    """Evaluate consultation timing against PGM VII.155-167 (30-day Hemerologion)."""
    if day_of_month is None:
        if time_of_day is not None and time_of_day not in ("morning", "midday", "afternoon_evening"):
            raise ValueError(f"time_of_day must be one of 'morning', 'midday', 'afternoon_evening', got {time_of_day!r}")
        return {
            "checked": False,
            "day_of_month": None,
            "time_of_day": time_of_day,
            "greek_rubric": None,
            "auspicious_window": "unspecified",
            "permitted_times": ["morning", "midday", "afternoon_evening"],
            "is_permitted": True,
            "ruling_en": "No lunar or month day specified; consult PGM VII.155-167 (days 1..30) for ritual hour gating.",
            "ruling_zh": "未指定月内日序；若按原典择时，可传入 1..30 日序核验 PGM VII.155-167 吉凶时刻。",
            "locator": "PGM VII.155-167 (P.Lond. I 121 col. V; Kenyon 1893 p. 89)",
        }
    if isinstance(day_of_month, bool) or not isinstance(day_of_month, int) or not (1 <= day_of_month <= 30):
        raise ValueError(f"day_of_month must be an integer in 1..30, got {day_of_month!r}")
    if time_of_day is not None and time_of_day not in ("morning", "midday", "afternoon_evening"):
        raise ValueError(f"time_of_day must be one of 'morning', 'midday', 'afternoon_evening', got {time_of_day!r}")

    entry = PGM_VII_155_167_HEMEROLOGION[day_of_month]
    permitted: tuple[str, ...] = entry["permitted"]
    window: str = entry["window"]
    if window == "forbidden":
        is_ok = False
    elif time_of_day is None:
        is_ok = True
    else:
        is_ok = time_of_day in permitted

    return {
        "checked": True,
        "day_of_month": day_of_month,
        "time_of_day": time_of_day,
        "greek_rubric": entry["greek_rubric"],
        "auspicious_window": window,
        "permitted_times": list(permitted),
        "is_permitted": is_ok,
        "ruling_en": _WINDOW_NOTES_EN[window],
        "ruling_zh": _WINDOW_NOTES_ZH[window],
        "locator": "PGM VII.155-167 (P.Lond. I 121 col. V; Kenyon 1893 p. 89)",
    }


def search_homeromanteion(
    sqlite_path: Path | str | None = None,
    *,
    search_query: str | None = None,
    epic_filter: EpicFilter | None = None,
    limit: int = 20,
    day_of_month: int | None = None,
    time_of_day: str | None = None,
) -> dict[str, Any]:
    """Read-only search and epic/lacuna filter across the 216-throw Homeromanteion corpus."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 216):
        raise ValueError(f"limit must be an integer in 1..216, got {limit!r}")
    if epic_filter is not None and epic_filter not in ("Iliad", "Odyssey", "papyrus_lacuna"):
        raise ValueError(f"epic_filter must be 'Iliad', 'Odyssey', or 'papyrus_lacuna', got {epic_filter!r}")
    if search_query is not None and not isinstance(search_query, str):
        raise ValueError("search_query must be a string or None")
    if search_query is not None and not search_query.strip() and epic_filter is None:
        raise ValueError("search_query cannot be empty or whitespace-only when epic_filter is omitted")

    cal = evaluate_hemerologion(day_of_month=day_of_month, time_of_day=time_of_day)
    db_path = Path(sqlite_path) if sqlite_path is not None else resolve_canon_db_path()
    if not db_path.exists():
        raise FileNotFoundError(f"Read-only canon database not found at {db_path}")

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
        q_clean = search_query.strip()
        esc = f"%{_escape_like(q_clean)}%"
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
    params.append(limit)

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    items = [
        {
            "throw_index": r[0],
            "dice": [r[1], r[2], r[3]],
            "greek_dice_label": r[4],
            "attestation_status": r[5],
            "papyrus_witness_note": r[6],
            "epic_source": r[7],
            "epic_book": r[8],
            "epic_line": r[9],
            "epic_locus": r[10],
            "greek_hexameter": r[11],
            "english_butler_pd": r[12],
            "oracular_gist_en": r[13],
            "oracular_gist_zh": r[14],
            "witness_id": r[15],
            "locator": r[16],
        }
        for r in rows
    ]
    return {
        "tradition_id": "pgm_ancient_papyri",
        "oracle_system": "Homeromanteion (PGM VII.1-148 / P.Lond. I 121 + P.Oxy. LVI 3831 + P.Bon. 3)",
        "casting_method": "corpus_search",
        "search_query": search_query,
        "epic_filter": epic_filter,
        "limit": limit,
        "count": len(items),
        "throws": items,
        "calendar_ruling": cal,
        "apollo_opening_prayer": HOMEROMANTEION_APOLLO_PRAYER,
        "athena_acrostic": HOMEROMANTEION_ATHENA_ACROSTIC,
        "copyright_compliance": "P.Lond. I 121 / P.Oxy. LVI 3831 / P.Bon. 3 + Monro-Allen OCT (tlg0012) + Samuel Butler (1898/1900 PD)",
    }


def consult_homeromanteion(
    sqlite_path: Path | str | None = None,
    *,
    dice: tuple[int, int, int] | list[int] | None = None,
    seed: str | None = None,
    day_of_month: int | None = None,
    time_of_day: str | None = None,
    question: str = "",
    search_query: str | None = None,
    epic_filter: EpicFilter | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Execute a read-only consultation or corpus search of the 216-throw Homeromanteion table."""
    if search_query is not None or epic_filter is not None:
        if dice is not None or seed is not None:
            raise ValueError(
                "search_query / epic_filter cannot be combined with dice or seed; use either consultation mode or search mode."
            )
        return search_homeromanteion(
            sqlite_path,
            search_query=search_query,
            epic_filter=epic_filter,
            limit=limit,
            day_of_month=day_of_month,
            time_of_day=time_of_day,
        )

    if dice is not None:
        if not isinstance(dice, (list, tuple)) or len(dice) != 3:
            raise ValueError(f"dice must contain exactly 3 integers in 1..6, got {dice!r}")
        d1, d2, d3 = validate_die(dice[0], "die_1"), validate_die(dice[1], "die_2"), validate_die(dice[2], "die_3")
        casting_method = "explicit_dice"
        seed_used = None
    elif seed is not None and seed.strip():
        d1, d2, d3 = derive_dice_from_seed(seed.strip())
        casting_method = "deterministic_sha256_seed"
        seed_used = seed.strip()
    elif question and question.strip():
        seed_used = f"question:{question.strip()}"
        d1, d2, d3 = derive_dice_from_seed(seed_used)
        casting_method = "deterministic_question_hash"
    else:
        raise ValueError("Provide either explicit dice=[d1, d2, d3] (1..6), a non-empty deterministic seed/question, or search_query/epic_filter.")

    t_idx = throw_to_index(d1, d2, d3)
    cal = evaluate_hemerologion(day_of_month=day_of_month, time_of_day=time_of_day)

    db_path = Path(sqlite_path) if sqlite_path is not None else resolve_canon_db_path()
    if not db_path.exists():
        raise FileNotFoundError(f"Read-only canon database not found at {db_path}")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            """
            SELECT throw_index, tradition_id, die_1, die_2, die_3, greek_dice_label,
                   attestation_status, papyrus_witness_note, epic_source, epic_book,
                   epic_line, epic_locus, greek_hexameter, english_butler_pd,
                   oracular_gist_en, oracular_gist_zh, witness_id, locator
            FROM pgm_homeromanteion_216
            WHERE die_1 = ? AND die_2 = ? AND die_3 = ?
            """,
            (d1, d2, d3),
        ).fetchone()
        if row is None:
            raise LookupError(f"Homeromanteion throw ({d1}, {d2}, {d3}) missing from pgm_homeromanteion_216")
        rec = dict(row)
        w_row = conn.execute(
            "SELECT work_title, license, url FROM witnesses WHERE witness_id = ?",
            (rec["witness_id"],),
        ).fetchone()
    finally:
        conn.close()

    assert rec["throw_index"] == t_idx
    return {
        "tradition_id": "pgm_ancient_papyri",
        "oracle_system": "Homeromanteion (PGM VII.1-148 / P.Lond. I 121 + P.Oxy. LVI 3831 + P.Bon. 3)",
        "casting_method": casting_method,
        "seed_used": seed_used,
        "question": question,
        "dice": [d1, d2, d3],
        "throw_index": rec["throw_index"],
        "greek_dice_label": rec["greek_dice_label"],
        "attestation_status": rec["attestation_status"],
        "papyrus_witness_note": rec["papyrus_witness_note"],
        "epic_source": rec["epic_source"],
        "epic_book": rec["epic_book"],
        "epic_line": rec["epic_line"],
        "epic_locus": rec["epic_locus"],
        "greek_hexameter": rec["greek_hexameter"],
        "english_butler_pd": rec["english_butler_pd"],
        "oracular_gist_en": rec["oracular_gist_en"],
        "oracular_gist_zh": rec["oracular_gist_zh"],
        "calendar_ruling": cal,
        "apollo_opening_prayer": HOMEROMANTEION_APOLLO_PRAYER,
        "athena_acrostic": HOMEROMANTEION_ATHENA_ACROSTIC,
        "provenance": {
            "witness_id": rec["witness_id"],
            "locator": rec["locator"],
            "work_title": w_row["work_title"] if w_row else "",
            "license": w_row["license"] if w_row else "",
            "source_url": w_row["url"] if w_row else "",
            "translation_witness_id": "butler_1898_1900_homer_pd",
            "greek_edition_witness_id": "first1kgreek_homer_tlg0012",
        },
    }


def run_self_test(sqlite_path: Path | None = None) -> None:
    """Pure algorithmic self-test (works offline in isolated Wheel without canon.sqlite); verifies DB 216 rows when present."""
    if not os.getenv("HERMETIC_CANON_DB", "").strip():
        resolved_default = resolve_canon_db_path()
        assert "site-packages" not in resolved_default.parts, (
            f"Default SQLite path must never point inside site-packages: {resolved_default}"
        )

    seen = set()
    for idx in range(1, 217):
        d1, d2, d3 = index_to_throw(idx)
        assert throw_to_index(d1, d2, d3) == idx
        lbl = format_greek_dice_label(d1, d2, d3)
        assert parse_greek_dice_label(lbl) == (d1, d2, d3)
        seen.add((d1, d2, d3))
    assert len(seen) == 216
    assert format_greek_dice_label(1, 1, 1) == "ααα"
    assert format_greek_dice_label(6, 6, 6) == "ϛϛϛ"

    assert len(PGM_VII_155_167_HEMEROLOGION) == 30
    forbidden_days = {d for d, info in PGM_VII_155_167_HEMEROLOGION.items() if info["window"] == "forbidden"}
    assert forbidden_days == {3, 6, 9, 16, 17, 25}
    assert evaluate_hemerologion(3, "morning")["is_permitted"] is False
    assert evaluate_hemerologion(1, "morning")["is_permitted"] is True
    assert evaluate_hemerologion(1, "midday")["is_permitted"] is False
    assert evaluate_hemerologion(8, "midday")["is_permitted"] is True
    assert evaluate_hemerologion(18, "afternoon_evening")["is_permitted"] is True
    assert derive_dice_from_seed("apollo-delphi-42") == derive_dice_from_seed("apollo-delphi-42")

    # Strict parameter guard assertions (bool/out-of-range rejection)
    for bad_fn, bad_arg in (
        (validate_die, True),
        (validate_die, 0),
        (validate_die, 7),
        (index_to_throw, 0),
        (index_to_throw, 217),
        (index_to_throw, False),
        (evaluate_hemerologion, 0),
        (evaluate_hemerologion, 31),
        (derive_dice_from_seed, "   "),
    ):
        try:
            bad_fn(bad_arg)  # type: ignore[arg-type]
        except ValueError:
            pass
        else:
            raise AssertionError(f"Expected ValueError from {bad_fn.__name__}({bad_arg!r})")

    json_p = ROOT / "traditions" / "pgm_ancient_papyri" / "homeromanteion_216.json"
    if (ROOT / "pyproject.toml").is_file() and json_p.is_file():
        rows = json.loads(json_p.read_text(encoding="utf-8"))
        assert len(rows) == 216
        assert extract_acrostic_first_five(rows) == HOMEROMANTEION_ATHENA_ACROSTIC

    target_db = Path(sqlite_path) if sqlite_path is not None else resolve_canon_db_path()
    db_mode = "offline-algorithmic"
    if target_db.is_file():
        conn = sqlite3.connect(f"file:{target_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            has_tbl = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pgm_homeromanteion_216'"
            ).fetchone()
            db_rows = (
                [dict(r) for r in conn.execute("SELECT throw_index, greek_hexameter FROM pgm_homeromanteion_216 ORDER BY throw_index ASC").fetchall()]
                if has_tbl
                else []
            )
        finally:
            conn.close()
        if has_tbl:
            assert len(db_rows) == 216
            assert extract_acrostic_first_five(db_rows) == HOMEROMANTEION_ATHENA_ACROSTIC
            res = consult_homeromanteion(target_db, dice=(1, 1, 2), day_of_month=1, time_of_day="morning")
            assert res["greek_dice_label"] == "ααβ"
            assert res["calendar_ruling"]["is_permitted"] is True
            s_res = search_homeromanteion(target_db, search_query="defend", limit=5)
            assert s_res["count"] >= 1
            db_mode = "algorithmic+sqlite-216"

    print(f"[PASS] homeromanteion --self-test ({db_mode}: 216 throws, 30-day Hemerologion, ΑΘΗΝΑ acrostic, SHA-256 seed)")


_run_self_test = run_self_test


def main() -> None:
    parser = argparse.ArgumentParser(description="Homeromanteion 216-throw oracle & 30-day Hemerologion engine (v6.0.0).")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sqlite", type=Path, default=None)
    parser.add_argument("--dice", nargs=3, type=int, metavar=("D1", "D2", "D3"))
    parser.add_argument("--seed", type=str, default=None)
    parser.add_argument("--search", type=str, default=None)
    parser.add_argument("--epic-filter", choices=["Iliad", "Odyssey", "papyrus_lacuna"], default=None)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--day", type=int, default=None)
    parser.add_argument("--time", choices=["morning", "midday", "afternoon_evening"], default=None)
    args = parser.parse_args()
    if args.self_test:
        run_self_test(sqlite_path=args.sqlite)
        return
    if args.search is not None or args.epic_filter is not None:
        out = consult_homeromanteion(
            args.sqlite,
            dice=tuple(args.dice) if args.dice else None,  # type: ignore[arg-type]
            seed=args.seed,
            search_query=args.search,
            epic_filter=args.epic_filter,
            limit=args.limit,
            day_of_month=args.day,
            time_of_day=args.time,
        )
    else:
        out = consult_homeromanteion(
            args.sqlite,
            dice=tuple(args.dice) if args.dice else None,  # type: ignore[arg-type]
            seed=args.seed or ("cli-default" if not args.dice else None),
            day_of_month=args.day,
            time_of_day=args.time,
        )
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[HOMEROMANTEION ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
