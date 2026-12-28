# i11ush-shorts-plugin

Плагин для ИИ-агентов (Claude Code, Codex, Antigravity, AndroidHarness) и Python CLI для сборки вертикальных роликов **9:16 (1080×1920)** в стиле YouTube-канала **@i11ush** (`i11ushenka`).

## Что делает
- Опрашивает категорию ролика: **Новости / ИИ / Приколы** (или свою тему).
- Пишет сценарий в стиле канала (45–80 с: резкий хук → ироничный контекст → 2–3 эскейлирующих примера → панчлайн).
- Делает пословные тайминги (Groq Whisper API `whisper-large-v3-turbo`, fallback `faster-whisper` / `openai-whisper` / пропорциональный).
- Подбирает реальные фото/мемы/скриншоты с **vision-проверкой каждого кадра**, стоковые сайты запрещены, баланс мемов 20–40%.
- Собирает видео через **FFmpeg** локально или через **GitHub Actions** (`.github/workflows/render-short.yml`).

## Поддерживаемые агенты и точки входа
| Агент | Манифест / точка входа |
|---|---|
| Claude Code | `.claude-plugin/plugin.json` + `commands/make-short.md` (`/make-short`) |
| Codex | этот файл `AGENTS.md` |
| Antigravity | `.antigravity-plugin/plugin.json` + `skills/i11ush-shorts/SKILL.md` |
| AndroidHarness | корневой `plugin.json` (поле `skills`) |

## Новое в v1.1.0 (text-only агенты)
- Фолбэк для агентов без зрения через встроенный браузер `https://www.google.com/ai` (`src/no_vision_fallback.py`).
- Команды CLI: `init --no-vision`, `ai-mode-prompt` (опц. `--no-timings`), `import-urls` (парсинг/фильтрация/проверка изображений/привязка к `project.json`).
- Автоматическая фильтрация запрещённых стоковых фотобанков (`shutterstock`, `gettyimages`, `istockphoto`, `alamy`, `dreamstime`, `123rf`, `depositphotos`, `vecteezy`, `pexels`, `pixabay`, `unsplash`, `pond5`, `storyblocks`, `videoblocks`, `envato`, `freepik`, `adobe.com/stock`, `stock.adobe`).
- Интегрированы модули из `azamat-video-studio`: `tools/cut_clip.py`, `tools/media_from_page.py`, `tools/fx.py`, `tools/make_subs.py`, `assets/memes/INDEX.tsv`, `assets/meme_clips/INDEX.tsv`.

