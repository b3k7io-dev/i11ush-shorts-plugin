#!/usr/bin/env python3
"""Субтитры на разных языках для YouTube (дорожки CC) по таймингам ролика.

  python3 tools/make_subs.py projects/<проект>            # subs/<язык>.srt + subs/lines.txt (фразы по номерам)
  python3 tools/make_subs.py projects/<проект> --build    # subs/<код>.txt (перевод lines.txt) → subs/<код>.srt

Фразы режутся по . ! ? (и по запятой/8 словам в длинных). Тайминги — из out/words_final.json (шкала финального
ролика, с паузами под видео-мемы; пишет build_short.py). Старый проект без него:
`python3 tools/build_short.py projects/<проект> --timing` (без рендера).
Перевод: Claude пишет subs/<код>.txt — столько же строк, сколько в lines.txt, в том же порядке.
Дорожки заливает tools/youtube_upload.py (вместе с роликом или командой --i18n).
"""
import json, os, re, sys

def cues(ws):
    out, cur = [], []
    for w in ws:
        if w["w"].startswith("»"):          # пометки живых мемов из script.txt — не текст
            continue
        cur.append(w)
        end = re.search(r"[.!?…]$", w["w"]) or (len(cur) >= 6 and w["w"].endswith((",", ":", "—", ";"))) \
            or (len(cur) >= 14 and not re.fullmatch(r"[\d.,]+", w["w"]))
        if end:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [(c[0]["t"], c[-1]["end"], " ".join(w["w"] for w in c)) for c in out]

def ts(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

def srt(rows):
    return "".join(f"{i}\n{ts(a)} --> {ts(b)}\n{text}\n\n" for i, (a, b, text) in enumerate(rows, 1))

def main():
    proj = os.path.abspath(sys.argv[1])
    sub = os.path.join(proj, "subs")
    os.makedirs(sub, exist_ok=True)
    src = os.path.join(proj, "out/words_final.json")
    if not os.path.exists(src):
        src = os.path.join(proj, "out/words.json")
    rows = cues(json.load(open(src)))
    lang = json.load(open(os.path.join(proj, "config.json"))).get("lang", "ru") \
        if os.path.exists(os.path.join(proj, "config.json")) else "ru"
    if "--build" not in sys.argv:
        open(os.path.join(sub, f"{lang}.srt"), "w", encoding="utf-8").write(srt(rows))
        open(os.path.join(sub, "lines.txt"), "w", encoding="utf-8").write("\n".join(r[2] for r in rows) + "\n")
        print(f"{len(rows)} фраз → subs/{lang}.srt и subs/lines.txt")
        return
    for f in sorted(os.listdir(sub)):
        code = f[:-4]
        if not f.endswith(".txt") or code == "lines":
            continue
        lines = [l.strip() for l in open(os.path.join(sub, f), encoding="utf-8") if l.strip()]
        if len(lines) != len(rows):
            print(f"⚠️ {f}: {len(lines)} строк, а фраз {len(rows)} — пропускаю")
            continue
        open(os.path.join(sub, f"{code}.srt"), "w", encoding="utf-8").write(
            srt([(a, b, t) for (a, b, _), t in zip(rows, lines)]))
        print(f"✅ subs/{code}.srt")

if __name__ == "__main__":
    main()
