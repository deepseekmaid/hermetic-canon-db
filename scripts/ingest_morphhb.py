"""解析 openscriptures/morphhb 的 OSIS XML 文件，支持指定书卷或 --all-books 全量 39 卷入库。"""
import argparse, json, re, xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "traditions" / "solomon_clavicula_1889" / "hebrew_verses_wlc.jsonl"
HEBREW_CONSONANTS_RE = re.compile(r"[^\u05D0-\u05EA\s]")
SMOKE_SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<osis xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace"><osisText osisIDWork="WLC" xml:lang="he">
<div type="book" osisID="Ps"><chapter osisID="Ps.72"><verse osisID="Ps.72.8">
<w>וְ/יֵרְדְּ</w><w>מִ/יָּ֣ם</w><w>עַד</w><seg type="x-maqqef">־</seg><w>יָ֑ם</w><w>וּ֝/מִ/נָּהָ֗ר</w><w>עַד</w><seg type="x-maqqef">־</seg><w>אַפְסֵי</w><seg type="x-maqqef">־</seg><w>אָֽרֶץ</w><seg type="x-sof-pasuq">׃</seg>
</verse></chapter></div></osisText></osis>"""

def local_tag(tag: str) -> str: return tag.rsplit("}", 1)[-1] if "}" in tag else tag

def extract_verse_texts(verse_elem: ET.Element) -> tuple[str, str]:
    pointed_tokens, consonant_tokens = [], []
    for child in verse_elem:
        tag, raw_text = local_tag(child.tag), "".join(child.itertext()).replace("/", "").strip()
        if not raw_text: continue
        if tag == "w":
            pointed_tokens.append(raw_text)
            cons = HEBREW_CONSONANTS_RE.sub("", raw_text).strip()
            if cons: consonant_tokens.append(cons)
        elif tag == "seg":
            st = child.attrib.get("type", "")
            if st == "x-maqqef" and pointed_tokens: pointed_tokens[-1] += "־"
            elif st == "x-sof-pasuq" and pointed_tokens: pointed_tokens[-1] += "׃"
    return re.sub(r"־\s+", "־", " ".join(pointed_tokens)).strip(), " ".join(consonant_tokens).strip()

def parse_osis_root(root_elem: ET.Element) -> list[dict]:
    records = []
    for elem in root_elem.iter():
        if local_tag(elem.tag) != "verse": continue
        parts = elem.attrib.get("osisID", "").split(".")
        if len(parts) != 3: continue
        try: chap_i, verse_i = int(parts[1]), int(parts[2])
        except ValueError: continue
        pointed, consonantal = extract_verse_texts(elem)
        if consonantal:
            records.append({"osis_id": ".".join(parts), "tradition_id": "solomon_clavicula_1889", "book": parts[0], "chapter": chap_i, "verse": verse_i, "pointed_hebrew": pointed, "consonantal_hebrew": consonantal, "witness_id": "openscriptures_morphhb_wlc"})
    return records

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--morphhb-dir", type=Path)
    parser.add_argument("--books", nargs="+", default=["Ps", "Gen", "Exod", "Deut", "Isa", "Ezek", "Dan", "Song"])
    parser.add_argument("--all-books", action="store_true")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    records = []
    if args.smoke_test:
        records = parse_osis_root(ET.fromstring(SMOKE_SAMPLE_XML))
    else:
        if not args.morphhb_dir or not args.morphhb_dir.exists(): raise SystemExit("请指定 --morphhb-dir 或 --smoke-test")
        xml_files = sorted(args.morphhb_dir.glob("*.xml")) if args.all_books else [args.morphhb_dir / f"{b}.xml" for b in args.books]
        for xml_file in xml_files:
            if not xml_file.exists(): raise FileNotFoundError(f"未找到经卷文件：{xml_file}")
            records.extend(parse_osis_root(ET.parse(xml_file).getroot()))
    dedup = list({r["osis_id"]: r for r in records}.values())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="\n") as f:
        for rec in dedup: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"已写入 {len(dedup)} 条希伯来经文至 {args.out}")

if __name__ == "__main__":
    main()
