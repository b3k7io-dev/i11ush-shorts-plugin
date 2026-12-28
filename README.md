# i11ush-shorts-plugin

Плагин/скилл для ИИ-агентов (Claude Code, Gemini CLI, Cursor, Codex, OpenCode) и Python CLI для сборки вертикальных роликов **9:16 (1080×1920)** в стиле YouTube-канала **`@i11ush` (`i11ushenka`)**.

## Что внутри
- `SKILL.md` — протокол для ИИ-агента (опрос категории `Новости` / `ИИ` / `Приколы`, поиск фактов, сценарий в стиле канала, пословные тайминги, строгий подбор реальных фото/мемов без абстрактного стокового мусора).
- `.claude-plugin/plugin.json` и `commands/make-short.md` — подключение плагина и слэш-команда `/make-short`.
- `config/style_i11ush.json` — точные токены стиля из разбора 5 видео канала (split-screen 55%/45% с блюром, жирные белые субтитры с толстой чёрной обводкой, пословный pop-in, тайминги 1.8–3.8 с, словарь эмоций/мемов, чёрный список абстрактных стоков).
- `src/align.py` — пословное выравнивание (`faster-whisper` / `openai-whisper`, либо встроенный взвешенный fallback по длине слова и паузам) + генератор `.ass` субтитров.
- `src/planner.py` — семантическая нарезка на кадры (`literal_photo`, `meme_reaction`, `screenshot_ui`, `prompt_mockup`, `stock_footage`).
- `src/media_fetcher.py` — загрузка реальных фото (Wikimedia Commons API), реакционных мемов (Imgflip API), опциональных футажей (Pexels при `PEXELS_API_KEY`) и генерация UI-карточек уведомлений/промптов (Pillow).
- `src/render.py` — FFmpeg-рендер (split-screen 55/45 с `gblur=sigma=32`, Ken Burns zoom, вшитые `.ass` субтитры) с **автоматическим фолбэком на GitHub Actions**, если FFmpeg не установлен.
- `.github/workflows/render-short.yml` — готовый workflow для облачного рендера MP4 в GitHub Actions и загрузки артефакта.

## Быстрый старт

```bash
pip install -r requirements.txt
# Для точных пословных таймингов по реальной озвучке (опционально):
pip install faster-whisper

# 1. Инициализация (спросит: Новости, ИИ или Приколы)
python3 -m src.cli init --workspace workspace

# 2. Разбивка сценария и озвучки на пословные тайминги и субтитры
python3 -m src.cli align --script workspace/script.txt --audio workspace/voiceover.mp3 --out workspace/words.json --ass workspace/subtitles.ass

# 3. План кадров project.json (реальные фото + мемы + UI-карточки)
python3 -m src.cli plan --words workspace/words.json --category "ИИ" --out workspace/project.json

# 4. Загрузка медиа и генерация UI-карточек
python3 -m src.cli fetch --project workspace/project.json --assets workspace/assets

# 5. Рендер (локально FFmpeg, либо авто-пакет для GitHub Actions)
python3 -m src.cli render --project workspace/project.json --ass workspace/subtitles.ass --audio workspace/voiceover.mp3 --out Videos/final_short.mp4
```

## Облачный рендер через GitHub Actions
Если FFmpeg недоступен (или указан флаг `--cloud`), команда `render` автоматически соберёт `gh-render-bundle/` и вызовет `gh workflow run render-short.yml` (либо выведет инструкцию для ручного запуска во вкладке **Actions**). Готовый `final_short.mp4` появится в **Artifacts**.

## Интегрированные модули из `azamat-video-studio` (v4.0)
- `tools/cut_clip.py` — нарезка реальных видео-планов с YouTube по сценам (`--scenes`, `--search`).
- `tools/media_from_page.py` — извлечение фото/видео прямо со страницы новости/статьи.
- `tools/fx.py` — эффекты для FFmpeg (`!bw`, `!focus=x,y`, `!whip`, `!zoom`, `!flash`).
- `tools/make_subs.py` — экспорт мультиязычных `.srt` дорожек по пословным таймингам.
- `assets/memes/INDEX.tsv` и `assets/meme_clips/INDEX.tsv` — структура локальной переиспользуемой библиотеки мемов.

## v1.0.2 — Фолбэк для агентов БЕЗ зрения (`https://www.google.com/ai`)
Если ИИ-агент не поддерживает vision (text-only), он не останавливает работу, а обязательно:
1. Генерирует фиксированный промпт (`python3 -m src.cli ai-mode-prompt --project workspace/project.json --script workspace/script.txt` (режим по сценарию и таймингам включён по умолчанию)).
2. Открывает встроенный браузер по ссылке `https://www.google.com/ai` (Google AI Mode) и отправляет этот промпт.
3. Сохраняет полученный список прямых ссылок (без текста, лицензия не важна, стоковые сайты запрещены) в `workspace/google_ai_urls.txt`.
4. Импортирует и скачивает фото в проект командой `python3 -m src.cli import-urls --project workspace/project.json --urls-file workspace/google_ai_urls.txt --assets workspace/assets`.

## v1.0.2 — Фикс промпта для `https://www.google.com/ai`
- Убраны заглушки `https://...` из шаблона промпта.
- Для каждого кадра по сценарию и таймингам запрашивается прямая ссылка на скачивание фото (`.jpg`/`.png`/`.webp`) и резервная ссылка на страницу-источник.
- `import-urls` отбрасывает заглушки/стоки и автоматически извлекает `og:image`/`twitter:image`/`<img>` с HTML-страниц.

## v1.3.0 — Каталог мемов, фото и единый индекс
- Добавлен встроенный каталог из `30` готовых мемов без водяных знаков (`assets/memes/`, источник `imgflip`) с эмоциями и RU/EN тегами ситуаций (`assets/memes/INDEX.tsv`).
- Добавлен встроенный каталог из `30` готовых ситуационных фото (`assets/photos/`, источник `wikipedia`, преимущественно `1280px`) с категориями и RU/EN тегами (`assets/photos/INDEX.tsv`).
- Создан единый JSON-индекс `assets/catalog.json` (`60` элементов: `30` мемов + `30` фото) для быстрого подбора кадров по тегам, особенно для моделей без зрения (`no-vision`).
- Исправлен рассинхрон версий во всём проекте: `src/__init__.py` (`1.0.0` → `1.3.0`), `tools/download_assets.py` (`1.1.1` → `1.3.0`), `.claude-plugin/plugin.json`, `src/cli.py`, `SKILL.md`, `commands/make-short.md` (`1.2.0` → `1.3.0`).
- Проверена компиляция всех Python-модулей (`src/*.py`, `tools/*.py`) через `py_compile`, архив собран (`88` файлов, `8.34 МБ`).
