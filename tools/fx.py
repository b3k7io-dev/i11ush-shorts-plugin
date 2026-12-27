"""Монтажные эффекты для tools/build_short.py: фразовые субтитры с плашкой, движение камеры, свайп."""
import os, re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

IS_NUM = re.compile(r"\d|[$€₽%]")

def ease_back(x):
    """0→1 с лёгким перелётом — «пружинка» при появлении."""
    x = min(1.0, max(0.0, x)) - 1
    return 1 + 2.2 * x ** 3 + 1.2 * x ** 2

def ease_out(x):
    return 1 - (1 - min(1.0, max(0.0, x))) ** 3

def group_phrases(ws, cfg):
    """Режет слова на фразы по 2–3 слова: по знакам препинания, длине и паузам."""
    groups, cur = [], []
    for i, w in enumerate(ws):
        if w["w"].startswith("»"):
            continue
        chars = sum(len(ws[j]["w"]) + 1 for j in cur) + len(w["w"])
        if cur and (len(cur) >= cfg["phrase_words"] or chars > cfg["phrase_chars"] or w["t"] - ws[cur[-1]]["end"] > 0.45):
            groups.append(cur)
            cur = []
        cur.append(i)
        if w["w"][-1:] in ".,!?:;…—»\"":
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups

def phrase_imgs(ws, g, font, cfg, max_w):
    """Картинки фразы для каждого активного слова: активное — в жёлтой плашке, цифры и *выделенные* — жёлтые."""
    st, acc = round(cfg["caption_stroke"] * 0.8), tuple(cfg["accent"])
    txt = [ws[i]["w"].upper() if cfg["caption_upper"] else ws[i]["w"] for i in g]
    space = font.getlength(" ")
    wd = [font.getlength(t) for t in txt]
    asc, desc = font.getmetrics()
    lh = asc + desc
    # раскладка в 1–2 строки
    lines, cur, cw = [], [], 0
    for k, w_ in enumerate(wd):
        if cur and cw + space + w_ > max_w:
            lines.append(cur)
            cur, cw = [], 0
        cw += (space if cur else 0) + w_
        cur.append(k)
    lines.append(cur)
    pad = 40
    W_ = int(max(sum(wd[k] for k in ln) + space * (len(ln) - 1) for ln in lines)) + pad * 2
    H_ = int(lh * len(lines) * 1.05) + pad * 2
    pos = {}
    for li, ln in enumerate(lines):
        lw = sum(wd[k] for k in ln) + space * (len(ln) - 1)
        x = (W_ - lw) / 2
        for k in ln:
            pos[k] = (x, pad + li * lh * 1.05)
            x += wd[k] + space
    out = []
    for a in range(len(g)):
        im = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        for k, t in enumerate(txt):
            if k != a:
                ImageDraw.Draw(sh).text((pos[k][0] + 4, pos[k][1] + 7), t, font=font, fill=(0, 0, 0, 160),
                                        stroke_width=st, stroke_fill=(0, 0, 0, 160))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(6)))
        d = ImageDraw.Draw(im)
        x, y = pos[a]
        d.rounded_rectangle((x - 16, y - 4, x + wd[a] + 16, y + lh + 2), radius=18, fill=acc + (255,))
        for k, t in enumerate(txt):
            if k == a:
                d.text(pos[k], t, font=font, fill=(0, 0, 0, 255))
            else:
                hl = ws[g[k]].get("hl") or IS_NUM.search(t)
                d.text(pos[k], t, font=font, fill=(acc if hl else (255, 255, 255)) + (255,),
                       stroke_width=st, stroke_fill=(0, 0, 0, 255))
        out.append(im)
    return out

def build_captions(ws, cfg):
    """Список (начало, конец, [(время_слова, картинка)…]) для фразового режима."""
    font = ImageFont.truetype(os.path.join(ROOT, cfg["caption_font"]), cfg["phrase_size"])
    try:
        font.set_variation_by_axes([cfg["caption_weight"]])
    except Exception:
        pass
    groups = group_phrases(ws, cfg)
    caps = []
    for n, g in enumerate(groups):
        t0 = ws[g[0]]["t"]
        nxt = ws[groups[n + 1][0]]["t"] if n + 1 < len(groups) else 1e9
        t1 = ws[g[-1]]["end"] + 0.3
        t1 = nxt if nxt - t1 < 0.4 else t1              # короткий зазор — держим фразу до следующей, без мигания
        imgs = phrase_imgs(ws, g, font, cfg, cfg["w"] - 140)
        caps.append((t0, min(t1, nxt), [(ws[i]["t"], im) for i, im in zip(g, imgs)]))
    return caps

