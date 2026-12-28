"""Word-level timestamp alignment (Groq Whisper API -> Whisper -> fallback) and ASS builder (v3.5).

Features:
- Groq Audio Transcriptions API (`whisper-large-v3-turbo`, word-level timestamps) when `GROQ_API_KEY` is set.
- Bundled Impact.ttf font + strictly lowercase letters + zero enter/exit animation.
- Realistic layered soft drop-shadow (Layer 0 blurred silhouette + Layer 1 crisp white text with thick black outline).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import requests  # type: ignore
except ImportError:
    requests = None


DEFAULT_STYLE_PATH = Path(__file__).resolve().parent.parent / "config" / "style_i11ush.json"


def load_style(style_path: Optional[Path] = None) -> Dict:
    path = style_path or DEFAULT_STYLE_PATH
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def probe_audio_duration(audio_path: Path) -> float:
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if out:
            return max(0.5, float(out))
    except Exception:
        pass

    if audio_path.suffix.lower() == ".wav":
        import wave
        with wave.open(str(audio_path), "rb") as wf:
            return max(0.5, wf.getnframes() / float(wf.getframerate()))
    raise RuntimeError(
        "Не удалось определить длительность аудио (ffprobe недоступен и файл не WAV). "
        "Укажите --duration вручную или передайте WAV."
    )


def tokenize_script(script_text: str) -> List[str]:
    cleaned = re.sub(r"\[[^\]]*\]", " ", script_text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return [tok for tok in cleaned.split(" ") if tok.strip()] if cleaned else []


def _word_weight(token: str) -> float:
    letters = re.sub(r"[^\wА-Яа-яЁё]", "", token)
    base = max(1.6, float(len(letters)) * 0.72 + 1.0)
    if token.endswith((".", "!", "?", "…")):
        base += 2.6
    elif token.endswith((",", ";", ":", "—", "-")):
        base += 1.3
    return base


def align_proportional(tokens: List[str], duration: float) -> List[Dict]:
    if not tokens:
        return []
    lead_in = min(0.12, duration * 0.02)
    tail_out = min(0.15, duration * 0.02)
    usable = max(0.3, duration - lead_in - tail_out)

    weights = [_word_weight(t) for t in tokens]
    total_w = sum(weights)
    cursor = lead_in
    words: List[Dict] = []
    for tok, w in zip(tokens, weights):
        seg = usable * (w / total_w)
        pause = 0.0
        if tok.endswith((".", "!", "?")):
            pause = min(0.16, seg * 0.22)
        elif tok.endswith((",", ";", ":")):
            pause = min(0.08, seg * 0.14)
        start = round(cursor, 3)
        end = round(cursor + max(0.09, seg - pause), 3)
        words.append({"word": tok, "start": start, "end": end})
        cursor += seg
    if words:
        words[-1]["end"] = round(min(duration, max(words[-1]["end"], duration - 0.04)), 3)
    return words


def try_groq_align(
    audio_path: Path,
    language: str = "ru",
    model: str = "whisper-large-v3-turbo",
    api_url: str = "https://api.groq.com/openai/v1/audio/transcriptions",
    prompt: str = "",
) -> Optional[List[Dict]]:
    """Call Groq Whisper API to obtain accurate word-level timestamps."""
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key or requests is None or not audio_path.exists():
        return None
    try:
        headers = {"Authorization": f"Bearer {api_key}"}
        data = [
            ("model", model),
            ("language", language),
            ("response_format", "verbose_json"),
            ("timestamp_granularities[]", "word"),
            ("timestamp_granularities[]", "segment"),
        ]
        if prompt:
            data.append(("prompt", prompt[:400]))
        with open(audio_path, "rb") as fh:
            files = {"file": (audio_path.name, fh, "application/octet-stream")}
            resp = requests.post(api_url, headers=headers, data=data, files=files, timeout=60)
        resp.raise_for_status()
        payload = resp.json()
        raw_words = payload.get("words") or []
        out: List[Dict] = []
        for w in raw_words:
            tok = str(w.get("word", "")).strip()
            if tok and "start" in w and "end" in w:
                out.append({
                    "word": tok,
                    "start": round(float(w["start"]), 3),
                    "end": round(float(w["end"]), 3),
                })
        return out if out else None
    except Exception:
        return None


def try_whisper_align(audio_path: Path, language: str = "ru", model_size: str = "small") -> Optional[List[Dict]]:
    try:
        from faster_whisper import WhisperModel  # type: ignore
        model = WhisperModel(model_size, compute_type="int8")
        segments, _ = model.transcribe(str(audio_path), language=language, word_timestamps=True)
        out: List[Dict] = []
        for seg in segments:
            for w in seg.words or []:
                word = w.word.strip()
                if word:
                    out.append({"word": word, "start": round(float(w.start), 3), "end": round(float(w.end), 3)})
        if out:
            return out
    except Exception:
        pass

    try:
        import whisper  # type: ignore
        model = whisper.load_model(model_size)
        result = model.transcribe(str(audio_path), language=language, word_timestamps=True)
        out = []
        for seg in result.get("segments", []):
            for w in seg.get("words", []):
                word = str(w.get("word", "")).strip()
                if word:
                    out.append({"word": word, "start": round(float(w["start"]), 3), "end": round(float(w["end"]), 3)})
        if out:
            return out
    except Exception:
        pass

    return None


def align_script_to_audio(
    script_text: str,
    audio_path: Optional[Path] = None,
    duration: Optional[float] = None,
    language: str = "ru",
    use_whisper: bool = True,
    use_groq: bool = True,
) -> Tuple[List[Dict], str]:
    """Return (word_timings, method_used). Priority: Groq API -> local Whisper -> proportional fallback."""
    cfg = load_style()
    t_cfg = cfg.get("transcription", {})

    if use_groq and audio_path and audio_path.exists():
        groq_words = try_groq_align(
            audio_path=audio_path,
            language=language or t_cfg.get("language", "ru"),
            model=t_cfg.get("groq_model", "whisper-large-v3-turbo"),
            api_url=t_cfg.get("groq_api_url", "https://api.groq.com/openai/v1/audio/transcriptions"),
            prompt=script_text,
        )
        if groq_words:
            return groq_words, "groq_whisper_api"

    if use_whisper and audio_path and audio_path.exists():
        whisper_words = try_whisper_align(audio_path, language=language)
        if whisper_words:
            return whisper_words, "local_whisper"

    tokens = tokenize_script(script_text)
    if duration is None:
        if audio_path and audio_path.exists():
            duration = probe_audio_duration(audio_path)
        else:
            duration = max(4.0, len(tokens) / 2.45)

    return align_proportional(tokens, duration), "proportional_fallback"


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs == 100:
        cs = 0
        s += 1
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def generate_ass_subtitles(
    words: List[Dict],
    output_path: Path,
    style_cfg: Optional[Dict] = None,
    watermark_text: Optional[str] = None,
) -> Path:
    cfg = style_cfg or load_style()
    canvas = cfg["canvas"]
    sub = cfg["subtitles"]
    wm = cfg.get("watermark", {})

    w, h = canvas["width"], canvas["height"]
    pos_x = int(w * sub.get("position_x_ratio", 0.50))
    pos_y = int(h * sub.get("position_y_ratio", 0.57))
    anim_mode = str(sub.get("animation_mode", "none")).lower()
    force_lower = bool(sub.get("force_lowercase", True))
    pop_start = int(sub.get("pop_scale_start", 100))
    pop_ms = int(sub.get("pop_duration_ms", 0))

    font_name = sub.get("font_name", "Impact")
    font_size = int(sub.get("font_size", 168))
    primary = sub.get("primary_color_ass", "&H00FFFFFF")
    outline = sub.get("outline_color_ass", "&H00000000")
    outline_w = int(sub.get("outline_width", 16))
    shadow = int(sub.get("shadow_depth", 0))
    bold = int(sub.get("bold", 0))
    spacing = int(sub.get("spacing", -2))

    # Realistic layered soft drop-shadow matching @i11ush screenshot
    ss = sub.get("soft_shadow", {})
    ss_enabled = bool(ss.get("enabled", True))
    ss_dx = int(ss.get("offset_x", 0))
    ss_dy = int(ss.get("offset_y", 10))
    ss_blur = int(ss.get("blur", 10))
    ss_alpha = str(ss.get("alpha_hex", "68"))
    ss_outline = int(ss.get("extra_outline", outline_w + 2))

    wm_text = watermark_text if watermark_text is not None else (wm.get("text", "") if wm.get("enabled") else "")
    wm_y = int(h * wm.get("position_y_ratio", 0.80))
    wm_size = int(wm.get("font_size", 44))
    wm_alpha = max(0, min(255, int(round((1.0 - float(wm.get("opacity", 0.45))) * 255))))
    wm_color = f"&H{wm_alpha:02X}FFFFFF"

    header = f"""[Script Info]
