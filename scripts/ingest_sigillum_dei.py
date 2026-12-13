"""导入经 Sloane MS 3188 核校的真神之印（Sigillum Dei Aemeth）完整 JSON 数据并执行 Schema 强校验。"""
import argparse, json, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "traditions" / "dee_enochian_1580s" / "sigillum_dei_aemeth.json"
SCHEMA_PATH = ROOT / "schema" / "sigillum_dei_aemeth.schema.json"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sigillum-json", type=Path, required=True)
    parser.add_argument("--mark-verified", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    args = parser.parse_args()
    data = json.loads(args.sigillum_json.read_text(encoding="utf-8"))
    if args.mark_verified: data["data_status"] = "verified_canon"
    errors = sorted(Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(data), key=lambda e: list(e.path))
    if errors: raise ValueError("Schema 校验失败:\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errors[:10]))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print(f"[PASS] 已导入并校验真神之印 (data_status={data['data_status']})")

if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"[SIGILLUM INGEST FAILED] {exc}", file=sys.stderr); sys.exit(1)
