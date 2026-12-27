#!/usr/bin/env python3
"""Вырезает короткую видео-вставку (без звука) из ссылки или файла — для media/ проекта.

  python3 tools/cut_clip.py <url или файл> <старт_сек> <длина_сек> <куда.mp4>
  python3 tools/cut_clip.py --search "<запрос>" [N]      # найти видео на YouTube (id, длина, название)
  python3 tools/cut_clip.py --scenes <url|файл> <N> <media/v_имя> [старт] [длина]
                                                        # скачать кусок (по умолч. 0–180 сек), найти склейки сцен
                                                        # и нарезать N разных клипов по 2 сек: v_имя_01.mp4…
                                                        # + v_имя_sheet.jpg (первые кадры) — посмотри и выкинь лишнее

Ссылки: YouTube, X/Twitter, Vimeo, Telegram, TikTok — всё, что умеет yt-dlp. Скачивается только нужный кусок.
Результат: 1080 по ширине, 30 fps, без звука — движок сам растянет/обрежет по длине плана.
Вставку называй v_XX.mp4. Бери 1.5–3 сек самого выразительного момента.
"""
import os, re, subprocess, sys, tempfile

FF, YT = "/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/yt-dlp"

def fetch(src, start, dur, keep_audio=False):
    """Скачивает кусок ссылки во временный файл; возвращает (файл, сдвиг старта внутри него)."""
    if os.path.exists(src):
        return src, start
    tmp = os.path.join(tempfile.mkdtemp(), "clip.mp4")
    subprocess.run([YT, "-q", "--no-warnings", "--ffmpeg-location", FF, "-f", ("bv*[height<=1080]+ba/b" if keep_audio else "bv*[height<=1080][ext=mp4]/bv*[height<=1080]/b"),
                    "--download-sections", f"*{max(0, start - 1)}-{start + dur + 1}", "--force-keyframes-at-cuts",
                    "-o", tmp, src], check=True)
    return tmp, min(start, 1.0)       # скачан кусок с запасом в 1 сек слева

def scenes(src, n, base, start=0.0, dur=180.0):
    """Нарезает n разных 2-секундных клипов по началам сцен — видео-ряд без повторов из одного исходника."""
    tmp, off = fetch(src, start, dur)
    log = subprocess.run([FF, "-v", "info", "-ss", str(off), "-t", str(dur), "-i", tmp, "-an", "-vf",
                          "select='gt(scene,0.3)',showinfo", "-f", "null", "-"], capture_output=True, text=True).stderr
    cuts = [0.0] + [float(x) for x in re.findall(r"pts_time:([\d.]+)", log)]
    total = float(subprocess.check_output([FF.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
                                           "format=duration", "-of", "csv=p=0", tmp]).decode()) - off
    limit = min(total, dur) - 2.2
    grid = [k * 2.0 for k in range(int(limit // 2.0) + 1)]          # мало склеек — добираем сеткой каждые 2 сек
    sc = sorted({round(c + 0.3, 1) for c in cuts if c + 0.3 <= limit})   # начала сцен — в приоритете
    if len(sc) < n:
        sc += [g for g in grid if all(abs(g - c) >= 1.8 for c in sc)]
    cands, picks = sorted(sc), []
    for c in cands:                                             # планы не пересекаются: шаг ≥ 1,8 сек
        if not picks or c - picks[-1] >= 1.8:
            picks.append(c)
    if len(picks) > n:
        picks = [picks[round(k * (len(picks) - 1) / max(1, n - 1))] for k in range(n)]
    os.makedirs(os.path.dirname(os.path.abspath(base)), exist_ok=True)
    outs = []
    for k, t in enumerate(picks, 1):
        out = f"{base}_{k:02d}.mp4"
        subprocess.run([FF, "-v", "error", "-y", "-ss", f"{off + t:.2f}", "-i", tmp, "-t", "2", "-an",
                        "-vf", "fps=30,scale=1080:-2", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", out], check=True)
        outs.append(out)
        print(f"  {os.path.basename(out)}  с {t:.1f} сек")
    args = sum([["-i", o] for o in outs], [])
    cols = min(6, len(outs))
    subprocess.run([FF, "-v", "error", "-y"] + args + ["-filter_complex",
                    "".join(f"[{i}:v]scale=240:300:force_original_aspect_ratio=increase,crop=240:300[s{i}];" for i in range(len(outs))) +
                    ("".join(f"[s{i}]" for i in range(len(outs))) +
                     f"xstack=inputs={len(outs)}:layout=" + "|".join(f"{(i % cols) * 240}_{(i // cols) * 300}" for i in range(len(outs))) +
                     (":fill=black" if len(outs) % cols else "") if len(outs) > 1 else "[s0]null"),
                    "-frames:v", "1", f"{base}_sheet.jpg"], check=True)
    print("Миниатюры:", f"{base}_sheet.jpg")

def main():
    if sys.argv[1] == "--scenes":
        a = sys.argv[2:]
        scenes(a[0], int(a[1]), a[2], *(float(x) for x in a[3:5]))
        return
    if sys.argv[1] == "--search":
        n = sys.argv[3] if len(sys.argv) > 3 else "8"
        subprocess.run([YT, f"ytsearch{n}:{sys.argv[2]}", "--flat-playlist", "--print",
                        "%(id)s | %(duration_string)s | %(title)s"], check=True)
        return
    keep_audio = "--keep-audio" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--keep-audio"]
    src, start, dur, out = args[0], float(args[1]), float(args[2]), args[3]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp, start = fetch(src, start, dur, keep_audio)
    subprocess.run([FF, "-v", "error", "-y", "-ss", str(start), "-i", tmp, "-t", str(dur)] + (["-c:a", "aac"] if keep_audio else ["-an"]) + [
                    "-vf", "fps=30,scale=1080:-2", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", out], check=True)
    print("Готово:", out)

if __name__ == "__main__":
    main()
