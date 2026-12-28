"""Context-aware media & meme fetcher — NO stock photo/video sites!

Sources priority (matches @i11ush real-world workflow):
1. UI mockups (prompt_mockup, screenshot_ui): generated cleanly via Pillow.
2. Reaction memes (meme_reaction): Imgflip meme templates / Google web images.
3. Entity photos & real screenshots (literal_photo): Google Custom Search JSON API (if GOOGLE_API_KEY + GOOGLE_CSE_ID set)
   -> DuckDuckGo/web search -> Wikimedia Commons fallback (strictly blocking all stock domains).
4. Video clips / footage (stock_footage / clip): YouTube short clip download via `yt-dlp` (if installed)
   for real gameplay, news excerpts, cat clips, etc. — never Pexels/Shutterstock/Getty/etc.!
5. Offline fallback: clean contextual visual card so the render pipeline never crashes.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont

from .align import load_style

try:
    import requests  # type: ignore
except ImportError:
    requests = None


USER_AGENT = "i11ush-shorts-plugin/1.1"

# Strictly blocked stock photo/video marketplaces (user explicitly banned stock sites)
BLOCKED_STOCK_DOMAINS = (
    "shutterstock.",
    "gettyimages.",
    "istockphoto.",
    "alamy.",
    "dreamstime.",
    "123rf.",
    "depositphotos.",
    "vecteezy.",
    "pexels.",
    "pixabay.",
    "unsplash.",
    "pond5.",
    "storyblocks.",
    "videoblocks.",
    "envato.",
    "freepik.",
    "adobe.com/stock",
    "stock.adobe.",
)


def _is_stock_url(url: str) -> bool:
    low = (url or "").lower()
    host = urlparse(low).netloc
    return any(d in host or d in low for d in BLOCKED_STOCK_DOMAINS)


def _pick_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/montserrat/Montserrat-Bold.ttf" if bold else "/usr/share/fonts/truetype/montserrat/Montserrat-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _is_blacklisted(text: str, blacklist: List[str]) -> bool:
    low = text.lower()
    return any(term.lower() in low for term in blacklist)


def make_prompt_mockup_card(prompt_text: str, out_path: Path, title: str = "AI Prompt") -> Path:
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), (16, 18, 22))
    draw = ImageDraw.Draw(img)
    for i in range(0, h, 4):
        shade = int(16 + (i / h) * 14)
        draw.line([(0, i), (w, i)], fill=(shade, shade + 2, shade + 6))
    draw.text((w // 2, 165), "Можем начинать.", fill=(228, 232, 240), font=_pick_font(38, bold=True), anchor="mm")
    draw.rounded_rectangle([110, 250, w - 110, 495], radius=36, fill=(32, 35, 42), outline=(88, 96, 114), width=3)
    wrapped = textwrap.fill(prompt_text.strip(), width=34)
    draw.multiline_text((160, 295), wrapped, fill=(246, 248, 252), font=_pick_font(40, bold=False), spacing=14)
    draw.ellipse([w - 205, 405, w - 140, 470], fill=(59, 130, 246))
    draw.polygon([(w - 172, 421), (w - 188, 444), (w - 156, 444)], fill=(255, 255, 255))
    draw.rectangle([w - 176, 442, w - 168, 456], fill=(255, 255, 255))
    draw.rounded_rectangle([110, 520, 315, 566], radius=18, fill=(45, 52, 66))
    draw.text((212, 543), title, fill=(176, 196, 226), font=_pick_font(24, bold=True), anchor="mm")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=94)
    return out_path


def make_notification_card(title: str, body_text: str, out_path: Path) -> Path:
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), (242, 244, 248))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([138, 128, w - 122, h - 112], radius=34, fill=(210, 214, 222))
    draw.rounded_rectangle([130, 120, w - 130, h - 120], radius=34, fill=(255, 255, 255), outline=(225, 228, 235), width=2)
    draw.rounded_rectangle([170, 160, 232, 222], radius=16, fill=(245, 158, 11))
    draw.text((201, 191), "!", fill=(255, 255, 255), font=_pick_font(42, bold=True), anchor="mm")
    draw.text((258, 191), title, fill=(17, 24, 39), font=_pick_font(38, bold=True), anchor="lm")
    draw.line([(170, 250), (w - 170, 250)], fill=(230, 233, 240), width=2)
    draw.multiline_text((170, 285), textwrap.fill(body_text.strip(), width=38), fill=(55, 65, 81), font=_pick_font(34, bold=False), spacing=14)
    draw.rounded_rectangle([170, h - 220, w - 170, h - 155], radius=18, fill=(37, 99, 235))
    draw.text((w // 2, h - 188), "Подробнее", fill=(255, 255, 255), font=_pick_font(28, bold=True), anchor="mm")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=94)
    return out_path


def make_contextual_fallback_card(shot: Dict, out_path: Path) -> Path:
    w, h = 1280, 720
    kind = shot.get("kind", "literal_photo")
    palettes = {
        "literal_photo": ((24, 38, 62), (96, 165, 250)),
        "meme_reaction": ((58, 28, 66), (244, 114, 182)),
        "stock_footage": ((22, 54, 48), (52, 211, 153)),
    }
    bg, accent = palettes.get(kind, ((28, 32, 42), (148, 163, 184)))
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([54, 54, w - 54, h - 54], radius=30, outline=accent, width=4)
    label_map = {
        "literal_photo": "ФОТО ИЗ GOOGLE / WEB",
        "meme_reaction": f"МЕМ-РЕАКЦИЯ • {shot.get('emotion', 'emotion').upper()}",
        "stock_footage": "ФУТАЖ ИЗ YOUTUBE",
    }
    draw.text((w // 2, 165), label_map.get(kind, kind.upper()), fill=accent, font=_pick_font(30, bold=True), anchor="mm")
    draw.multiline_text((w // 2, 345), textwrap.fill(shot.get("phrase", ""), width=30), fill=(248, 250, 252), font=_pick_font(44, bold=True), anchor="mm", align="center", spacing=14)
    draw.text((w // 2, 560), f"Поиск: {shot.get('query', '')}"[:68], fill=(203, 213, 225), font=_pick_font(26, bold=False), anchor="mm")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=92)
    return out_path


def _download_file(url: str, dest: Path, timeout: int = 15) -> bool:
    if requests is None or _is_stock_url(url):
        return False
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout, stream=True)
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        return dest.stat().st_size > 4096
    except Exception:
        return False


def fetch_google_web_image(query: str, blacklist: List[str], used_urls: Optional[set] = None) -> Optional[Tuple[str, str]]:
    """Search Google Custom Search JSON API (no stock-site filtering skipped — all stock domains blocked)."""
    api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    cse_id = os.environ.get("GOOGLE_CSE_ID", "").strip()
    if not api_key or not cse_id or requests is None:
        return None
    params = {
        "key": api_key,
        "cx": cse_id,
        "q": f"{query} -shutterstock -gettyimages -istockphoto -alamy -dreamstime -depositphotos -vecteezy",
        "searchType": "image",
        "num": 8,
        "safe": "active",
    }
    try:
        r = requests.get("https://www.googleapis.com/customsearch/v1", params=params, timeout=12)
        r.raise_for_status()
        for item in r.json().get("items", []):
            link = item.get("link", "")
            title = item.get("title", "")
            if not link or _is_stock_url(link) or _is_blacklisted(title, blacklist) or (used_urls and link in used_urls):
                continue
            return link, title or "google_image"
    except Exception:
        return None
    return None


def fetch_youtube_clip(query: str, dest: Path, max_seconds: int = 6) -> Optional[Tuple[str, str]]:
    """Download a short real footage clip from YouTube via `yt-dlp` (if installed locally)."""
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        cmd = [
            ytdlp,
            f"ytsearch1:{query}",
            "-f", "mp4[height<=720]/best[ext=mp4]/best",
            "--download-sections", f"*0-{max_seconds}",
            "--no-playlist",
            "-o", str(dest),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
        if dest.exists() and dest.stat().st_size > 16384:
            return str(dest), f"youtube:{query}"
    except Exception:
        return None
    return None


def fetch_wikimedia_image(query: str, blacklist: List[str], used_urls: Optional[set] = None) -> Optional[Tuple[str, str]]:
    """Fallback web image search via Wikimedia Commons (no stock marketplaces)."""
    if requests is None:
        return None
    params = {
        "action": "query",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrlimit": "8",
        "gsrsearch": query,
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": "1280",
        "format": "json",
    }
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers={"User-Agent": USER_AGENT}, timeout=12)
        r.raise_for_status()
        pages = r.json().get("query", {}).get("pages", {})
    except Exception:
        return None
    for page in pages.values():
        title = page.get("title", "")
        if _is_blacklisted(title, blacklist):
            continue
        infos = page.get("imageinfo", [])
        if not infos:
            continue
        info = infos[0]
        if info.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if int(info.get("width", 0)) < 500 or int(info.get("height", 0)) < 350:
            continue
        url = info.get("thumburl") or info.get("url")
        if url and not _is_stock_url(url) and not (used_urls and url in used_urls):
            return url, title
    return None


def fetch_imgflip_meme(emotion_or_query: str, style_cfg: Dict, used_urls: Optional[set] = None) -> Optional[Tuple[str, str]]:
    if requests is None:
        return None
    meme_map: Dict[str, List[str]] = style_cfg.get("relevance_guard", {}).get("meme_library_keywords", {})
    candidates = meme_map.get(emotion_or_query.lower(), [emotion_or_query])
    try:
        r = requests.get("https://api.imgflip.com/get_memes", timeout=10)
        r.raise_for_status()
        memes = r.json().get("data", {}).get("memes", [])
    except Exception:
        return None
    for cand in candidates:
        cand_tokens = [t for t in re.findall(r"[a-z0-9]+", cand.lower()) if len(t) > 2]
        for m in memes:
            if cand_tokens and all(tok in m.get("name", "").lower() for tok in cand_tokens[:2]):
                if m.get("url") and not (used_urls and m.get("url") in used_urls):
                    return m.get("url"), m.get("name")
    for cand in candidates:
        for tok in re.findall(r"[a-z0-9]+", cand.lower()):
            if len(tok) <= 3:
                continue
            for m in memes:
                if tok in m.get("name", "").lower():
                    if m.get("url") and not (used_urls and m.get("url") in used_urls):
                        return m.get("url"), m.get("name")
    return None


def fetch_assets_for_project(
    project: Dict,
    assets_dir: Path,
    style_cfg: Optional[Dict] = None,
    offline: bool = False,
) -> Dict:
    cfg = style_cfg or load_style()
    blacklist = cfg.get("relevance_guard", {}).get("blacklist_terms", [])
    assets_dir.mkdir(parents=True, exist_ok=True)
    used_urls: set = set()
    used_hashes: set = set()
    # Pre-seed already attached assets so incremental re-fetch never duplicates existing shots
    for _s in project.get('shots', []):
        if _s.get('source_url'):
            used_urls.add(_s['source_url'])
        _mp = _s.get('media_path')
        if _mp and Path(_mp).exists():
            try:
                used_hashes.add(hashlib.sha256(Path(_mp).read_bytes()).hexdigest())
            except Exception:
                pass

    for shot in project.get("shots", []):
        shot_id = shot["id"]
        kind = shot.get("kind", "literal_photo")
        query = shot.get("query", "")
        emotion = shot.get("emotion", "")

        existing = shot.get("media_path")
        if existing and Path(existing).exists():
            continue

        if kind == "prompt_mockup":
            dest = assets_dir / f"{shot_id}.jpg"
            make_prompt_mockup_card(shot.get("phrase", query), dest, title=shot.get("card_title") or "AI Prompt")
            shot["media_path"] = str(dest)
            shot["source_url"] = "generated:prompt_mockup"
            continue

        if kind == "screenshot_ui":
            dest = assets_dir / f"{shot_id}.jpg"
            make_notification_card(shot.get("card_title") or "Уведомление", shot.get("phrase", query), dest)
            shot["media_path"] = str(dest)
            shot["source_url"] = "generated:notification_card"
            continue

        if not offline:
            if kind == "stock_footage":
                clip_dest = assets_dir / f"{shot_id}.mp4"
                yt_found = fetch_youtube_clip(query, clip_dest, max_seconds=max(4, int(round(float(shot.get("duration", 4)))) + 1))
                if yt_found:
                    shot["media_path"] = yt_found[0]
                    shot["source_url"] = yt_found[1]
                    continue

            found: Optional[Tuple[str, str]] = None
            if kind == "meme_reaction":
                found = fetch_imgflip_meme(emotion or query, cfg, used_urls) or fetch_google_web_image(f"{query} meme", blacklist, used_urls)
            else:
                found = fetch_google_web_image(query, blacklist, used_urls) or fetch_wikimedia_image(query, blacklist, used_urls)

            if found:
                url, label = found
                dest = assets_dir / f"{shot_id}.jpg"
                if _download_file(url, dest):
                    try:
                        with Image.open(dest) as _im:
                            _w, _h = _im.size
                        if _w < 320 or _h < 220 or max(_w / max(1, _h), _h / max(1, _w)) > 3.0:
                            dest.unlink(missing_ok=True)
                            continue
                    except Exception:
                        dest.unlink(missing_ok=True)
                        continue
                    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
                    if digest in used_hashes:
                        dest.unlink(missing_ok=True)
                    else:
                        used_urls.add(url)
                        used_hashes.add(digest)
                        shot["media_path"] = str(dest)
                        shot["source_url"] = url
                        shot["source_label"] = label
                        continue

        dest = assets_dir / f"{shot_id}.jpg"
        make_contextual_fallback_card(shot, dest)
        shot["media_path"] = str(dest)
        shot["source_url"] = "generated:contextual_fallback"

    return project
