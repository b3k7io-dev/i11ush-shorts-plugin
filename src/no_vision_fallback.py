"""No-vision (text-only) agent fallback via built-in browser at https://www.google.com/ai.

IMPORTANT (fixed after real Google AI Mode test):
- Google AI Mode does NOT reliably output raw direct `.jpg`/`.png` CDN links in plain text
  and will echo template placeholders if the prompt contains `1. https://...`.
- Therefore, this module:
  1. Generates a placeholder-free prompt asking Google AI Mode for REAL web pages
     (Wikipedia, news articles, Imgflip, KnowYourMeme, blogs, etc.) matched to each
     script phrase and timing.
  2. Rejects placeholder URLs (`https://...`, `example.com`, ellipsis URLs) and banned
     stock photo domains.
  3. Downloads direct image URLs directly AND automatically extracts `og:image` /
     `twitter:image` / content `<img>` from HTML web pages (same logic as `tools/media_from_page.py`).
"""
from __future__ import annotations

import html as html_lib
import mimetypes
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote, urljoin, urlparse

from .media_fetcher import BLOCKED_STOCK_DOMAINS, USER_AGENT, _is_stock_url

try:
    import requests  # type: ignore
except ImportError:
    requests = None

try:
    from PIL import Image  # type: ignore
except ImportError:
    Image = None


GOOGLE_AI_MODE_URL = "https://www.google.com/ai"
GOOGLE_AI_SEARCH_URL = "https://www.google.com/search?udm=50&q="


def build_google_ai_search_url(prompt_text: str) -> str:
    """Build a direct Google AI Mode search URL (Method 1 for prompts up to ~1800 chars)."""
    return f"{GOOGLE_AI_SEARCH_URL}{quote((prompt_text or '').strip(), safe='')}"

_URL_RE = re.compile(r"https?://[^\s<>\")\]'`]+", re.IGNORECASE)

_ALLOWED_IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

_BANNED_NAMES_TEXT = ", ".join(d.rstrip(".") for d in BLOCKED_STOCK_DOMAINS)

_PLACEHOLDER_HOSTS = ("example.com", "example.org", "example.net", "yourdomain.com")


def _is_placeholder_url(url: str) -> bool:
    """Detect echoed template placeholders like `https://...` or `https://example.com`."""
    low = (url or "").strip().lower()
    if not low or "..." in low or "…" in low:
        return True
    parsed = urlparse(low)
    host = (parsed.netloc or "").strip()
    if not host or "." not in host:
        return True
    if host.startswith("www."):
        host = host[4:]
    if host in _PLACEHOLDER_HOSTS:
        return True
    return False


