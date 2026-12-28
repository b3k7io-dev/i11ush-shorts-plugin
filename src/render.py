"""FFmpeg 9:16 renderer in @i11ush style (v2) with brighter blur, exact audio sync, and GitHub Actions fallback."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

from .align import load_style, probe_audio_duration


VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


def check_ffmpeg_available() -> Tuple[bool, str]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, "ffmpeg binary not found in PATH"
    try:
        out = subprocess.check_output([ffmpeg_bin, "-version"], text=True, stderr=subprocess.STDOUT)
        first = out.splitlines()[0] if out else "ffmpeg found"
        return True, first
    except Exception as exc:
        return False, str(exc)


def _is_vertical(media_path: Path) -> bool:
    if media_path.suffix.lower() in VIDEO_EXTS:
        try:
            out = subprocess.check_output(
                [
                    "ffprobe", "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=width,height",
                    "-of", "csv=s=x:p=0",
                    str(media_path),
                ],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            w, h = (int(x) for x in out.split("x"))
            return h > w * 1.15
        except Exception:
            return False
    try:
        with Image.open(media_path) as im:
            w, h = im.size
            return h > w * 1.15
    except Exception:
        return False


def _escape_filter_path(path: Path) -> str:
    s = str(path.resolve())
    return s.replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace("=", "\\=")


def _pick_motion_kind(shot: Dict, cfg: Dict) -> str:
    canvas = cfg["canvas"]
    if canvas.get("disable_zoompan_shake", False) or canvas.get("motion_mode", "smooth_alternate") == "static":
        return "static"
    # UI cards and reaction memes stay crisp/static more often
    if shot.get("kind") in ("prompt_mockup", "screenshot_ui"):
        return "static"
    raw_id = str(shot.get("id", "shot_001"))
    digits = "".join(ch for ch in raw_id if ch.isdigit())
    idx = (int(digits) - 1) if digits else 0
    pattern = ("zoom_in", "static", "zoom_out", "pan_lr")
    return pattern[idx % len(pattern)]


def _supersampled_motion_expr(motion: str, frames: int, zoom_end: float) -> Tuple[str, str, str]:
    fmax = max(1, frames - 1)
    dz = max(0.01, zoom_end - 1.0)
    if motion == "zoom_in":
        z = f"1.0+{dz:.4f}*(on/{fmax})"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif motion == "zoom_out":
        z = f"{zoom_end:.4f}-{dz:.4f}*(on/{fmax})"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif motion == "pan_lr":
        z = f"{zoom_end:.4f}"
        x = f"(iw-iw/zoom)*(on/{fmax})"
        y = "ih/2-(ih/zoom/2)"
    else:
        z = "1.0"
        x = "0"
        y = "0"
    return z, x, y


def _render_shot_clip(shot: Dict, out_clip: Path, cfg: Dict) -> Path:
    canvas = cfg["canvas"]
    cw, ch, fps = int(canvas["width"]), int(canvas["height"]), int(canvas.get("fps", 60))
    crf = int(canvas.get("video_crf", 16))
    ss = max(1, min(3, int(canvas.get("supersample_factor", 2))))
    split_top_h = int(round(ch * float(canvas["split_top_ratio"])))
    split_bot_h = ch - split_top_h
    blur_sigma = int(canvas.get("bottom_blur_sigma", 22))
    bot_bright = float(canvas.get("bottom_brightness", -0.05))
    bot_sat = float(canvas.get("bottom_saturation", 1.12))
    zoom_end = float(canvas.get("ken_burns_zoom_end", 1.06))

    media_path = Path(shot["media_path"])
    duration = max(0.35, float(shot["duration"]))
    frames = max(2, int(round(duration * fps)))
    vertical = _is_vertical(media_path) or shot.get("layout") == "full_bleed"
    is_video = media_path.suffix.lower() in VIDEO_EXTS
    motion = "static" if is_video else _pick_motion_kind(shot, cfg)
    z_expr, x_expr, y_expr = _supersampled_motion_expr(motion, frames, zoom_end)

    if vertical:
        if is_video:
            vf = (
                f"scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={cw}:{ch},fps={fps},setsar=1,format=yuv420p"
            )
            cmd = [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(media_path),
                "-t", f"{duration:.3f}", "-vf", vf,
                "-an", "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", str(crf),
                str(out_clip),
            ]
        else:
            if motion == "static" or zoom_end <= 1.001:
                vf = (
                    f"scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={cw}:{ch},fps={fps},setsar=1,format=yuv420p"
                )
            else:
                sw, sh = cw * ss, ch * ss
                vf = (
                    f"scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={sw}:{sh},"
                    f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={cw}x{ch}:fps={fps},"
                    f"setsar=1,format=yuv420p"
                )
            cmd = [
                "ffmpeg", "-y", "-loop", "1", "-i", str(media_path),
                "-t", f"{duration:.3f}", "-vf", vf,
                "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", str(crf),
                str(out_clip),
            ]
    else:
        # @i11ush signature 55% crisp top frame + 45% VIBRANT Gaussian-blurred bottom continuation
        if is_video:
            fc = (
                f"[0:v]split=2[top_src][bot_src];"
                f"[top_src]scale={cw}:{split_top_h}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={cw}:{split_top_h},setsar=1,fps={fps}[top];"
                f"[bot_src]scale={cw}:{split_bot_h}:force_original_aspect_ratio=increase,"
                f"crop={cw}:{split_bot_h},gblur=sigma={blur_sigma},"
                f"eq=brightness={bot_bright}:saturation={bot_sat},setsar=1,fps={fps}[bot];"
                f"[top][bot]vstack=inputs=2,format=yuv420p[v]"
            )
            cmd = [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(media_path),
                "-t", f"{duration:.3f}", "-filter_complex", fc,
                "-map", "[v]", "-an", "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", str(crf),
                str(out_clip),
            ]
        else:
            if motion == "static" or zoom_end <= 1.001:
                top_chain = (
                    f"[top_src]scale={cw}:{split_top_h}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={cw}:{split_top_h},setsar=1,fps={fps}[top];"
                )
            else:
                sw, sh = cw * ss, split_top_h * ss
                top_chain = (
                    f"[top_src]scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={sw}:{sh},"
                    f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={cw}x{split_top_h}:fps={fps},"
                    f"setsar=1[top];"
                )
            fc = (
                f"[0:v]split=2[top_src][bot_src];"
                f"{top_chain}"
                f"[bot_src]scale={cw}:{split_bot_h}:force_original_aspect_ratio=increase,"
                f"crop={cw}:{split_bot_h},gblur=sigma={blur_sigma},"
                f"eq=brightness={bot_bright}:saturation={bot_sat},setsar=1,fps={fps}[bot];"
                f"[top][bot]vstack=inputs=2,format=yuv420p[v]"
            )
            cmd = [
                "ffmpeg", "-y", "-loop", "1", "-i", str(media_path),
                "-t", f"{duration:.3f}", "-filter_complex", fc,
                "-map", "[v]", "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", str(crf),
                str(out_clip),
            ]

    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Shot render failed ({shot.get('id')}):\n{proc.stderr[-1000:]}")
    return out_clip


def trigger_github_actions_fallback(
    project_path: Path,
    ass_path: Optional[Path],
    audio_path: Optional[Path],
    output_name: str = "final_short.mp4",
    bundle_dir: Optional[Path] = None,
) -> Dict:
    bundle = bundle_dir or (project_path.parent / "gh-render-bundle")
    bundle_assets = bundle / "assets"
    bundle_assets.mkdir(parents=True, exist_ok=True)

    project = json.loads(project_path.read_text(encoding="utf-8"))
    for shot in project.get("shots", []):
        mp = shot.get("media_path")
        if mp and Path(mp).exists():
            src = Path(mp)
            dst = bundle_assets / src.name
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            shot["media_path"] = f"assets/{src.name}"

    (bundle / "project.json").write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    if ass_path and ass_path.exists():
        shutil.copy2(ass_path, bundle / "subtitles.ass")
    if audio_path and audio_path.exists():
        shutil.copy2(audio_path, bundle / f"voiceover{audio_path.suffix}")

    gh_bin = shutil.which("gh")
    triggered = False
    message = (
        f"FFmpeg недоступен локально. Подготовлен пакет для облачного рендера в `{bundle}`. "
        f"Загрузите папку в репозиторий и запустите workflow `render-short.yml`."
    )
    if gh_bin:
        try:
            subprocess.run(
                [
                    gh_bin, "workflow", "run", "render-short.yml",
                    "-f", f"project_dir={bundle.name}",
                    "-f", f"output_name={output_name}",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            triggered = True
            message = f"Запущен GitHub Actions workflow `render-short.yml` для `{bundle}`."
        except Exception as exc:
            message += f" (Автозапуск gh не удался: {exc})"

    return {"mode": "github_actions_fallback", "bundle_dir": str(bundle), "triggered": triggered, "message": message}


def render_project(
    project_path: Path,
    out_path: Path,
    ass_path: Optional[Path] = None,
    audio_path: Optional[Path] = None,
    style_cfg: Optional[Dict] = None,
    force_cloud: bool = False,
    force_local: bool = False,
) -> Dict:
    cfg = style_cfg or load_style()
    ok, info = check_ffmpeg_available()
    if (force_cloud and not force_local) or not ok:
        return trigger_github_actions_fallback(
            project_path=project_path,
            ass_path=ass_path,
            audio_path=audio_path,
            output_name=out_path.name,
        )

    project = json.loads(project_path.read_text(encoding="utf-8"))
    shots: List[Dict] = project.get("shots", [])
    if not shots:
        raise ValueError("project.json contains no shots to render.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="i11ush_render_") as tmp:
        tmp_dir = Path(tmp)
        clips: List[Path] = []
        for shot in shots:
            mp = shot.get("media_path")
            if not mp:
                raise FileNotFoundError(f"Shot {shot.get('id')} has no media_path. Run `fetch` first.")
            resolved = Path(mp)
            if not resolved.exists():
                resolved = project_path.parent / mp
            if not resolved.exists():
                raise FileNotFoundError(f"Media not found for {shot.get('id')}: {mp}")
            shot_copy = {**shot, "media_path": str(resolved)}
            clip_path = tmp_dir / f"{shot['id']}.mp4"
            _render_shot_clip(shot_copy, clip_path, cfg)
            clips.append(clip_path)

        concat_file = tmp_dir / "concat.txt"
        concat_file.write_text("\n".join(f"file '{c.as_posix()}'" for c in clips) + "\n", encoding="utf-8")

        raw_concat = tmp_dir / "raw_concat.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", str(raw_concat)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        # Pad video tail slightly so final audio syllable is NEVER clipped off
        vfilters: List[str] = ["tpad=stop_mode=clone:stop_duration=2.0"]
        if ass_path and ass_path.exists():
            safe_ass = tmp_dir / "subs.ass"
            shutil.copy2(ass_path, safe_ass)
            fonts_arg = ""
            plugin_fonts = Path(__file__).resolve().parent.parent / "fonts"
            if plugin_fonts.exists() and any(plugin_fonts.glob("*.ttf")):
                safe_fonts = tmp_dir / "fonts"
                safe_fonts.mkdir(exist_ok=True)
                for fp in plugin_fonts.glob("*.ttf"):
                    shutil.copy2(fp, safe_fonts / fp.name)
                fonts_arg = f":fontsdir='{_escape_filter_path(safe_fonts)}'"
            vfilters.append(f"ass='{_escape_filter_path(safe_ass)}'{fonts_arg}")

        cmd: List[str] = ["ffmpeg", "-y", "-i", str(raw_concat)]
        target_dur: Optional[float] = None
        if audio_path and audio_path.exists():
            cmd += ["-i", str(audio_path)]
            target_dur = probe_audio_duration(audio_path)

        cmd += [
            "-vf", ",".join(vfilters),
            "-c:v", "libx264", "-profile:v", "high", "-preset", "medium", "-crf", str(int(cfg["canvas"].get("video_crf", 16))),
            "-movflags", "+faststart", "-pix_fmt", "yuv420p",
        ]
        if target_dur is not None:
            cmd += ["-map", "0:v:0", "-map", "1:a:0", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-t", f"{target_dur:.3f}"]
        else:
            cmd += ["-an"]

        cmd.append(str(out_path))
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg final mux failed:\n{proc.stderr[-1500:]}")

    return {
        "mode": "local_ffmpeg",
        "ffmpeg": info,
        "output": str(out_path),
        "shots_rendered": len(shots),
        "duration_target": target_dur,
    }
