---
name: i11ush-shorts-plugin
description: 'Генерирует вертикальные ролики 9:16 в стиле @i11ush. ОБЯЗАТЕЛЬНО требует vision-агента: проверяет каждое скачанное фото до рендера (не пихает рандом) и итоговое видео после рендера, держит баланс мемов 20–40%, использует Groq Whisper API для точных таймингов, встроенный Impact.ttf (строчные, мягкая тень, без анимации) и рендер через FFmpeg / GitHub Actions.'
---

# i11ush Shorts Generator — протокол работы ИИ-агента (v3.6)

## Шаг 0. ОБЯЗАТЕЛЬНАЯ проверка зрения (Vision Gate)
- **Если агент НЕ поддерживает зрение (text-only)** — **НЕ запускай пайплайн**. Сразу напиши пользователю:
  > *«Этот плагин требует ИИ-агента с поддержкой зрения (vision), чтобы проверять скачанные фото и контрольные кадры готового видео. Текущая модель не видит изображения — переключитесь на vision-агента.»*

## Главное правило №1 — ТОЛЬКО проверенные реальные фото и баланс мемов
- Бери реальные фото, мемы, скриншоты и короткие нарезки с **Google / Imgflip / YouTube (`yt-dlp`)**.
- Стоковые сайты строго запрещены (`shutterstock`, `gettyimages`, `istockphoto`, `alamy`, `dreamstime`, `123rf`, `depositphotos`, `vecteezy`, `pexels`, `pixabay`, `unsplash`, `pond5`, `storyblocks`, `freepik`).
- **Не пихай рандомные фото подряд!** Перед рендером **открой КАЖДЫЙ скачанный файл своим зрением** и сверь его с фразой `phrase` в `project.json`:
  - Есть водяной знак стока, мусор, обрезка или не по теме → **удали и переищи**.
- **Баланс мемов («часто, но не слишком»)**: держи долю `meme_reaction` строго в диапазоне **20–40%** (цель **~30%**) и **не ставь больше 2 мемов подряд**. Остальное — реальные фото сущностей, скриншоты/уведомления и футажи.

## Шаг 1. Опрос и сценарий
1. Спроси категорию: **Новости**, **ИИ** или **Приколы** (либо свою тему) и наличие готовых `script.txt` + `voiceover.mp3/wav`.
2. Если сценария нет — найди актуальные факты и напиши текст в стиле `@i11ush` (45–80 с: резкий хук → ироничный контекст → 2–3 эскалирующих примера → панчлайн).

## Шаг 2. Точная транскрипция и тайминги (Groq Whisper API)
```bash
python3 -m src.cli align --script workspace/script.txt --audio workspace/voiceover.mp3 --out workspace/words.json --ass workspace/subtitles.ass
```
- При заданном `GROQ_API_KEY` автоматически вызывается **Groq Whisper API (`whisper-large-v3-turbo`)** с `timestamp_granularities[]=word` для сверхточных пословных таймингов.
- Резервная цепочка: `faster-whisper` → `openai-whisper` → `proportional_fallback`.
- Оформление субтитров: встроенный **`fonts/Impact.ttf`**, **всегда строчные буквы**, `font_size: 168`, `outline_width: 16`, `spacing: -2`, **мягкая двухслойная тень** (`SoftShadow`: `\blur10`, сдвиг `+10px` вниз), позиция `y = 57%`, **без анимации** входа/выхода.

## Шаг 3. Планирование, загрузка и ПОКАДРОВАЯ проверка фото
```bash
python3 -m src.cli plan --words workspace/words.json --category "ИИ" --out workspace/project.json
python3 -m src.cli fetch --project workspace/project.json --assets workspace/assets
```
- Сверь **каждый** кадр в `workspace/assets/` со своей фразой (vision-проверка), проверь долю мемов (`20–40%`, не больше 2 подряд) и отсутствие повторов подряд.

## Шаг 4. Рендер (FFmpeg или GitHub Actions)
```bash
python3 -m src.cli render --project workspace/project.json --ass workspace/subtitles.ass --audio workspace/voiceover.mp3 --out workspace/final_short.mp4
```

## Шаг 5. ОБЯЗАТЕЛЬНАЯ самопроверка итогового видео
```bash
python3 -m src.cli verify --video workspace/final_short.mp4 --audio workspace/voiceover.mp3
```
1. Проверь JSON-отчёт (`1080×1920`, `30 fps`, совпадение длительности с озвучкой, `issues == []`).
2. **Обязательно открой созданную контрольную полосу `*_qa_sheet.png` своим зрением** и проверь кадры, нижний блюр, субтитры и отсутствие багов.
3. Если нашёл ошибку — исправь (ассет, тайминг или конфиг), перерендери и повтори `verify`!
