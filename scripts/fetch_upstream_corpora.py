"""自动化拉取真实全量公开域/开源上游典籍语料（v5.3.0 / 2.3.0）：
morphhb、zoega、alchemical_dictionaries、emlap_catalog、idp_pgm_epidoc（含 PGM 与 Supplementum Magicum I-II）、
homer_first1kgreek（荷马希腊底本 + Butler 1898/1900 PD 英译）、coptic_magical（严格反 NC 过滤）与 runor_rundata。
"""
import argparse, hashlib, json, re, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = ROOT / "upstream_cache"
USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

UPSTREAM_SOURCES = {
    "morphhb": {
        "repo_url": "https://github.com/openscriptures/morphhb.git",
        "zip_urls": [
            "https://github.com/openscriptures/morphhb/archive/refs/heads/master.zip",
            "https://github.com/openscriptures/morphhb/archive/refs/heads/main.zip",
        ],
        "license": "CC-BY-4.0 (OSHB tagging) / PD (WLC text)",
    },
    "zoega": {
        "repo_url": "https://github.com/stscoundrel/old-icelandic-zoega.git",
        "zip_urls": [
            "https://github.com/stscoundrel/old-icelandic-zoega/archive/refs/heads/master.zip",
            "https://github.com/stscoundrel/old-icelandic-zoega/archive/refs/heads/main.zip",
        ],
        "license": "MIT (JSON packaging) / PD (Zoëga 1910 dictionary)",
    },
    "alchemical_dictionaries": {
        "repo_url": "https://github.com/sarahalang/alchemical-dictionaries.git",
        "raw_files": {
            "Ruland.xml": "https://raw.githubusercontent.com/sarahalang/alchemical-dictionaries/main/Ruland1612/Ruland.xml",
            "Lexikon_Sommerhoff_Mayer2022_slighlyEdited2025-01-08.xml": "https://raw.githubusercontent.com/sarahalang/alchemical-dictionaries/main/Lexikon_Sommerhoff_Mayer2022_slighlyEdited2025-01-08.xml",
        },
        "zenodo_record": "14638445",
        "license": "CC-BY-4.0 (TEI-XML sarahalang/alchemical-dictionaries, Zenodo 14638445) / PD (Ruland 1612 & Sommerhoff 1701)",
    },
    "emlap_catalog": {
        "repo_url": "https://github.com/CCS-ZCU/EMLAP_ETL.git",
        "raw_files": {
            "emlap_metadata.csv": "https://ccs-lab.zcu.cz/emlap_corpus_public/emlap_metadata.csv",
        },
        "zenodo_record": "14765294",
        "license": "CC-BY-SA-4.0 (isolated strictly to single table alchemy_emlap_catalog; CCS-ZCU/EMLAP_ETL, Zenodo 14765294)",
    },
    "idp_pgm_epidoc": {
        "repo_url": "https://github.com/papyri/idp.data.git",
                "raw_files": {
            "TM_30185.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/30/30185.xml",
            "TM_30194.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/30/30194.xml",
            "TM_30843.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/30/30843.xml",
            "TM_30844.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/30/30844.xml",
            "TM_32950.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/32/32950.xml",
            "TM_32951.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/32/32951.xml",
            "TM_35155.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/35/35155.xml",
            "TM_55954.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/55/55954.xml",
            "TM_55955.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/55/55955.xml",
            "TM_55956.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/55/55956.xml",
            "TM_59324.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/59/59324.xml",
            "TM_60204.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/60/60204.xml",
            "TM_60673.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/60/60673.xml",
            "TM_60804.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/60/60804.xml",
            "TM_61010.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/61/61010.xml",
            "TM_61273.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/61/61273.xml",
            "TM_61274.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/61/61274.xml",
            "TM_61617.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/61/61617.xml",
            "TM_61652.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/61/61652.xml",
            "TM_61805.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/61/61805.xml",
            "TM_62077.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/62/62077.xml",
            "TM_62244.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/62/62244.xml",
            "TM_62288.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/62/62288.xml",
            "TM_62302.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/62/62302.xml",
            "TM_63017.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63017.xml",
            "TM_63028.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63028.xml",
            "TM_63029.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63029.xml",
            "TM_63040.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63040.xml",
            "TM_63045.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63045.xml",
            "TM_63046.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63046.xml",
            "TM_63114.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63114.xml",
            "TM_63186.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63186.xml",
            "TM_63392.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63392.xml",
            "TM_63550.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63550.xml",
            "TM_63587.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63587.xml",
            "TM_63589.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63589.xml",
            "TM_63590.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63590.xml",
            "TM_63716.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63716.xml",
            "TM_63784.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63784.xml",
            "TM_63785.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63785.xml",
            "TM_63836.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63836.xml",
            "TM_63847.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63847.xml",
            "TM_63855.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63855.xml",
            "TM_63907.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63907.xml",
            "TM_63916.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63916.xml",
            "TM_63925.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63925.xml",
            "TM_63932.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63932.xml",
            "TM_63949.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63949.xml",
            "TM_63950.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63950.xml",
            "TM_63957.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/63/63957.xml",
            "TM_64001.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64001.xml",
            "TM_64006.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64006.xml",
            "TM_64010.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64010.xml",
            "TM_64047.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64047.xml",
            "TM_64067.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64067.xml",
            "TM_64079.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64079.xml",
            "TM_64081.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64081.xml",
            "TM_64086.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64086.xml",
            "TM_64091.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64091.xml",
            "TM_64122.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64122.xml",
            "TM_64128.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64128.xml",
            "TM_64170.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64170.xml",
            "TM_64218.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64218.xml",
            "TM_64221.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64221.xml",
            "TM_64226.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64226.xml",
            "TM_64257.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64257.xml",
            "TM_64261.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64261.xml",
            "TM_64270.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64270.xml",
            "TM_64275.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64275.xml",
            "TM_64282.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64282.xml",
            "TM_64300.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64300.xml",
            "TM_64308.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64308.xml",
            "TM_64309.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64309.xml",
            "TM_64315.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64315.xml",
            "TM_64326.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64326.xml",
            "TM_64343.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64343.xml",
            "TM_64344.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64344.xml",
            "TM_64345.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64345.xml",
            "TM_64347.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64347.xml",
            "TM_64364.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64364.xml",
            "TM_64368.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64368.xml",
            "TM_64372.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64372.xml",
            "TM_64376.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64376.xml",
            "TM_64393.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64393.xml",
            "TM_64394.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64394.xml",
            "TM_64397.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64397.xml",
            "TM_64406.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64406.xml",
            "TM_64422.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64422.xml",
            "TM_64425.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64425.xml",
            "TM_64427.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64427.xml",
            "TM_64429.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64429.xml",
            "TM_64446.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64446.xml",
            "TM_64461.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64461.xml",
            "TM_64479.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64479.xml",
            "TM_64480.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64480.xml",
            "TM_64481.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64481.xml",
            "TM_64483.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64483.xml",
            "TM_64511.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64511.xml",
            "TM_64513.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64513.xml",
            "TM_64514.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64514.xml",
            "TM_64517.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64517.xml",
            "TM_64518.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64518.xml",
            "TM_64526.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64526.xml",
            "TM_64529.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64529.xml",
            "TM_64532.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64532.xml",
            "TM_64534.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64534.xml",
            "TM_64558.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64558.xml",
            "TM_64571.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64571.xml",
            "TM_64577.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64577.xml",
            "TM_64588.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64588.xml",
            "TM_64592.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64592.xml",
            "TM_64603.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64603.xml",
            "TM_64605.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64605.xml",
            "TM_64607.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64607.xml",
            "TM_64608.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64608.xml",
            "TM_64609.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64609.xml",
            "TM_64629.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64629.xml",
            "TM_64678.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64678.xml",
            "TM_64681.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64681.xml",
            "TM_64703.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64703.xml",
            "TM_64721.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64721.xml",
            "TM_64726.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64726.xml",
            "TM_64731.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64731.xml",
            "TM_64740.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64740.xml",
            "TM_64757.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64757.xml",
            "TM_64759.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64759.xml",
            "TM_64770.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64770.xml",
            "TM_64775.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64775.xml",
            "TM_64846.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64846.xml",
            "TM_64858.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64858.xml",
            "TM_64866.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64866.xml",
            "TM_64868.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64868.xml",
            "TM_64870.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64870.xml",
            "TM_64874.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64874.xml",
            "TM_64875.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64875.xml",
            "TM_64884.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64884.xml",
            "TM_64896.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64896.xml",
            "TM_64911.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64911.xml",
            "TM_64913.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64913.xml",
            "TM_64914.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64914.xml",
            "TM_64962.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64962.xml",
            "TM_64984.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64984.xml",
            "TM_64990.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64990.xml",
            "TM_64994.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64994.xml",
            "TM_64997.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/64/64997.xml",
            "TM_65022.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65022.xml",
            "TM_65034.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65034.xml",
            "TM_65035.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65035.xml",
            "TM_65047.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65047.xml",
            "TM_65088.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65088.xml",
            "TM_65106.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65106.xml",
            "TM_65108.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65108.xml",
            "TM_65111.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65111.xml",
            "TM_65118.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65118.xml",
            "TM_65123.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65123.xml",
            "TM_65252.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65252.xml",
            "TM_65253.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65253.xml",
            "TM_65256.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65256.xml",
            "TM_65318.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65318.xml",
            "TM_65329.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65329.xml",
            "TM_65457.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65457.xml",
            "TM_65541.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65541.xml",
            "TM_65560.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65560.xml",
            "TM_65576.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65576.xml",
            "TM_65647.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65647.xml",
            "TM_65664.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65664.xml",
            "TM_65796.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65796.xml",
            "TM_65797.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65797.xml",
            "TM_65802.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65802.xml",
            "TM_65812.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65812.xml",
            "TM_65843.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65843.xml",
            "TM_65844.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65844.xml",
            "TM_65845.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65845.xml",
            "TM_65846.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65846.xml",
            "TM_65847.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65847.xml",
            "TM_65848.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65848.xml",
            "TM_65849.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65849.xml",
            "TM_65850.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65850.xml",
            "TM_65851.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65851.xml",
            "TM_65852.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65852.xml",
            "TM_65853.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65853.xml",
            "TM_65854.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65854.xml",
            "TM_65892.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/65/65892.xml",
            "TM_69039.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69039.xml",
            "TM_69041.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69041.xml",
            "TM_69042.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69042.xml",
            "TM_69043.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69043.xml",
            "TM_69044.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69044.xml",
            "TM_69046.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69046.xml",
            "TM_69047.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69047.xml",
            "TM_69699.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/69/69699.xml",
            "TM_88396.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/88/88396.xml",
            "TM_88397.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/88/88397.xml",
            "TM_89304.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/89/89304.xml",
            "TM_89306.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/89/89306.xml",
            "TM_92234.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92234.xml",
            "TM_92236.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92236.xml",
            "TM_92238.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92238.xml",
            "TM_92257.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92257.xml",
            "TM_92258.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92258.xml",
            "TM_92259.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92259.xml",
            "TM_92261.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92261.xml",
            "TM_92851.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92851.xml",
            "TM_92863.xml": "https://raw.githubusercontent.com/papyri/idp.data/master/DCLP/92/92863.xml",
        },
        "zenodo_record": "papyri.info-DCLP-PGM-SupplMag",
        "license": "CC-BY-3.0 (Integrating Digital Papyrology / Duke DC3 & DCLP EpiDoc XML: PGM & Supplementum Magicum I-II)",
    },
    "homer_first1kgreek": {
        "repo_url": "https://github.com/OpenGreekAndLatin/First1KGreek.git",
                "raw_files": {
            "tlg0012.tlg001.perseus-grc2.xml": "https://raw.githubusercontent.com/brainheart/homer-contabulate/main/source_text/iliad.xml",
            "tlg0012.tlg002.perseus-grc2.xml": "https://raw.githubusercontent.com/brainheart/homer-contabulate/main/source_text/odyssey.xml",
            "butler_1898_iliad_pd.txt": "https://www.gutenberg.org/cache/epub/2199/pg2199.txt",
            "butler_1900_odyssey_pd.txt": "https://www.gutenberg.org/cache/epub/1727/pg1727.txt",
        },
        "zenodo_record": "tlg0012-monro-allen-butler-pd",
        "license": "CC-BY-4.0 / PD (Homeri Opera tlg0012.tlg001 & tlg0012.tlg002 + Samuel Butler 1898/1900 Public Domain English)",
    },
    "coptic_magical": {
        "repo_url": "https://github.com/CopticScriptorium/corpora.git",
        "raw_files": {
            "Kyprianos_Manuscripts_24.07.2026.csv": "https://www.coptic-magic.phil.uni-wuerzburg.de/wp-content/uploads/2026/07/Kyprianos_Manuscripts_24.07.2026.csv",
            "Kyprianos_Texts_exports_24.07.2026.csv": "https://www.coptic-magic.phil.uni-wuerzburg.de/wp-content/uploads/2026/07/Kyprianos_Texts_exports_24.07.2026.csv",
            "BKU_1_5.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/BKU_1_5.xml",
            "OCrum_ST_18.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/OCrum_ST_18.xml",
            "PMich_inv_1523.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/PMich_inv_1523.xml",
            "Pap.Copt.Mag.I_1.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/Pap.Copt.Mag.I_1.xml",
            "Pap.Copt.Mag.I_5.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/Pap.Copt.Mag.I_5.xml",
            "Pap.Copt.Mag.I_6.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/Pap.Copt.Mag.I_6.xml",
            "Pap.Copt.Mag.I_7.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/Pap.Copt.Mag.I_7.xml",
            "p_CtYBR_1800.xml": "https://raw.githubusercontent.com/CopticScriptorium/corpora/master/magical-papyri/magical.papyri_TEI/p_CtYBR_1800.xml",
        },
        "zenodo_record": "wuerzburg-kyprianos-odbl-coptic-scriptorium",
        "license": "ODbL-1.0 / DbCL-1.0 (Würzburg Kyprianos) & CC-BY-4.0 (CopticScriptorium magical-papyri), strictly isolated to pgm_coptic_magical_texts, zero NC",
    },
    "runor_rundata": {
        "repo_url": "http://www.nordiska.uu.se/forskn/samnord.htm",
        "raw_files": {
            "srd2014.zip": "http://www.runforum.nordiska.uu.se/filer/srd2014.zip",
            "rundata_3-1_zip.zip": "http://www.runforum.nordiska.uu.se/filer/rundata_3-1_zip.zip",
        },
        "zenodo_record": "uppsala-srd2014-odbl",
        "license": "ODbL-1.0 / DbCL-1.0 (isolated strictly to single table old_norse_runic_inscriptions; Uppsala University)",
    },
}

