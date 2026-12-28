# i11ush-shorts-plugin

Плагин для ИИ-агентов (Claude Code, Codex, Antigravity, AndroidHarness) и Python CLI для сборки вертикальных роликов **9:16 (1080×1920)** в стиле YouTube-канала **@i11ush** (`i11ushenka`).

## Что делает
- Опрашивает категорию ролика: **Новости / ИИ / Приколы** (или свою тему).
- Пишет сценарий в стиле канала (45–80 с: резкий хук → ироничный контекст → 2–3 эскейлирующих примера → панчлайн).
- Делает пословные тайминги (Groq Whisper API `whisper-large-v3-turbo`, fallback `faster-whisper` / `openai-whisper` / пропорциональный).
- Подбирает реальные фото/мемы/скриншоты с **vision-проверкой каждого кадра**, стоковые сайты запрещены, баланс мемов 20–40%.
- Собирает видео через **FFmpeg** локально или через **GitHub Actions** (`.github/workflows/render-short.yml`).

## Новое в v1.0.1 (text-only агенты)
- Фолбэк для агентов без зрения через встроенный браузер `https://www.google.com/ai` (`src/no_vision_fallback.py`).
- Команды CLI: `init --no-vision`, `ai-mode-prompt` (опц. `--no-timings`), `import-urls` (парсинг ссылок, фильтрация стоков, проверка изображений, привязка к `project.json`).
- Автоматическая фильтрация запрещённых стоковых фотобанков (`shutterstock`, `gettyimages`, `istockphoto`, `alamy`, `dreamstime`, `123rf`, `depositphotos`, `vecteezy`, `pexels`, `pixabay`, `unsplash`, `pond5`, `storyblocks`, `videoblocks`, `envato`, `freepik`, `adobe.com/stock`, `stock.adobe`).
- Интегрированы модули из `azamat-video-studio`: `tools/cut_clip.py`, `tools/media_from_page.py`, `tools/fx.py`, `tools/make_subs.py`, `assets/memes/INDEX.tsv`, `assets/meme_clips/INDEX.tsv`.

## Поддерживаемые агенты и точки входа
| Агент | Манифест / точка входа |
|---|---|
| Claude Code | `.claude-plugin/plugin.json` + `commands/make-short.md` (`/make-short`) |
| Codex | этот файл `AGENTS.md` |
| Antigravity | `.antigravity-plugin/plugin.json` + `skills/i11ush-shorts/SKILL.md` |
| AndroidHarness | корневой `plugin.json` (поле `skills`) |

## Быстрый старт (локально)
```bash
# 1. Переменные окружения (см. .env.example)
cp .env.example .env
# укажи GROQ_API_KEY и, опционально, GOOGLE_API_KEY / GOOGLE_CSE_ID

# 2. Пайплайн
python3 -m src.cli align --script workspace/script.txt --audio workspace/voiceover.mp3 --out workspace/words.json --ass workspace/subtitles.ass
python3 -m src.cli plan --words workspace/words.json --category "ИИ" --out workspace/project.json
python3 -m src.cli fetch --project workspace/project.json --assets workspace/assets
python3 -m src.cli render --project workspace/project.json --ass workspace/subtitles.ass --audio workspace/voiceover.mp3 --out workspace/final_short.mp4
```

## Переменные окружения
См. `.env.example`: `GROQ_API_KEY` (транскрипция), `GOOGLE_API_KEY` / `GOOGLE_CSE_ID` (поиск картинок).

## Новое в v1.1.0
- Автоматический предаудит `python3 -m src.cli audit` (`src/qa.py`): дубликаты фото по SHA-256, мемы подряд, доля мемов, размеры/пропорции картинок, пустые промежутки и регистр в субтитрах до рендера.
- Команда полного цикла `python3 -m src.cli build` (`align → plan → fetch → audit → render → verify`).
- Нормализация громкости озвучки до стандарта YouTube Shorts (`loudnorm=I=-14:TP=-1.5:LRA=11`) в `src/render.py`.
- В `src/media_fetcher.py` предзасев уже использованных URL/SHA-256 при повторном `fetch` и фильтр качества (`< 320×220`, пропорции `> 3:1`), исправлен отступ в `fetch_imgflip_meme`.

## Требования
- Агент с поддержкой зрения (vision) — обязателен для проверки фото и итогового видео.
- Python 3 + FFmpeg (для локального рендера) или GitHub Actions (для рендера в CI).
