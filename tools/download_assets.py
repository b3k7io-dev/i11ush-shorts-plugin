#!/usr/bin/env python3
"""Downloads the verified meme pack (Imgflip API), reaction clips, and footage FX packs.

Usage (PC / AndroidHarness / GitHub Actions):
    python3 tools/download_assets.py --memes              # 100+ popular Imgflip reaction memes -> assets/memes/
    python3 tools/download_assets.py --clips              # YouTube meme clips via yt-dlp -> assets/meme_clips/
    python3 tools/download_assets.py --footage            # Verified FX/B-roll packs via yt-dlp -> assets/footage/
    python3 tools/download_assets.py --all                # Download everything above
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 i11ush-shorts-plugin/1.1.1"}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def download_imgflip_memes(out_dir: Path, limit: int = 100) -> int:
    import json

    out_dir.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request("https://api.imgflip.com/get_memes", headers=UA)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    memes = (data.get("data") or {}).get("memes") or []
    saved = 0
    for m in memes[:limit]:
        name = m.get("name", "meme")
        url = m.get("url", "")
        if not url:
            continue
        dest = out_dir / f"imgflip_{_slug(name)}.jpg"
        if dest.exists() and dest.stat().st_size > 4096:
            continue
        try:
            r = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(r, timeout=15) as img_resp:
                raw = img_resp.read()
            if len(raw) > 4096:
                dest.write_bytes(raw)
                saved += 1
        except Exception as exc:
            print(f"  [skip] {name}: {exc}")
    print(f"OK memes: скачано новых {saved} -> {out_dir}")
    return saved


def _ytdlp_fetch(yt_id: str, dest: Path, max_sec: int = 8) -> bool:
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        print("yt-dlp не найден. Установи: pip install yt-dlp")
        return False
    if dest.exists() and dest.stat().st_size > 16384:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://www.youtube.com/watch?v={yt_id}"
    cmd = [
        ytdlp,
        url,
        "-f", "mp4[height<=720]/best[ext=mp4]/best",
        "--download-sections", f"*0-{max_sec}",
        "--no-playlist",
        "-o", str(dest),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.returncode == 0 and dest.exists() and dest.stat().st_size > 16384


def download_clips_from_tsv(tsv_path: Path, out_dir: Path, max_sec: int = 6) -> int:
    if not tsv_path.exists():
        return 0
    saved = 0
    for line in tsv_path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("filename\t"):
            continue
        parts = line.split("\t")
        fname = parts[0].strip()
        m = re.search(r"\b([A-Za-z0-9_-]{11})\b", line)
        if not m:
            continue
        yt_id = m.group(1)
        if _ytdlp_fetch(yt_id, out_dir / fname, max_sec=max_sec):
            saved += 1
            print(f"  [ok] {fname} ({yt_id})")
        else:
            print(f"  [fail] {fname} ({yt_id})")
    print(f"OK video pack: {saved} -> {out_dir}")
    return saved


def main() -> None:
    p = argparse.ArgumentParser(description="Download meme, clip & footage packs for i11ush-shorts-plugin")
    p.add_argument("--memes", action="store_true")
    p.add_argument("--clips", action="store_true")
    p.add_argument("--footage", action="store_true")
    p.add_argument("--all", action="store_true")
    p.add_argument("--limit", type=int, default=100)
    args = p.parse_args()

    if not any([args.memes, args.clips, args.footage, args.all]):
        args.memes = True

    if args.all or args.memes:
        download_imgflip_memes(ROOT / "assets" / "memes", limit=args.limit)
    if args.all or args.clips:
        download_clips_from_tsv(ROOT / "assets" / "meme_clips" / "INDEX.tsv", ROOT / "assets" / "meme_clips", max_sec=5)
    if args.all or args.footage:
        download_clips_from_tsv(ROOT / "assets" / "footage" / "INDEX.tsv", ROOT / "assets" / "footage", max_sec=10)


if __name__ == "__main__":
    main()
