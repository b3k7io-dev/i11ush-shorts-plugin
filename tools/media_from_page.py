#!/usr/bin/env python3
"""Достаёт картинки и видео из присланного материала (статья, новость, пост).

  python3 tools/media_from_page.py <url>                       # показать, что нашлось
  python3 tools/media_from_page.py <url> --save projects/<проект>  # скачать картинки в media/src_XX.jpg

Находит: картинки статьи (og:image и <img>), встроенные видео (YouTube, Vimeo, прямые mp4/webm, ссылки на X/Twitter, Telegram).
Видео отсюда режутся на вставки через tools/cut_clip.py.
"""
import html, os, re, sys, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/124 Safari/537.36"}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()

def main():
    url = sys.argv[1]
    page = get(url).decode("utf-8", "ignore")
    absu = lambda u: urllib.parse.urljoin(url, html.unescape(u))
    imgs = re.findall(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', page)
    imgs += re.findall(r'<img[^>]+(?:data-src|src)="([^"]+\.(?:jpe?g|png|webp)[^"]*)"', page, re.I)
    vids = re.findall(r'(?:youtube\.com/embed/|youtu\.be/|youtube\.com/watch\?v=)([\w-]{11})', page)
    vids = [f"https://www.youtube.com/watch?v={v}" for v in dict.fromkeys(vids)]
    vids += re.findall(r'https?://(?:www\.)?(?:x|twitter)\.com/\w+/status/\d+', page)
    vids += re.findall(r'https?://player\.vimeo\.com/video/\d+', page)
    vids += re.findall(r'https?://t\.me/[\w]+/\d+', page)
    vids += [absu(v) for v in re.findall(r'(?:src|href)="([^"]+\.(?:mp4|webm|mov)[^"]*)"', page, re.I)]
    imgs = list(dict.fromkeys(absu(i) for i in imgs if "avatar" not in i and "logo" not in i.lower()))
    vids = list(dict.fromkeys(vids))
    print(f"Картинок: {len(imgs)}")
    for i in imgs:
        print("  IMG", i)
    print(f"Видео: {len(vids)}")
    for v in vids:
        print("  VID", v)
    if "--save" in sys.argv:
        media = os.path.join(sys.argv[sys.argv.index("--save") + 1], "media")
        os.makedirs(media, exist_ok=True)
        n = 0
        for i in imgs:
            try:
                data = get(i)
            except Exception as e:
                print("  пропуск", i, e)
                continue
            if len(data) < 15000:          # иконки и пиксели не нужны
                continue
            n += 1
            ext = ".png" if ".png" in i.lower() else ".jpg"
            open(os.path.join(media, f"src_{n:02d}{ext}"), "wb").write(data)
        print(f"Сохранено картинок: {n} → {media}/src_XX")

if __name__ == "__main__":
    main()