Title: i11ush-style Shorts Subtitles (v3.5 Impact + Soft Shadow)
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: SoftShadow,{font_name},{font_size},&H{ss_alpha}000000,&H{ss_alpha}000000,&H{ss_alpha}000000,&H00000000,{bold},0,0,0,100,100,{spacing},0,1,{ss_outline},0,5,40,40,40,1
Style: Main,{font_name},{font_size},{primary},{primary},{outline},&H00000000,{bold},0,0,0,100,100,{spacing},0,1,{outline_w},{shadow},5,40,40,40,1
Style: Watermark,{font_name},{wm_size},{wm_color},{wm_color},&HAA000000,&H00000000,0,0,0,0,100,100,2,0,1,2,0,5,40,40,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: List[str] = [header.strip()]
    continuous = bool(sub.get("continuous_subtitles", True))

    # Pre-filter valid words and compute gapless centisecond timings so text NEVER blinks out
    cleaned_words: List[Tuple[str, int, int]] = []
    for item in words:
        raw_word = str(item["word"]).strip()
        if not raw_word:
            continue
        if force_lower:
            raw_word = raw_word.lower()
        s_cs = max(0, int(round(float(item["start"]) * 100)))
        e_cs = max(s_cs + 8, int(round(float(item["end"]) * 100)))
        cleaned_words.append((raw_word, s_cs, e_cs))

    if continuous and cleaned_words:
        bridged: List[Tuple[str, int, int]] = []
        for idx, (rw, s_cs, e_cs) in enumerate(cleaned_words):
            if idx == 0:
                s_cs = 0  # show first word immediately from frame 0
            if idx < len(cleaned_words) - 1:
                next_s_cs = cleaned_words[idx + 1][1]
                # Guarantee zero gap and strictly positive duration
                e_cs = max(s_cs + 1, next_s_cs)
                # Keep next word's start aligned exactly with this word's end
                cleaned_words[idx + 1] = (cleaned_words[idx + 1][0], e_cs, max(e_cs + 8, cleaned_words[idx + 1][2]))
            bridged.append((rw, s_cs, e_cs))
        cleaned_words = bridged

    for raw_word, s_cs, e_cs in cleaned_words:
        start = _fmt_ass_time(s_cs / 100.0)
        end = _fmt_ass_time(e_cs / 100.0)
        text = _escape_ass(raw_word)

        # Auto-fit long words (e.g., "азиатско-тихоокеанского") so they NEVER clip outside 1080px
        word_fs = font_size
        if bool(sub.get("auto_fit_long_words", True)):
            max_w = int(sub.get("max_text_width_px", 940))
            # Impact Cyrillic average glyph width ~0.48 * font_size + outline
            est_w = len(raw_word) * font_size * 0.50 + outline_w * 2
            if est_w > max_w and len(raw_word) > 0:
                word_fs = max(72, int(font_size * (max_w / est_w)))
        fs_tag = f"\\fs{word_fs}" if word_fs != font_size else ""

        if ss_enabled:
            sx, sy = pos_x + ss_dx, pos_y + ss_dy
            lines.append(
                f"Dialogue: 0,{start},{end},SoftShadow,,0,0,0,,{{\\an5\\pos({sx},{sy}){fs_tag}\\blur{ss_blur}}}{text}"
            )

        if anim_mode == "pop" and pop_ms > 0 and pop_start != 100:
            override = (
                f"{{\\an5\\pos({pos_x},{pos_y}){fs_tag}"
                f"\\fscx{pop_start}\\fscy{pop_start}"
                f"\\t(0,{pop_ms},\\fscx100\\fscy100)}}"
            )
        else:
            override = f"{{\\an5\\pos({pos_x},{pos_y}){fs_tag}}}"
        lines.append(f"Dialogue: 1,{start},{end},Main,,0,0,0,,{override}{text}")

    if wm_text and words:
        total_end = _fmt_ass_time(float(words[-1]["end"]) + 0.2)
        wm_esc = _escape_ass(wm_text.lower() if force_lower else wm_text)
        lines.append(
            f"Dialogue: 0,0:00:00.00,{total_end},Watermark,,0,0,0,,{{\\an5\\pos({pos_x},{wm_y})}}{wm_esc}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path
