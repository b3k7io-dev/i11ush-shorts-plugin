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
