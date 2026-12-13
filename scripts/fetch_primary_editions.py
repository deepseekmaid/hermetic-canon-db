"""本地联网辅助拉取公开域历史原典参考页（v3.8.2 / 0.10.2，供人工或本地 Coding Agent 核校入库，绝不凭记忆编造）。"""
import argparse, hashlib, json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "upstream_cache" / "primary_editions"
PUBLIC_DOMAIN_URLS = {
    # 注：mathers_1889_ksol.html 仅用于拉取校勘文本参考；
    # 所罗门护符图版基准严格以 upstream_cache/primary_editions/mathers_1889_plates/manifest_sha256.json 为准。
    "mathers_1889_ksol.html": "https://www.esotericarchives.com/solomon/ksol.htm",
    "agrippa_1651_book2_part1.html": "https://www.esotericarchives.com/agrippa/agrippa2.htm",
    "agrippa_1651_book2_part2.html": "https://www.esotericarchives.com/agrippa/agripp2b.htm",
    "agrippa_1651_book2_mansions.html": "https://www.esotericarchives.com/agrippa/agripp2d.htm",
    "agrippa_1651_book3_part3.html": "https://www.esotericarchives.com/agrippa/agripp3c.htm",
    "enochian_91_governors.html": "http://www.kondor.de/enoch/regenten_e.html",
    "kondor_tables.html": "http://www.kondor.de/enoch/tables.html",
    "picatrix_pingree_1986_warburg.pdf": "https://resources.warburg.sas.ac.uk/pdf/fbh295b2205454.pdf",
    "picatrix_pingree_djvu.txt": "https://archive.org/download/74248442SepherRezialHemelachTheBookOfTheAngelRezial/Grimoires/Picatrix/picatrix_pingree_djvu.txt",
    # Wave 2: Old Norse / Runic primary editions (Dickins 1915 + Rundata 2014 ODbL-1.0)
    "dickins_1915_runic_poems.txt": "https://archive.org/download/runicheroicpoems00dickuoft/runicheroicpoems00dickuoft_djvu.txt",
    "rundata_srd2014.zip": "https://www.nordiska.uu.se/digitalAssets/592/c_592172-l_1-k_srd2014.zip",
    # Wave 3: Enochian De Heptarchia Mystica (Sloane MS 3191 / Ashmole 1790) & 48 Claves Angelicae
    "enochian_wave3/hm_sloane3191.htm": "https://www.esotericarchives.com/dee/hm.htm",
    "enochian_wave3/hm_ashmole1790.htm": "https://www.esotericarchives.com/dee/hm1790.htm",
    "enochian_wave3/holytab.htm": "https://www.esotericarchives.com/dee/holytab.htm",
    "enochian_wave3/pr_calls_sacred_texts.html": "https://sacred-texts.com/book/an-essay-on-the-pronunciation-of-enochian/pr-calls",
    "enochian_wave3/laycock_enochian_dict.pdf": "https://dn721901.ca.archive.org/0/items/jesuits-vatican-templar-Rosicrucian/The%20Complete%20Enochian%20Dictionay%20%28%20PDFDrive%20%29.pdf",
}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for fname, url in PUBLIC_DOMAIN_URLS.items():
        dest = args.out_dir / fname
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hermetic-canon-db/0.10.2"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read()
            dest.write_bytes(raw)
            manifest[fname] = {"url": url, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            print(f"[OK] {fname} ({len(raw):,} B) <- {url}")
        except Exception as exc:
            manifest[fname] = {"url": url, "error": str(exc)}
            print(f"[WARN] 无法拉取 {url}: {exc}", file=sys.stderr)
    (args.out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main()
