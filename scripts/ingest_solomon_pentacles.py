"""批量合入经 Mathers 1889 核校的所罗门护符 JSON 并执行 9 类几何原语 Schema 强校验。"""
import argparse, json, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
PENTACLES_PATH = ROOT / "traditions" / "solomon_clavicula_1889" / "pentacles.json"
SCHEMA_PATH = ROOT / "schema" / "solomon_pentacle.schema.json"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pentacles-json", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=PENTACLES_PATH)
    args = parser.parse_args()
    existing = {p["entity_id"]: p for p in json.loads(PENTACLES_PATH.read_text(encoding="utf-8"))} if PENTACLES_PATH.exists() else {}
    incoming = json.loads(args.pentacles_json.read_text(encoding="utf-8"))
    if not isinstance(incoming, list): raise ValueError("pentacles-json 顶层必须为 JSON 数组")
    for item in incoming: existing[item["entity_id"]] = item
    ordered = sorted(existing.values(), key=lambda x: x["mathers_figure"])
    errors = sorted(Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(ordered), key=lambda e: list(e.path))
    if errors: raise ValueError("Schema 校验失败:\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errors[:10]))
    args.out.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print(f"[PASS] 已合并并校验 {len(ordered)}/44 枚所罗门护符")

if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"[SOLOMON INGEST FAILED] {exc}", file=sys.stderr); sys.exit(1)
