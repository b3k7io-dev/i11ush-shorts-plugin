---
name: i11ush-shorts-plugin
description: 'Строгий пошаговый пайплайн v1.5.0 для вертикальных роликов 9:16 60fps в стиле @i11ush (8 форматов, включая Спидран Ютуб Шортс). Обязательные гейты: format → align → plan → media (catalog.json / Agent Browser) → audit → render → verify.'
---

# i11ush Shorts Generator — обязательный протокол (v1.5.0)

> **ЖЁСТКИЕ ПРАВИЛА:**
> 1. **Проект ВСЕГДА создаётся в папке `Videos/<slug>/`** (например, `Videos/antigravity_mobile/`): внутри неё лежат `script.txt`, `words.json`, `subtitles.ass`, `project.json`, `assets/`, итоговый `final_short.mp4` и `final_short_qa_sheet.png`. Не пиши проекты в корень или в `workspace/`.
> 2. Выполняй гейты строго по порядку (`GATE 0` → `GATE 6`). Не переходи к следующему шагу, пока текущий не вернул `OK`. Никогда не подбирай фото рандомно — каждый кадр сверяется с точной фразой.

## GATE 0 — Проверка зрения (`vision` vs `text-only`)
Определи, видишь ли ты изображения:
- **Есть vision:** проверяй каждый скачанный файл и итоговый `*_qa_sheet.png` глазами.
- **Нет vision (`text-only` / AndroidHarness):** предупреди пользователя и используй тегированный каталог `assets/catalog.json` + Agent Browser (см. `GATE 3`). **НЕ останавливай пайплайн.**

## GATE 1 — Формат и сценарий (8 тем @i11ush)
Выбери один из 8 форматов (`config/style_i11ush.json`):
- `Новости` | `ИИ` | `Приколы`
- `Спидран Ютуб Шортс` — пользователь кидает **3–4 Shorts** (ссылки, описания или `.mp4`). Сначала запусти:
  ```bash
  python3 -m src.cli speedrun --items "<s1>" "<s2>" "<s3>" --out workspace/speedrun_context.json --script-out workspace/script.txt
  ```
  Затем выжми суть каждого шортса в **1–2 резких предложения + ирония/факт** после `«спидран по youtube shorts, поехали»`.
- `Два типа / Сравнение` | `Научпоп / Факты` | `Подборка странностей` | `Мрачные истории`

Сохрани итоговый сценарий в `workspace/script.txt` (45–80 с, разговорная подача, конкретные цифры, резкие панчи).

## GATE 2 — Субтитры и тайминги (`align`)
```bash
python3 -m src.cli align --script workspace/script.txt --audio workspace/voiceover.mp3 --out workspace/words.json --ass workspace/subtitles.ass
```
*(Если озвучки нет — передай `--duration <сек> --no-whisper --no-groq`.)*
Стандарт: `fonts/Impact.ttf`, **строчные буквы**, авто-масштаб длинных слов, мягкая тень `SoftShadow`, `y = 57%`, без анимации.

## GATE 3 — План и подбор медиа ПО СМЫСЛУ (`plan` → `media`)
```bash
python3 -m src.cli plan --words workspace/words.json --category "<ФОРМАТ>" --topic "<ТЕМА>" --out workspace/project.json
```
Правила (нарушать нельзя):
- Доля мемов (`meme_reaction`): **20–35%** (цель `~28%`), **не больше 1–2 мемов подряд**, **без одинаковых фото подряд**.
- Стоковые сайты строго запрещены (`shutterstock`, `gettyimages`, `istockphoto`, `alamy`, `dreamstime`, `123rf`, `depositphotos`, `vecteezy`, `pexels`, `pixabay`, `unsplash`, `pond5`, `storyblocks`, `freepik`, `stock.adobe`).
- **Порядок подбора:**
  1. Сначала бери готовые файлы по RU/EN тегам из **`assets/catalog.json`** (`30` мемов + `30` фото).
  2. Для недостающих кадров **с vision**: `python3 -m src.cli fetch --project workspace/project.json --assets workspace/assets` + проверка каждого файла.
  3. Для недостающих кадров **без vision (Agent Browser)**:
     - Сгенерируй промпт: `python3 -m src.cli ai-mode-prompt --project workspace/project.json --script workspace/script.txt --out workspace/google_ai_prompt.txt`
     - **Способ 1 (короткий промпт ≤ ~1800 символов):** открой `https://www.google.com/search?udm=50&q=<URL-encoded промпт>`.
     - **Способ 2 (длинный промпт):** открой `https://www.google.com/ai`, закрой баннер cookies если мешает, кликни по полю ввода, вставь текст обычным инструментом ввода браузера (в Playwright — не `.fill()`, а `page.keyboard.insert_text(prompt_text)`), нажми `Enter` / `Отправить`.
     - Забери реальные ссылки **из DOM (`a[href]`, карточки источников)**, отбрось заглушки (`https://...`, `example.com`) и стоки → сохрани в `workspace/google_ai_urls.txt` → запусти `python3 -m src.cli import-urls --project workspace/project.json --urls-file workspace/google_ai_urls.txt --assets workspace/assets`.

## GATE 4 — ОБЯЗАТЕЛЬНЫЙ аудит ДО рендера (`audit`)
```bash
python3 -m src.cli audit --project workspace/project.json --ass workspace/subtitles.ass
```
Если `audit` нашёл ошибки — **исправь их и прогони `audit` заново**, только потом рендери.

## GATE 5 — Рендер (`render`)
```bash
python3 -m src.cli render --project workspace/project.json --ass workspace/subtitles.ass --out Videos/final_short.mp4
```
*(Если есть озвучка — добавь `--audio workspace/voiceover.mp3`.)*
Стандарт: `1080×1920`, `60 fps`, `CRF 16`, 2× суперсэмплинг без тряски, вывод только в `Videos/`.

## GATE 6 — Проверка и выдача (`verify`)
```bash
python3 -m src.cli verify --video Videos/final_short.mp4
```
1. Убедись, что `issues == []`, `1080×1920`.
2. **С vision:** открой `Videos/*_qa_sheet.png` и проверь кадры, блюр и субтитры.
3. **Выдача:** приложи **прямые `file://` ссылки** на `.mp4` и `*_qa_sheet.png`.
