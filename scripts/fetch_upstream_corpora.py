"""自动化拉取真实全量公开域/开源上游典籍语料：openscriptures/morphhb 与 stscoundrel/old-icelandic-zoega。"""
import argparse, hashlib, json, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = ROOT / "upstream_cache"
UPSTREAM_SOURCES = {
    "morphhb": {
        "repo_url": "https://github.com/openscriptures/morphhb.git",
        "zip_urls": ["https://github.com/openscriptures/morphhb/archive/refs/heads/master.zip", "https://github.com/openscriptures/morphhb/archive/refs/heads/main.zip"],
        "license": "CC-BY-4.0 (OSHB tagging) / PD (WLC text)",
    },
    "zoega": {
        "repo_url": "https://github.com/stscoundrel/old-icelandic-zoega.git",
        "zip_urls": ["https://github.com/stscoundrel/old-icelandic-zoega/archive/refs/heads/master.zip", "https://github.com/stscoundrel/old-icelandic-zoega/archive/refs/heads/main.zip"],
        "license": "MIT (JSON packaging) / PD (Zoëga 1910 dictionary)",
    },
}

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def _try_git_clone(repo_url: str, dest: Path) -> tuple[bool, str]:
    git_bin = shutil.which("git")
    if not git_bin: return False, "git not found"
    res = subprocess.run([git_bin, "clone", "--depth", "1", repo_url, str(dest)], capture_output=True, text=True)
    if res.returncode == 0:
        rev = subprocess.run([git_bin, "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True)
        return True, f"git:{rev.stdout.strip()[:12]}"
    if dest.exists(): shutil.rmtree(dest, ignore_errors=True)
    return False, res.stderr.strip()

def _download_and_extract_zip(zip_urls: list[str], dest: Path) -> tuple[bool, str]:
    tmp_zip, last_err = dest.parent / f".{dest.name}.download.zip", ""
    for url in zip_urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hermetic-canon-db-fetcher/0.10.2"})
            with urllib.request.urlopen(req, timeout=90) as resp, tmp_zip.open("wb") as out:
                shutil.copyfileobj(resp, out)
            digest = sha256_file(tmp_zip)[:16]
            with zipfile.ZipFile(tmp_zip, "r") as zf:
                if zf.testzip() is not None: raise RuntimeError("Downloaded zip failed integrity check")
                extract_tmp = dest.parent / f".{dest.name}.extract"
                if extract_tmp.exists(): shutil.rmtree(extract_tmp)
                zf.extractall(extract_tmp)
            subdirs = [p for p in extract_tmp.iterdir() if p.is_dir()]
            if len(subdirs) == 1:
                shutil.move(str(subdirs[0]), str(dest)); shutil.rmtree(extract_tmp, ignore_errors=True)
            else:
                shutil.move(str(extract_tmp), str(dest))
            tmp_zip.unlink(missing_ok=True)
            return True, f"zip:{url} (sha256={digest})"
        except Exception as exc:
            last_err = f"{url}: {exc}"; tmp_zip.unlink(missing_ok=True)
    return False, last_err

def find_zoega_json_in_dir(repo_dir: Path) -> Path:
    candidates = []
    for p in repo_dir.rglob("*.json"):
        rel_low = str(p.relative_to(repo_dir)).lower()
        if any(skip in rel_low for skip in ("package.json", "package-lock", "tsconfig", "node_modules", ".github", "test")) or p.stat().st_size < 50_000:
            continue
        prio = 0 if any(tag in rel_low for tag in ("no-markup", "no_markup", "nomarkup", "plain")) else 1
        candidates.append((prio, -p.stat().st_size, p))
    if not candidates: raise FileNotFoundError(f"未在 {repo_dir} 下找到 Zoëga 词典 JSON")
    candidates.sort()
    return candidates[0][2]

def find_morphhb_wlc_dir(repo_dir: Path) -> Path:
    wlc = repo_dir / "wlc"
    if wlc.is_dir() and (wlc / "Ps.xml").exists(): return wlc
    for p in repo_dir.rglob("Ps.xml"): return p.parent
    raise FileNotFoundError(f"未在 {repo_dir} 下找到 morphhb/wlc/Ps.xml")

def fetch_corpus(name: str, cache_dir: Path, force: bool = False) -> dict:
    spec, dest, method = UPSTREAM_SOURCES[name], cache_dir / name, "cached"
    if dest.exists() and force: shutil.rmtree(dest)
    if not dest.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        ok, info = _try_git_clone(spec["repo_url"], dest)
        if not ok: ok, info = _download_and_extract_zip(spec["zip_urls"], dest)
        if not ok: raise RuntimeError(f"拉取上游语料 {name} 失败: {info}")
        method = info
    if name == "morphhb":
        wlc_dir = find_morphhb_wlc_dir(dest)
        return {"corpus": name, "method": method, "repo_dir": str(dest), "wlc_dir": str(wlc_dir), "xml_files_count": len(list(wlc_dir.glob("*.xml"))), "license": spec["license"]}
    json_file = find_zoega_json_in_dir(dest)
    return {"corpus": name, "method": method, "repo_dir": str(dest), "zoega_json": str(json_file), "size_bytes": json_file.stat().st_size, "license": spec["license"]}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpora", nargs="+", choices=["morphhb", "zoega"], default=["morphhb", "zoega"])
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    manifest = {"cache_dir": str(args.cache_dir.resolve()), "corpora": {}}
    for name in args.corpora:
        info = fetch_corpus(name, args.cache_dir.resolve(), force=args.force)
        manifest["corpora"][name] = info
        print(f"[OK] {name}: {json.dumps(info, ensure_ascii=False)}")
    (args.cache_dir.resolve() / "fetch_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"[FETCH FAILED] {exc}", file=sys.stderr); sys.exit(1)
