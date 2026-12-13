"""解析 stscoundrel/old-icelandic-zoega JSON 词典（支持目录自动发现无标记 JSON 与 HTML 清洗）。"""
import argparse, html, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "traditions" / "old_norse_runic" / "zoega_lexicon.jsonl"
POS_RE = re.compile(r"^\s*(m\.|f\.|n\.|v\.|adj\.|adv\.|prep\.|pron\.|conj\.)")
HTML_TAG_RE = re.compile(r"<[^>]+>")
SMOKE_SAMPLE_ZOEGA = [
    {"word": "vernd", "definitions": ["f. protection, defence."]},
    {"word": "sigra", "definitions": ["v. (að) to overcome, conquer, vanquish."]},
    {"word": "auja", "definitions": ["n. good luck, protection (Proto-Norse runic formula cognate)."]},
    {"word": "vísdómr", "definitions": ["m. wisdom."]},
    {"word": "friðr", "definitions": ["m. (-ar, pl. -ir) peace, personal security; love."]},
]

def strip_markup(text: str) -> str: return re.sub(r"\s+", " ", HTML_TAG_RE.sub("", html.unescape(str(text)))).strip()

def detect_pos(definitions: list[str]) -> str:
    if not definitions: return "unknown"
    m = POS_RE.match(definitions[0])
    mapping = {"m.": "noun_masculine", "f.": "noun_feminine", "n.": "noun_neuter", "v.": "verb", "adj.": "adjective", "adv.": "adverb", "prep.": "preposition", "pron.": "pronoun", "conj.": "conjunction"}
    return mapping.get(m.group(1), "other") if m else "other"

def normalize_entries(raw_data: list[dict]) -> list[dict]:
    records = []
    for item in raw_data:
        lemma = strip_markup(item.get("word") or item.get("headword") or "")
        if not lemma: continue
        defs = item.get("definitions")
        defs = [defs] if isinstance(defs, str) else (defs if isinstance(defs, list) else [])
        clean_defs = [strip_markup(d) for d in defs if strip_markup(d)]
        records.append({"tradition_id": "old_norse_runic", "lemma": lemma, "lemma_lower": lemma.lower(), "pos": detect_pos(clean_defs), "definitions": clean_defs, "raw_definition_text": " ; ".join(clean_defs), "witness_id": "zoega_1910_old_icelandic"})
    return records

def auto_locate_zoega_json(repo_dir: Path) -> Path:
    candidates = []
    for p in repo_dir.rglob("*.json"):
        low = str(p.relative_to(repo_dir)).lower()
        if any(skip in low for skip in ("package.json", "package-lock", "tsconfig", "node_modules", ".github", "test")): continue
        prio = 0 if any(tag in low for tag in ("no-markup", "no_markup", "nomarkup", "plain")) else 1
        candidates.append((prio, -p.stat().st_size, p))
    if not candidates: raise FileNotFoundError(f"未在 {repo_dir} 中找到 Zoëga 词典 JSON")
    candidates.sort()
    return candidates[0][2]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zoega-json", type=Path); parser.add_argument("--zoega-dir", type=Path)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT); parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    if args.smoke_test: raw = SMOKE_SAMPLE_ZOEGA
    else:
        target = args.zoega_json or (auto_locate_zoega_json(args.zoega_dir) if args.zoega_dir else None)
        if not target or not target.exists(): raise SystemExit("请指定 --zoega-json / --zoega-dir 或 --smoke-test")
        raw = json.loads(target.read_text(encoding="utf-8"))
    records = normalize_entries(raw)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="\n") as f:
        for rec in records: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"已写入 {len(records)} 条古诺尔斯词条至 {args.out}")

if __name__ == "__main__":
    main()
