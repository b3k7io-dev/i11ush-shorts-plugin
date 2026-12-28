---
description: Создать вертикальное видео (Shorts/Reels) в стиле @i11ush — строгий пайплайн v1.5.0
---

Загрузи `SKILL.md` (v1.5.0) и выполни **все 7 гейтов строго по порядку**, не пропуская ни одного шага. **ОБЯЗАТЕЛЬНО создавай каждый проект видео в отдельной папке `Videos/<slug>/`** (сценарий, `words.json`, `subtitles.ass`, `project.json`, `assets/`, `final_short.mp4`, `final_short_qa_sheet.png`).

1. **GATE 0 (Vision Check):** определи `vision` или `text-only` (AndroidHarness / Agent Browser).
2. **GATE 1 (Формат + сценарий):** выбери одну из 8 тем (`Новости`, `ИИ`, `Приколы`, `Спидран Ютуб Шортс`, `Два типа / Сравнение`, `Научпоп / Факты`, `Подборка странностей`, `Мрачные истории`). Для `Спидран Ютуб Шортс` (3–4 Shorts) сначала запусти `python3 -m src.cli speedrun --out Videos/<slug>/speedrun_context.json --script-out Videos/<slug>/script.txt`.
3. **GATE 2 (Тайминги):** `python3 -m src.cli align` → `Videos/<slug>/words.json` + `Videos/<slug>/subtitles.ass` (`Impact.ttf`, строчные, авто-масштаб длинных слов, мягкая тень).
4. **GATE 3 (План + медиа по смыслу):** `python3 -m src.cli plan` → `Videos/<slug>/project.json` → подбор кадров строго по фразе каждого кадра (20–35% мемов, без повторов подряд, без стоков). Сначала `assets/catalog.json` (`30` мемов + `30` фото), недостающие — `fetch` (vision) или Agent Browser (`udm=50` / ввод без `.fill()` + парсинг `a[href]` из DOM → `import-urls`).
5. **GATE 4 (Аудит ДО рендера):** `python3 -m src.cli audit --project Videos/<slug>/project.json --ass Videos/<slug>/subtitles.ass`. Не переходи к рендеру, пока есть ошибки.
6. **GATE 5 (Рендер):** `python3 -m src.cli render --out Videos/<slug>/final_short.mp4` (`1080×1920`, `60 fps`, `CRF 16`, 2× суперсэмплинг без тряски).
7. **GATE 6 (Проверка + выдача):** `python3 -m src.cli verify --video Videos/<slug>/final_short.mp4` → проверь `issues == []` и выдай прямые `file://` ссылки на `final_short.mp4` и `final_short_qa_sheet.png`.