def build_google_ai_prompt(
    topic: str = "",
    count: Optional[int] = None,
    project: Optional[Dict] = None,
    script_text: Optional[str] = None,
    with_timings: bool = True,
    reserve_multiplier: int = 2,
    style_hint: str = "реальные фото и мемы из интернета для вертикального Shorts в стиле @i11ush",
) -> str:
    """Build a placeholder-free prompt for Google AI Mode (google.com/ai).

    Asks for real web SOURCE PAGES (or direct images) matched to each script shot and timing,
    WITHOUT any literal `https://...` example lines that AI Mode would echo back.
    """
    shots: List[Dict] = (project or {}).get("shots", []) if project else []
    topic_label = topic.strip() or str((project or {}).get("topic", "")).strip() or "сценарий ролика"
    script_clean = (script_text or "").strip()

    if with_timings and shots:
        n = len(shots)
        total_ask = max(n * max(1, int(reserve_multiplier)), n + 10)
        lines: List[str] = [
            f"Используй поиск в интернете и найди с ЗАПАСОМ ({total_ask} ссылок: по {max(1, int(reserve_multiplier))}–3 варианта на каждый из {n} кадров) РЕАЛЬНЫХ веб-страниц (статей, постов, страниц Википедии, Imgflip, KnowYourMeme или прямых картинок) с подходящими фото и мемами строго ПО СЦЕНАРИЮ И ТАЙМИНГАМ (тема: «{topic_label}»).",
            f"Контекст: {style_hint}.",
            "",
            "ОБЯЗАТЕЛЬНЫЕ ПРАВИЛА:",
            f"1. Для каждого из {n} пунктов ниже ОБЯЗАТЕЛЬНО дай ДВЕ настоящие ссылки из поиска (НЕ пиши шаблоны, заглушки или выдуманные адреса):",
            "   - Прямая ссылка на скачивание самого фото/картинки (файл .jpg, .jpeg, .png или .webp — приоритетно).",
            "   - Ссылка на страницу-источник (статья, Википедия, Imgflip, KnowYourMeme, блог) — как резерв, если прямая ссылка недоступна.",
            "2. Если прямую ссылку на файл получить не удалось, ставь вместо неё только настоящую ссылку на страницу-источник — ничего не выдумывай.",
            "3. На лицензию и авторские права ПОФИГ — нужны просто реальные подходящие фото, скриншоты или мемы.",
            f"4. СТРОГО ЗАПРЕЩЕНЫ стоковые фотобанки и сайты с водяными знаками: {_BANNED_NAMES_TEXT}.",
            "5. Соблюдай баланс: ~20–30% мемов, не больше 2 мемов подряд.",
            "6. Формат ответа — только нумерованный список по пунктам: номер, прямая ссылка на фото и (через пробел или с новой строки) ссылка на источник. Без лишних абзацев и вступлений.",
        ]
        if script_clean:
            lines.extend(["", "Полный сценарий для контекста:", script_clean])

        lines.extend(["", "Кадры по сценарию и таймингам:"])
        for idx, shot in enumerate(shots, start=1):
            start = float(shot.get("start", 0.0))
            end = float(shot.get("end", 0.0))
            phrase = str(shot.get("phrase", "") or shot.get("text", "")).strip()
            stype = str(shot.get("type", shot.get("visual_type", "literal_photo")))
            kind = "мем-реакция" if stype == "meme_reaction" else "реальное фото / скриншот"
            query = str(shot.get("search_query", "") or shot.get("query", "")).strip()
            hint = f" (подсказка: {query})" if query else ""
            lines.append(f"{idx}. [{start:.1f}–{end:.1f} с] [{kind}] «{phrase}»{hint}")
        return "\n".join(lines)

    n = max(20, int(count or 10) * max(1, int(reserve_multiplier)))
    lines = [
        f"Используй поиск в интернете и найди С ЗАПАСОМ {n} РЕАЛЬНЫХ веб-страниц (новости, Википедия, Imgflip, KnowYourMeme, блоги) с подходящими фото и мемами по теме: «{topic_label}».",
        f"Контекст: {style_hint}.",
        "",
        "ОБЯЗАТЕЛЬНЫЕ ПРАВИЛА:",
        f"1. Для каждого из {n} пунктов дай ДВЕ настоящие ссылки из поиска (НЕ пиши заглушки, шаблоны или выдуманные адреса):",
        "   - Прямая ссылка на скачивание самого фото (.jpg, .jpeg, .png, .webp).",
        "   - Ссылка на страницу-источник — как резерв.",
        "2. На лицензию и авторские права ПОФИГ — нужны просто реальные фото и 20–30% уместных мемов.",
        f"3. СТРОГО ЗАПРЕЩЕНЫ стоковые фотобанки и сайты с водяными знаками: {_BANNED_NAMES_TEXT}.",
        "4. Ответ — только нумерованный список без лишних абзацев и вступлений.",
    ]
    if script_clean:
        lines.extend(["", "Сценарий (разбей фото равномерно по ходу текста):", script_clean])
    return "\n".join(lines)


def parse_url_list(text: str, allow_stock: bool = False) -> Tuple[List[str], List[str]]:
    """Extract ordered unique valid HTTP/HTTPS URLs from Google AI Mode output.

    Rejects both banned stock domains AND placeholder URLs (e.g. `https://...`, `example.com`).

    Returns:
        (accepted_urls, rejected_urls)
    """
    accepted: List[str] = []
    rejected: List[str] = []
    seen = set()

    for raw in _URL_RE.findall(text or ""):
        url = raw.rstrip(".,;:!?")
        if not url or url in seen:
            continue
        seen.add(url)
        if _is_placeholder_url(url):
            rejected.append(url)
            continue
        if not allow_stock and _is_stock_url(url):
            rejected.append(url)
            continue
        accepted.append(url)
    return accepted, rejected


def extract_image_urls_from_html(page_url: str, page_html: str) -> List[str]:
    """Extract candidate real image URLs (og:image, twitter:image, <img>) from an HTML page."""
    candidates: List[str] = []
    candidates += re.findall(
        r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']',
        page_html,
        flags=re.I,
    )
    candidates += re.findall(
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']',
        page_html,
        flags=re.I,
    )
    candidates += re.findall(
        r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpe?g|png|webp)[^"\']*)["\']',
        page_html,
        flags=re.I,
    )

    out: List[str] = []
    seen = set()
    for raw in candidates:
        full = urljoin(page_url, html_lib.unescape(raw.strip()))
        low = full.lower()
        if any(skip in low for skip in ("avatar", "logo", "favicon", "icon", "sprite", "pixel")):
            continue
        if _is_placeholder_url(full) or _is_stock_url(full):
            continue
        if full not in seen:
            seen.add(full)
            out.append(full)
    return out


