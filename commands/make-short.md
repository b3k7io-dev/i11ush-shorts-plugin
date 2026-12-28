---
description: Создать вертикальное видео (Shorts/Reels) в стиле @i11ush (Новости, ИИ, Приколы) — v1.2.0
---

Загрузи инструкции из `SKILL.md` (v1.2.0) и выполни пайплайн шаг за шагом:

1. Проверь, поддерживаешь ли ты зрение (vision). Если нет — предупреди пользователя и переключись на обязательный фолбэк через встроенный браузер `https://www.google.com/ai`.
2. Спроси категорию ролика (**Новости**, **ИИ**, **Приколы**) и наличие готового сценария + озвучки.
3. Если сценария нет — найди актуальные факты по теме и напиши сценарий (45–80 с, хук → контекст → 2–3 эскалирующих примера → панчлайн).
4. Выполни `python3 -m src.cli align` для пословных таймингов (приоритет Groq Whisper API) и `.ass` субтитров (`Impact.ttf`, строчные, мягкая тень, без анимации).
5. Выполни `python3 -m src.cli plan` для `workspace/project.json` (20–40% мемов, не больше 2 подряд).
6. Подбери медиа:
   - **С vision:** `python3 -m src.cli fetch` + визуальная проверка каждого файла до рендера.
   - **Без vision:** `python3 -m src.cli ai-mode-prompt --project workspace/project.json --script workspace/script.txt --out workspace/google_ai_prompt.txt` → открой `https://www.google.com/ai` во встроенном браузере → отправь промпт по сценарию и таймингам → сохрани список ссылок в `workspace/google_ai_urls.txt` → `python3 -m src.cli import-urls`.
7. Выполни `python3 -m src.cli render` (локально FFmpeg или GitHub Actions `.github/workflows/render-short.yml`).
8. Выполни `python3 -m src.cli verify` (с vision проверь `*_qa_sheet.png`; без vision покажи отчёт и `*_qa_sheet.png` пользователю).
