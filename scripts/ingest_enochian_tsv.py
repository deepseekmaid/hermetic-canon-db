"""将人工核校后的 4 份 13x12 瞭望塔 TSV 文本导入 traditions/dee_enochian_1580s/great_table.json。"""
import argparse, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GREAT_TABLE_PATH = ROOT / "traditions" / "dee_enochian_1580s" / "great_table.json"

def read_tower_tsv(path: Path):
    rows = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"): continue
        cells = [c.strip().upper() for c in line.replace(",", "\t").split()]
        if len(cells) != 12: raise ValueError(f"{path} 行宽必须为 12 列，实为 {len(cells)}")
        rows.append(cells)
    if len(rows) != 13: raise ValueError(f"{path} 行数必须为 13 行，实为 {len(rows)}")
    return rows

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--tsv-dir", type=Path, required=True); parser.add_argument("--mark-verified", action="store_true"); args = parser.parse_args()
    gt = json.loads(GREAT_TABLE_PATH.read_text(encoding="utf-8"))
    for elem in ("air", "water", "earth", "fire"): gt["watchtowers_1584"][elem]["grid"] = read_tower_tsv(args.tsv_dir / f"{elem}.tsv")
    if args.mark_verified: gt["data_status"] = "verified_canon"
    GREAT_TABLE_PATH.write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main()