def caption_frame(caps, t, ci):
    """Картинка субтитра на момент t с анимацией появления/исчезновения. ci — текущий индекс (растёт)."""
    while ci + 1 < len(caps) and caps[ci + 1][0] <= t:
        ci += 1
    if not caps or not (caps[ci][0] <= t < caps[ci][1]):
        return None, ci, 0
    t0, t1, ims = caps[ci]
    im = ims[0][1]
    for tw, im_ in ims:
        if tw <= t:
            im = im_
    age, left = t - t0, t1 - t
    s = 0.78 + 0.22 * ease_back(age / 0.16)
    alpha = min(1.0, age / 0.07, left / 0.08)
    dy = round(26 * (1 - ease_out(age / 0.16)))
    if s < 0.999 or s > 1.001:
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.BILINEAR)
    if alpha < 0.999:
        a = im.getchannel("A").point(lambda v: int(v * alpha))
        im = im.copy()
        im.putalpha(a)
    return im, ci, dy

def move_frame(fr, W, MH, prog, age, fx, kind, cfg, beat=0.0):
    """Движение камеры внутри плана + наезд на склейке + тряска + наезд-в-точку (!focus) + удар на цифре (beat)."""
    zoom = cfg["zoom"]
    focus = next((m[7:] for m in fx.split() if m.startswith("!focus=")), None)
    if focus:                                          # !focus=x,y — плавный сильный наезд в точку (цена на скрине, лицо)
        fx_, fy_ = (float(v) for v in focus.split(","))
        z = (1 + 0.45 * ease_out(prog * 1.6)) * (1 + beat)
        cw, ch = W / z, MH / z
        x0 = min(max(fx_ * W - cw / 2, 0), W - cw)
        y0 = min(max(fy_ * MH - ch / 2, 0), MH - ch)
        fr = fr.resize((W, MH), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        return fr.convert("L").convert("RGB") if "!bw" in fx else fr
    if kind in ("in", "out"):
        z = 1 + zoom * (prog if kind == "in" else 1 - prog)
        ox = 0.0
    else:
        z = 1 + max(zoom, 0.06)
        m = (W - W / z) / 2
        ox = m * (1 - 2 * prog) * (1 if kind == "left" else -1)
    punch = 0.22 if "!zoom" in fx else cfg["punch"]
    z *= 1 + punch * (1 - ease_out(age / (0.28 if "!zoom" in fx else 0.2)))
    z *= 1 + beat
    oy = 0.0
    if "!shake" in fx and age < 0.45:
        k = 1 - age / 0.45
        ox += 22 * k * np.sin(age * 90)
        oy += 16 * k * np.cos(age * 70)
        z = max(z, 1.05)
    if z >= 1.001:
        cw, ch = W / z, MH / z
        x0 = min(max((W - cw) / 2 + ox, 0), W - cw)
        y0 = min(max((MH - ch) / 2 + oy, 0), MH - ch)
        fr = fr.resize((W, MH), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
    return fr.convert("L").convert("RGB") if "!bw" in fx else fr      # !bw — чёрно-белый план (вопрос, «причина?»)

_stk = {}

def sticker(ch, size):
    """Эмодзи-стикер (❓ ❌ ✅ 💰 🔥 …) с белой обводкой и тенью, как наклейки у i11ush."""
    key = (ch, size)
    if key not in _stk:
        f = ImageFont.truetype("/System/Library/Fonts/Apple Color Emoji.ttc", 160)
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((100, 100), ch, font=f, anchor="mm", embedded_color=True)
        im = im.crop(im.getbbox() or (0, 0, 200, 200)).resize((size, size), Image.LANCZOS)
        pad = 24
        out = Image.new("RGBA", (size + 2 * pad, size + 2 * pad), (0, 0, 0, 0))
        a = im.getchannel("A").point(lambda v: 255 if v > 40 else 0)
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        sh.paste((0, 0, 0, 140), (pad + 6, pad + 12), a)
        out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(8)))
        ring = Image.new("L", out.size, 0)
        ring.paste(a, (pad, pad))
        ring = ring.filter(ImageFilter.MaxFilter(13))
        white = Image.new("RGBA", out.size, (255, 255, 255, 255))
        out.paste(white, (0, 0), ring)
        out.alpha_composite(im, (pad, pad))
        _stk[key] = out
    return _stk[key]

def sticker_frame(ch, age, size, life):
    """Стикер в момент age: пружинный «поп», лёгкое покачивание, быстрое исчезновение в конце life."""
    if age < 0 or age > life:
        return None
    s = max(0.05, ease_back(age / 0.22))
    im = sticker(ch, size)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.BILINEAR)
    im = im.rotate(6 * np.sin(age * 7), resample=Image.BILINEAR, expand=True)
    left = life - age
    if left < 0.1:
        a = im.getchannel("A").point(lambda v: int(v * left / 0.1))
        im.putalpha(a)
    return im

def smear(fr, k=10):
    """Горизонтальный смаз для свайпа."""
    return fr.resize((max(1, fr.width // k), fr.height), Image.BILINEAR).resize(fr.size, Image.BILINEAR)
