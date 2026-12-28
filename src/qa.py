"""Automated QA verification & contact-sheet generator for vision-capable AI agents."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from .align import probe_audio_duration


def inspect_video(
    video_path: Path,
    audio_path: Optional[Path] = None,
    sheet_out: Optional[Path] = None,
    num_frames: int = 6,
) -> Dict:
    """Validate technical metrics and extract a contact sheet PNG for mandatory agent vision QA."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-print_format", "json",
                "-show_format", "-show_streams",
                str(video_path),
            ],
            text=True,
        )
    )

    streams = probe.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(probe.get("format", {}).get("duration", 0.0))

    issues: List[str] = []
    if not v_stream:
        issues.append("Нет видеопотока")
    else:
        w = int(v_stream.get("width", 0))
        h = int(v_stream.get("height", 0))
        if (w, h) != (1080, 1920):
            issues.append(f"Неверное разрешение: {w}x{h} (ожидалось 1080x1920)")
        if v_stream.get("r_frame_rate") not in ("30/1", "30000/1001"):
            issues.append(f"Нестандартный fps: {v_stream.get('r_frame_rate')}")

    if audio_path and audio_path.exists():
        if not a_stream:
            issues.append("Отсутствует аудиодорожка, хотя файл озвучки передан")
        else:
            a_dur = probe_audio_duration(audio_path)
            if abs(duration - a_dur) > 0.35:
                issues.append(
                    f"Рассинхрон длительности видео ({duration:.2f}с) и озвучки ({a_dur:.2f}с)"
                )

    sheet_path = sheet_out or video_path.with_name(f"{video_path.stem}_qa_sheet.png")
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    # Sample evenly spaced frames for visual review
    step = max(1, int(round((duration * 30.0) / max(1, num_frames))))
    select_expr = "+".join(f"eq(n\\,{min(int(duration*30)-2, int(step*(i+0.5)))})" for i in range(num_frames))
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(video_path),
            "-vf", f"select='{select_expr}',scale=270:480,tile={num_frames}x1",
            "-frames:v", "1", "-update", "1", str(sheet_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    return {
        "video": str(video_path),
        "duration": round(duration, 3),
        "width": int(v_stream.get("width", 0)) if v_stream else 0,
        "height": int(v_stream.get("height", 0)) if v_stream else 0,
        "has_audio": bool(a_stream),
        "issues": issues,
        "qa_contact_sheet": str(sheet_path),
        "vision_checklist": [
            "Проверьте, что все кадры — реальные фото/мемы/футажи (не пустые слайды и без водяных знаков стоков).",
            "Проверьте, что нижняя размытая зона яркая и цветная, а не чёрная.",
            "Проверьте, что субтитры в нижнем регистре шрифтом Impact, с мягкой тенью и без обрезки по краям.",
            "Проверьте, что на кадрах нет двух одинаковых картинок подряд и смысл фото совпадает со словами.",
        ],
    }


def audit_project(
    project_path: Path,
    ass_path: Optional[Path] = None,
    max_consecutive_memes: int = 1,
    meme_ratio_max: float = 0.40,
) -> Dict:
    """Fast pre-render audit: catches duplicate photos/hashes, meme spam, tiny/corrupt images, and subtitle gaps."""
    import hashlib
    import re
    from PIL import Image

    project = json.loads(Path(project_path).read_text(encoding="utf-8"))
    shots = project.get("shots", [])
    issues: List[str] = []
    warnings: List[str] = []

    seen_hashes: Dict[str, str] = {}
    meme_count = 0
    consec_memes = 0

    for shot in shots:
        sid = shot.get("id", "?")
        kind = shot.get("kind", "")
        if kind == "meme_reaction":
            meme_count += 1
            consec_memes += 1
            if consec_memes > max_consecutive_memes:
                issues.append(f"{sid}: слишком много мемов подряд ({consec_memes} > {max_consecutive_memes})")
        else:
            consec_memes = 0

        mp = shot.get("media_path")
        if not mp:
            issues.append(f"{sid}: отсутствует media_path")
            continue
        p = Path(mp)
        if not p.exists():
            p = Path(project_path).parent / mp
        if not p.exists():
            issues.append(f"{sid}: файл не найден ({mp})")
            continue

        data = p.read_bytes()
        if len(data) < 4096:
            warnings.append(f"{sid}: подозрительно маленький файл ({len(data)} байт)")
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen_hashes:
            issues.append(f"{sid}: дубликат изображения (совпадает с {seen_hashes[digest]})")
        else:
            seen_hashes[digest] = sid

        if p.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".avi"}:
            try:
                with Image.open(p) as im:
                    w, h = im.size
                if w < 300 or h < 200:
                    warnings.append(f"{sid}: низкое разрешение ({w}x{h})")
                ar = max(w / max(1, h), h / max(1, w))
                if ar > 3.2:
                    warnings.append(f"{sid}: экстремальные пропорции ({w}x{h})")
            except Exception as exc:
                issues.append(f"{sid}: битое изображение ({exc})")

    total = max(1, len(shots))
    ratio = meme_count / total
    if ratio > meme_ratio_max:
        warnings.append(f"Доля мемов {ratio:.0%} превышает лимит {meme_ratio_max:.0%}")

    sub_gaps = 0
    upper_words = 0
    if ass_path and Path(ass_path).exists():
        ass_text = Path(ass_path).read_text(encoding="utf-8")
        events = re.findall(r"^Dialogue: 1,([^,]+),([^,]+),Main,.*?,(.*)$", ass_text, flags=re.M)
        for i in range(len(events) - 1):
            if events[i][1] != events[i + 1][0]:
                sub_gaps += 1
        for _, _, raw_txt in events:
            plain = re.sub(r"\{[^}]*\}", "", raw_txt).strip()
            if plain != plain.lower():
                upper_words += 1
        if sub_gaps > 0:
            issues.append(f"Субтитры: найдено {sub_gaps} пустых промежутков (мигание)")
        if upper_words > 0:
            warnings.append(f"Субтитры: {upper_words} слов содержат заглавные буквы")

    return {
        "ok": len(issues) == 0,
        "shot_count": len(shots),
        "unique_assets": len(seen_hashes),
        "meme_count": meme_count,
        "meme_ratio": round(ratio, 3),
        "subtitle_gaps": sub_gaps,
        "issues": issues,
        "warnings": warnings,
    }