## Новое в v1.1.1
- Все готовые видео и `*_qa_sheet.png` по умолчанию сохраняются в корневую папку **Videos/** (`Videos/final_short.mp4`, добавлен `Videos/.gitkeep`).
- Промпт для `https://www.google.com/ai` теперь запрашивает **2–3 ссылки с запасом** (по сценарию и таймингам каждого кадра).
- Добавлен скрипт **автозагрузки медиа** `tools/download_assets.py` (`--memes`, `--clips`, `--footage`, `--all`) для скачивания базы из 111 мемов, 36 клипов-реакций и 5 FX/B-roll паков.
- Индексы пополнены: `assets/meme_clips/INDEX.tsv` (36 клипов, включая green-screen реакции) и создан `assets/footage/INDEX.tsv` (5 паков без водяных знаков).
- Исправлен проброс флага `--force-local` из `src/cli.py` в `render_project()` (`src/render.py`).
- В `.github/workflows/render-short.yml` реализовано: автоопределение `voiceover.*`, запуск `audit → render → verify`, выгрузка MP4 и `*_qa_sheet.png` из папки **Videos/**.
- Версия синхронизирована до **1.2.0** во всех файлах плагина (plugin.json, .antigravity-plugin/plugin.json, .claude-plugin/plugin.json, SKILL.md, AGENTS.md, README.md, commands/make-short.md).

## Новое в v1.2.0
- Переход на `60 fps` (`1080×1920`, `profile=High`) и повышенное качество кодирования `crf=16` (`config/style_i11ush.json`, `src/render.py`).
- Реализовано плавное движение без тряски через 2× суперсэмплинг (`supersample_factor: 2`, `flags=lanczos`) перед `zoompan`.
- Добавлено чередование движений (`motion_mode: "smooth_alternate"`): `zoom_in`, `static`, `zoom_out`, `pan_lr` (UI-карточки остаются статичными).
- Проверено тестовым рендером FFmpeg (`1080×1920`, `60/1 fps`, `profile=High`), версия обновлена до `1.2.0`.
- Удалена пустая служебная папка `workspace/`.

## Новое в v1.3.0
- Добавлен встроенный каталог из `30` готовых мемов без водяных знаков (`assets/memes/`, источник `imgflip`) с эмоциями и RU/EN тегами ситуаций (`assets/memes/INDEX.tsv`).
- Добавлен встроенный каталог из `30` готовых ситуационных фото (`assets/photos/`, источник `wikipedia`, преимущественно `1280px`) с категориями и RU/EN тегами (`assets/photos/INDEX.tsv`).
- Создан единый JSON-индекс `assets/catalog.json` (`60` элементов: `30` мемов + `30` фото) для быстрого подбора кадров по тегам, особенно для моделей без зрения (`no-vision`).
- Исправлен рассинхрон версий во всём проекте: `src/__init__.py` (`1.0.0` → `1.3.0`), `tools/download_assets.py` (`1.1.1` → `1.3.0`), `.claude-plugin/plugin.json`, `src/cli.py`, `SKILL.md`, `commands/make-short.md` (`1.2.0` → `1.3.0`).
- Проверена компиляция всех Python-модулей (`src/*.py`, `tools/*.py`) через `py_compile`, архив собран (`88` файлов, `8.34 МБ`).

## Новое в v1.5.0
- **Обязательная папка проекта `Videos/<slug>/`**: закреплено в `SKILL.md` и `commands/make-short.md` — сценарий, `words.json`, `subtitles.ass`, `project.json`, `assets/`, итоговый `final_short.mp4` и `final_short_qa_sheet.png` всегда создаются в отдельной подпапке `Videos/<slug>/`.
- **Строгий пошаговый пайплайн из 7 гейтов (`GATE 0` → `GATE 6`)** в компактном, однозначном формате без воды — агент не переходит к следующему шагу, пока текущий не прошёл:
  - `GATE 0`: Vision Check (`vision` vs `text-only`)
  - `GATE 1`: выбор одной из `8` тем `@i11ush` (включая `Спидран Ютуб Шортс` через `src.cli speedrun`)
  - `GATE 2`: `align` → `words.json` + `subtitles.ass` (`Impact.ttf`, строчные, авто-масштаб, мягкая тень)
  - `GATE 3`: `plan` + подбор медиа строго по смыслу фразы (сначала `assets/catalog.json` — `30` мемов + `30` фото с RU/EN тегами; затем `fetch` или Agent Browser `udm=50` / ввод без `.fill()` + парсинг `a[href]` из DOM → `import-urls`)
  - `GATE 4`: обязательный `audit` **до** рендера
  - `GATE 5`: `render` (`1080×1920`, `60 fps`, `CRF 16`, 2× суперсэмплинг без тряски)
  - `GATE 6`: `verify` (`issues == []`) + выдача прямых `file://` ссылок на `.mp4` и `*_qa_sheet.png`
- Все версии синхронизированы до `1.5.0` (`src/__init__.py`, `.claude-plugin/plugin.json`, `src/cli.py`, `tools/download_assets.py`, `SKILL.md`, `commands/make-short.md`).
- Проверка `python3 -m py_compile src/*.py tools/*.py` — **OK**.

## Требования
- Агент с поддержкой зрения (vision) — обязателен для проверки фото и итогового видео.
- Python 3 + FFmpeg (для локального рендера) или GitHub Actions (для рендера в CI).
- Для использования скрипта `download_assets.py` требуется Python и доступ к интернету.
