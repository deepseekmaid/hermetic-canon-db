#!/usr/bin/env python3
"""
从真实上游 CCS-ZCU/EMLAP_ETL (emlap_metadata.csv, Zenodo 14765294, CC-BY-SA-4.0)
提取 100 部近代早期拉丁炼金印本目录至 traditions/renaissance_alchemy/emlap_catalog_100.json。
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT / "upstream_cache" / "emlap_catalog" / "emlap_metadata.csv"
DEFAULT_OUT = ROOT / "traditions" / "renaissance_alchemy" / "emlap_catalog_100.json"


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest EMLAP 100 Early Modern Latin Alchemical Prints catalog.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if not args.csv.is_file():
        raise FileNotFoundError(f"Missing {args.csv}. Run scripts/fetch_upstream_corpora.py --corpora emlap_catalog first.")

    rows: list[dict] = []
    with args.csv.open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f, delimiter=";")
        for r in reader:
            emlap_no = (r.get("no.") or "").strip()
            year_raw = (r.get("date_publication") or "").strip()
            if not emlap_no or not year_raw.isdigit():
                continue
            pub_year = int(year_raw)
            if not (1450 <= pub_year <= 1800):
                continue
            title_short = (r.get("title_short") or r.get("working_title") or "").strip()
            title_full = (r.get("title_full") or title_short).strip()
            author = (r.get("author_name") or "Anonymous").strip() or "Anonymous"
            place = (r.get("place_publication") or "").strip()
            genre = (r.get("genre") or "").strip()
            url = (r.get("link") or "").strip()
            rows.append(
                {
                    "emlap_id": f"EMLAP-{emlap_no}",
                    "title_short": title_short,
                    "title_full": title_full,
                    "author": author,
                    "publication_year": pub_year,
                    "publication_place": place,
                    "genre": genre,
                    "source_url": url,
                    "witness_id": "emlap_zcu_100_prints",
                }
            )

    if len(rows) < 80:
        raise RuntimeError(f"Expected >= 80 EMLAP records, got {len(rows)}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[PASS] Wrote {len(rows)} real EMLAP prints -> {args.out}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[EMLAP INGEST FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
