"""导入经文献核校的《Picatrix》拉丁抄本（Krakow MS BJ 793）28 月宿逐宿护符图像志、熏香与对应物。"""
import argparse, json, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
MANSIONS_PATH = ROOT / "traditions" / "picatrix_latin_ms" / "lunar_mansions.json"
SCHEMA_PATH = ROOT / "schema" / "lunar_mansion.schema.json"

def merge_picatrix_details(mansions: list[dict], details_entries: list[dict]) -> list[dict]:
    by_idx = {m["mansion_index"]: m for m in mansions}
    for entry in details_entries:
        idx = int(entry["mansion_index"])
        if idx not in by_idx: raise ValueError(f"非法的 mansion_index: {idx}")
        target = by_idx[idx]
        for k in ("manuscript_folio", "talismanic_image", "suffumigation", "correspondences", "locator", "variants"):
            if entry.get(k): target[k] = entry[k]
    return [by_idx[i] for i in range(1, 29)]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--details-json", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=MANSIONS_PATH)
    args = parser.parse_args()
    merged = merge_picatrix_details(json.loads(MANSIONS_PATH.read_text(encoding="utf-8")), json.loads(args.details_json.read_text(encoding="utf-8")))
    errors = sorted(Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(merged), key=lambda e: list(e.path))
    if errors: raise ValueError("Schema 校验失败:\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errors[:10]))
    args.out.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    enriched = sum(1 for m in merged if m.get("talismanic_image") and m.get("suffumigation") and m.get("correspondences"))
    print(f"[PASS] 已合并并校验 {len(merged)} 宿（其中 {enriched}/28 宿已完备图像志/熏香/对应物）")

if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"[PICATRIX INGEST FAILED] {exc}", file=sys.stderr); sys.exit(1)
