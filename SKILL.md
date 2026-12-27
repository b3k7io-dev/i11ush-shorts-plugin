---
name: i11ush-shorts-plugin
description: 'Генерирует вертикальные ролики 9:16 в стиле @i11ush (v1.0.3). С vision-агентом проверяет каждое фото до рендера и контрольный лист после рендера; если агент БЕЗ зрения (text-only) — ОБЯЗАТЕЛЬНО открывает встроенный браузер на https://www.google.com/ai и отправляет фиксированный промпт строго по сценарию и таймингам (только списком ссылок, без учёта лицензий).'
---

# i11ush Shorts Generator — протокол работы ИИ-агента (v1.0.3)

## Шаг 0. Проверка зрения (Vision Gate → фолбэк через `google.com/ai`)
Сразу определи, умеешь ли ты просматривать изображения (vision):

- **Вариант A — агент ПОДДЕРЖИВАЕТ зрение (vision):**
  - Скачивай медиа (`fetch`), **открывай КАЖДЫЙ файл** до рендера (отсеивай мусор и не по теме), а после рендера проверяй `*_qa_sheet.png`.
- **Вариант B — агент НЕ поддерживает зрение (text-only):**
  - **НЕ останавливай пайплайн.** Сразу сообщи пользователю, что модель без зрения, поэтому подбор фото идёт через **встроенный браузер `https://www.google.com/ai`** (Google AI Mode) **строго по сценарию и таймингам**.
  - **ОБЯЗАТЕЛЬНО** после формирования `workspace/project.json`:
    1. Сгенерируй фиксированный промпт по сценарию и таймингам (режим по умолчанию):
       ```bash
       python3 -m src.cli ai-mode-prompt --project workspace/project.json --script workspace/script.txt --out workspace/google_ai_prompt.txt
       ```
       *(Если `project.json` ещё нет, передай `--script workspace/script.txt --topic "ТЕМА" --count N`; если нужен упрощённый список только по теме без таймингов — добавь `--no-timings`.)*
    2. **Открой встроенный браузер по ссылке `https://www.google.com/ai`**.
    3. Отправь туда **полученный фиксированный промпт без изменений** (в нём уже зашиты: полный сценарий + каждый кадр с таймингом и фразой, **только нумерованный список прямых ссылок**, **лицензия не важна**, строгий бан стоковых фотобанков и баланс мемов 20–30%).
    4. Скопируй ответ (только ссылки) в `workspace/google_ai_urls.txt`.
    5. Импортируй и скачай изображения в проект:
       ```bash
       python3 -m src.cli import-urls --project workspace/project.json --urls-file workspace/google_ai_urls.txt --assets workspace/assets
       ```
    6. Для кадров, где ссылка не скачалась, можно повторно запросить замену через `https://www.google.com/ai` или дозагрузить через `fetch`.

## Главное правило №1 — реальные фото и баланс мемов
- Бери реальные фото, мемы, скриншоты и короткие нарезки с **Google / Imgflip / YouTube (`yt-dlp`)**.
- Стоковые сайты строго запрещены (`shutterstock`, `gettyimages`, `istockphoto`, `alamy`, `dreamstime`, `123rf`, `depositphotos`, `vecteezy`, `pexels`, `pixabay`, `unsplash`, `pond5`, `storyblocks`, `freepik`, `stock.adobe`).
- **На лицензию фото пофиг** — главное, чтобы это были реальные подходящие фото/мемы, а не водяные знаки стоков и не рандомные картинки.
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

## Шаг 3. Планирование и загрузка медиа
```bash
python3 -m src.cli plan --words workspace/words.json --category "ИИ" --topic "ТЕМА" --out workspace/project.json
```
- **Если есть vision:** запусти `python3 -m src.cli fetch --project workspace/project.json --assets workspace/assets`, затем открой **каждый** кадр своим зрением и сверь его со своей фразой.
- **Если НЕТ vision:** выполни Вариант B из Шага 0 (`ai-mode-prompt` по сценарию и таймингам → встроенный браузер `https://www.google.com/ai` → `workspace/google_ai_urls.txt` → `import-urls`).

## Шаг 4. Рендер (FFmpeg или GitHub Actions)
```bash
python3 -m src.cli render --project workspace/project.json --ass workspace/subtitles.ass --audio workspace/voiceover.mp3 --out workspace/final_short.mp4
```

## Шаг 5. Проверка итогового видео
```bash
python3 -m src.cli verify --video workspace/final_short.mp4 --audio workspace/voiceover.mp3
```
1. Проверь JSON-отчёт (`1080×1920`, `30 fps`, совпадение длительности с озвучкой, `issues == []`).
2. **Если есть vision:** обязательно открой `*_qa_sheet.png`, проверь кадры, нижний блюр, субтитры и исправь ошибки перед выдачей.
3. **Если НЕТ vision:** сообщи пользователю, что техническая проверка пройдена, и приложи `*_qa_sheet.png` для быстрого визуального контроля.