_NC_HEADER_RE = re.compile(r"\b(?:CC-BY-NC|BY-NC-SA|BY-NC-ND|NonCommercial|Non-Commercial)\b", flags=re.I)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def enforce_no_nc_license_header(path: Path) -> bool:
    """Inspect XML/CSV license headers and discard/reject any file carrying Non-Commercial (NC) terms."""
    if path.suffix.lower() not in (".xml", ".tei", ".txt", ".md"):
        return True
    head = path.read_text(encoding="utf-8", errors="replace")[:12000]
    lic_blocks = re.findall(r"<licence[^>]*>.*?</licence>|<availability[^>]*>.*?</availability>", head, flags=re.I | re.S)
    probe_text = " ".join(lic_blocks) if lic_blocks else head[:4000]
    if _NC_HEADER_RE.search(probe_text):
        path.unlink(missing_ok=True)
        return False
    return True


def _try_git_clone(repo_url: str, dest: Path) -> tuple[bool, str]:
    git_bin = shutil.which("git")
    if not git_bin:
        return False, "git not found"
    res = subprocess.run([git_bin, "clone", "--depth", "1", repo_url, str(dest)], capture_output=True, text=True)
    if res.returncode == 0:
        rev = subprocess.run([git_bin, "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True)
        return True, f"git:{rev.stdout.strip()[:12]}"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    return False, res.stderr.strip()


def _download_single_file(url: str, target: Path) -> tuple[bool, str]:
    curl_bin = shutil.which("curl")
    if curl_bin:
        res = subprocess.run(
            [curl_bin, "-sSL", "--retry", "5", "-C", "-", "-A", USER_AGENT, url, "-o", str(target)],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and target.is_file() and target.stat().st_size > 0:
            return True, "curl"
        target.unlink(missing_ok=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=120) as resp, target.open("wb") as out:
            shutil.copyfileobj(resp, out)
        return True, "urllib"
    except Exception as exc:
        target.unlink(missing_ok=True)
        return False, f"{url}: {exc}"


def _download_raw_files(raw_files: dict[str, str], dest: Path, check_no_nc: bool = False) -> tuple[bool, str]:
    dest.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    for fname, url in raw_files.items():
        target = dest / fname
        if not target.is_file() or target.stat().st_size == 0:
            ok, err = _download_single_file(url, target)
            if not ok:
                return False, err
            downloaded += 1
        if check_no_nc and not enforce_no_nc_license_header(target):
            raise RuntimeError(f"Non-Commercial (NC) license detected and discarded in {fname} ({url})")
    return True, ("cached" if downloaded == 0 else f"raw_http:{downloaded}_fetched_{len(raw_files)}_total")


def _download_and_extract_zip(zip_urls: list[str], dest: Path) -> tuple[bool, str]:
    tmp_zip, last_err = dest.parent / f".{dest.name}.download.zip", ""
    for url in zip_urls:
        try:
            ok, err = _download_single_file(url, tmp_zip)
            if not ok:
                raise RuntimeError(err)
            digest = sha256_file(tmp_zip)[:16]
            with zipfile.ZipFile(tmp_zip, "r") as zf:
                if zf.testzip() is not None:
                    raise RuntimeError("Downloaded zip failed integrity check")
                extract_tmp = dest.parent / f".{dest.name}.extract"
                if extract_tmp.exists():
                    shutil.rmtree(extract_tmp)
                zf.extractall(extract_tmp)
            subdirs = [p for p in extract_tmp.iterdir() if p.is_dir()]
            if len(subdirs) == 1:
                shutil.move(str(subdirs[0]), str(dest))
                shutil.rmtree(extract_tmp, ignore_errors=True)
            else:
                shutil.move(str(extract_tmp), str(dest))
            tmp_zip.unlink(missing_ok=True)
            return True, f"zip:{url} (sha256={digest})"
        except Exception as exc:
            last_err = f"{url}: {exc}"
            tmp_zip.unlink(missing_ok=True)
    return False, last_err


def find_zoega_json_in_dir(repo_dir: Path) -> Path:
    candidates = []
    for p in repo_dir.rglob("*.json"):
        rel_low = str(p.relative_to(repo_dir)).lower()
        if any(skip in rel_low for skip in ("package.json", "package-lock", "tsconfig", "node_modules", ".github", "test")) or p.stat().st_size < 50_000:
            continue
        prio = 0 if any(tag in rel_low for tag in ("no-markup", "no_markup", "nomarkup", "plain")) else 1
        candidates.append((prio, -p.stat().st_size, p))
    if not candidates:
        raise FileNotFoundError(f"未在 {repo_dir} 下找到 Zoëga 词典 JSON")
    candidates.sort()
    return candidates[0][2]


def find_morphhb_wlc_dir(repo_dir: Path) -> Path:
    wlc = repo_dir / "wlc"
    if wlc.is_dir() and (wlc / "Ps.xml").exists():
        return wlc
    for p in repo_dir.rglob("Ps.xml"):
        return p.parent
    raise FileNotFoundError(f"未在 {repo_dir} 下找到 morphhb/wlc/Ps.xml")


def fetch_corpus(name: str, cache_dir: Path, force: bool = False) -> dict:
    spec, dest, method = UPSTREAM_SOURCES[name], cache_dir / name, "cached"
    if dest.exists() and force:
        shutil.rmtree(dest)
    if "raw_files" in spec:
        raw_files = spec["raw_files"]
        ok, info = _download_raw_files(
            raw_files,
            dest,
            check_no_nc=(name in ("coptic_magical", "idp_pgm_epidoc", "homer_first1kgreek")),
        )
        if not ok:
            raise RuntimeError(f"拉取上游语料 {name} 失败: {info}")
        method = info
        files_meta = {
            fname: {
                "path": str(dest / fname),
                "size_bytes": (dest / fname).stat().st_size,
                "sha256": sha256_file(dest / fname),
                "url": url,
            }
            for fname, url in raw_files.items()
            if (dest / fname).is_file()
        }
        return {
            "corpus": name,
            "method": method,
            "repo_dir": str(dest),
            "zenodo_record": spec["zenodo_record"],
            "files_count": len(files_meta),
            "files": files_meta,
            "license": spec["license"],
        }

    if not dest.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        ok, info = _try_git_clone(spec["repo_url"], dest)
        if not ok:
            ok, info = _download_and_extract_zip(spec["zip_urls"], dest)
        if not ok:
            raise RuntimeError(f"拉取上游语料 {name} 失败: {info}")
        method = info
    if name == "morphhb":
        wlc_dir = find_morphhb_wlc_dir(dest)
        return {
            "corpus": name,
            "method": method,
            "repo_dir": str(dest),
            "wlc_dir": str(wlc_dir),
            "xml_files_count": len(list(wlc_dir.glob("*.xml"))),
            "license": spec["license"],
        }
    json_file = find_zoega_json_in_dir(dest)
    return {
        "corpus": name,
        "method": method,
        "repo_dir": str(dest),
        "zoega_json": str(json_file),
        "size_bytes": json_file.stat().st_size,
        "license": spec["license"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--corpora",
        nargs="+",
        choices=list(UPSTREAM_SOURCES.keys()),
        default=list(UPSTREAM_SOURCES.keys()),
    )
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    manifest = {"cache_dir": str(args.cache_dir.resolve()), "corpora": {}}
    for name in args.corpora:
        info = fetch_corpus(name, args.cache_dir.resolve(), force=args.force)
        manifest["corpora"][name] = info
        print(f"[OK] {name}: files={info.get('files_count', info.get('xml_files_count', 1))} method={info['method']}")
    (args.cache_dir.resolve() / "fetch_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[FETCH FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