def _guess_extension(url: str, content_type: str = "") -> str:
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct:
        ext = mimetypes.guess_extension(ct) or ""
        if ext == ".jpe":
            ext = ".jpg"
        if ext in _ALLOWED_IMG_EXTS:
            return ext
    path_ext = Path(urlparse(url).path).suffix.lower()
    if path_ext in _ALLOWED_IMG_EXTS:
        return path_ext
    return ".jpg"


def _save_verified_image(data: bytes, ext: str, dest_stem: Path) -> Optional[Path]:
    if len(data) < 5000:
        return None
    out_path = dest_stem.with_suffix(ext)
    out_path.write_bytes(data)
    if Image is not None:
        try:
            with Image.open(out_path) as im:
                im.verify()
        except Exception:
            out_path.unlink(missing_ok=True)
            return None
    return out_path


def _download_image_or_extract_from_page(
    url: str,
    dest_stem: Path,
    timeout: int = 15,
) -> Tuple[Optional[Path], Optional[str]]:
    """Download a direct image URL, OR extract and download og:image / <img> from an HTML page.

    Returns:
        (saved_path, resolved_image_url)
    """
    if requests is None:
        return None, None
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) "
            f"AppleWebKit/537.36 Chrome/124 Safari/537.36 {USER_AGENT}"
        ),
        "Accept": "text/html,application/xhtml+xml,image/avif,image/webp,image/*,*/*;q=0.8",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
    except Exception:
        return None, None

    ct = (resp.headers.get("Content-Type", "") or "").lower()
    final_url = resp.url or url

    # Direct image response
    if ct.startswith("image/") or (
        "text/html" not in ct and Path(urlparse(final_url).path).suffix.lower() in _ALLOWED_IMG_EXTS
    ):
        ext = _guess_extension(final_url, ct)
        saved = _save_verified_image(resp.content, ext, dest_stem)
        return (saved, final_url) if saved else (None, None)

    # HTML page response -> extract og:image / twitter:image / content <img>
    if "text/html" in ct:
        page_html = resp.text
        img_urls = extract_image_urls_from_html(final_url, page_html)
        for img_url in img_urls[:8]:
            try:
                iresp = requests.get(img_url, headers=headers, timeout=timeout, allow_redirects=True)
                iresp.raise_for_status()
            except Exception:
                continue
            ict = (iresp.headers.get("Content-Type", "") or "").lower()
            if "text/html" in ict:
                continue
            ext = _guess_extension(iresp.url or img_url, ict)
            saved = _save_verified_image(iresp.content, ext, dest_stem)
            if saved is not None:
                return saved, (iresp.url or img_url)

    return None, None


def apply_urls_to_project(
    project: Dict,
    urls: List[str],
    assets_dir: Path,
    timeout: int = 15,
    dry_run: bool = False,
) -> Dict:
    """Bind/download direct images OR extract images from HTML source pages onto project.json shots."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    shots = project.get("shots", [])
    report: List[Dict] = []

    for idx, shot in enumerate(shots):
        if idx >= len(urls):
            report.append({"shot": idx + 1, "status": "no_url_provided"})
            continue

        url = urls[idx]
        if dry_run:
            shot["source_url"] = url
            shot["source_mode"] = "google_ai_mode_fallback"
            report.append({"shot": idx + 1, "status": "bound_dry_run", "url": url})
            continue

        saved, resolved_img_url = _download_image_or_extract_from_page(
            url, assets_dir / f"shot_{idx + 1:02d}_ai", timeout=timeout
        )
        if saved is not None:
            shot["asset_path"] = str(saved)
            shot["source_url"] = url
            shot["resolved_image_url"] = resolved_img_url
            shot["source_mode"] = "google_ai_mode_fallback"
            report.append(
                {
                    "shot": idx + 1,
                    "status": "downloaded",
                    "source_url": url,
                    "image_url": resolved_img_url,
                    "file": str(saved),
                }
            )
        else:
            shot["source_url"] = url
            shot["source_mode"] = "google_ai_mode_download_failed"
            report.append({"shot": idx + 1, "status": "download_failed", "url": url})

    project["media_source_mode"] = "google_ai_mode_fallback"
    project["ai_mode_url"] = GOOGLE_AI_MODE_URL
    project["ai_mode_import_report"] = report
    return project
