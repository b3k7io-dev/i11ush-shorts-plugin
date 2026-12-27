"""CLI entrypoint for i11ush-shorts-plugin (v1.0.2)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from .align import align_script_to_audio, generate_ass_subtitles, load_style
from .media_fetcher import fetch_assets_for_project
from .no_vision_fallback import (
    GOOGLE_AI_MODE_URL,
    apply_urls_to_project,
    build_google_ai_prompt,
    parse_url_list,
)
from .planner import plan_shots_from_words, save_project
from .qa import inspect_video
from .render import render_project


def cmd_init(args: argparse.Namespace) -> None:
    print("\n=== i11ush Shorts Generator (v1.0.2) ===")
    print("Если агент поддерживает зрение (vision) — работает полная проверка кадров.")
    print(f"Если НЕ поддерживает (text-only) — обязательный фолбэк через браузер: {GOOGLE_AI_MODE_URL}")
    category = args.category
    if not category:
        print("О чём видео? Выбери категорию:")
        print("  1. Новости")
        print("  2. ИИ")
        print("  3. Приколы")
        choice = input("Номер или название [2]: ").strip() or "2"
        mapping = {"1": "Новости", "2": "ИИ", "3": "Приколы"}
        category = mapping.get(choice, choice)

    topic = args.topic or input("Опиши тему в 1 предложении: ").strip()
    ws = Path(args.workspace)
    ws.mkdir(parents=True, exist_ok=True)
    meta = {
        "category": category,
        "topic": topic,
        "has_vision": not args.no_vision,
        "no_vision_fallback_url": GOOGLE_AI_MODE_URL,
        "status": "initialized",
    }
    (ws / "session.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Сессия создана: {ws / 'session.json'} (категория: {category}, vision: {not args.no_vision})")


def cmd_align(args: argparse.Namespace) -> None:
    script_text = Path(args.script).read_text(encoding="utf-8")
    audio_path: Optional[Path] = Path(args.audio) if args.audio else None
    words, method = align_script_to_audio(
        script_text=script_text,
        audio_path=audio_path,
        duration=args.duration,
        language=args.lang,
        use_whisper=not args.no_whisper,
        use_groq=not args.no_groq,
    )
    out_words = Path(args.out)
    out_words.parent.mkdir(parents=True, exist_ok=True)
    out_words.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")

    out_ass = Path(args.ass)
    generate_ass_subtitles(words, out_ass, watermark_text=args.watermark)
    print(f"OK [{method}]: {len(words)} слов -> {out_words} | субтитры -> {out_ass}")


def cmd_plan(args: argparse.Namespace) -> None:
    words = json.loads(Path(args.words).read_text(encoding="utf-8"))
    project = plan_shots_from_words(words, category=args.category, topic=args.topic or "")
    out_path = save_project(project, Path(args.out))
    print(f"OK: {project['shot_count']} кадров (мемов: {project['meme_count']}) -> {out_path}")


def cmd_ai_mode_prompt(args: argparse.Namespace) -> None:
    project = None
    if args.project:
        project = json.loads(Path(args.project).read_text(encoding="utf-8"))
    topic = args.topic or (project or {}).get("topic") or "актуальная тема"
    count = args.count
    if count is None:
        count = len((project or {}).get("shots", [])) or 10

    script_text = Path(args.script).read_text(encoding="utf-8") if args.script else None
    prompt_text = build_google_ai_prompt(
        topic=topic,
        count=count,
        project=project,
        script_text=script_text,
        with_timings=not args.no_timings,
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(prompt_text, encoding="utf-8")
        print(f"OK: промпт для {GOOGLE_AI_MODE_URL} сохранён -> {out_path}")
    print(prompt_text)


def cmd_import_urls(args: argparse.Namespace) -> None:
    if args.urls_file:
        raw_text = Path(args.urls_file).read_text(encoding="utf-8")
    elif args.urls:
        raw_text = "\n".join(args.urls)
    else:
        raise SystemExit("Укажи --urls-file или --urls")

    accepted, rejected = parse_url_list(raw_text)
    if rejected:
        print(f"Отфильтрованы запрещённые стоковые домены ({len(rejected)}):")
        for u in rejected:
            print(f"  - {u}")

    if not accepted:
        raise SystemExit("Не найдено ни одной допустимой ссылки (не стоковой).")

    proj_path = Path(args.project)
    project = json.loads(proj_path.read_text(encoding="utf-8"))
    updated = apply_urls_to_project(
        project=project,
        urls=accepted,
        assets_dir=Path(args.assets),
        timeout=args.timeout,
        dry_run=args.dry_run,
    )
    save_project(updated, proj_path)

    report = updated.get("ai_mode_import_report", [])
    ok_count = sum(1 for r in report if r["status"] in ("downloaded", "bound_dry_run"))
    fail_count = sum(1 for r in report if r["status"] == "download_failed")
    print(
        f"OK: принято ссылок {len(accepted)}, привязано/скачано {ok_count}/{len(updated.get('shots', []))}"
        f" (ошибок загрузки: {fail_count}) -> {proj_path}"
    )


def cmd_fetch(args: argparse.Namespace) -> None:
    proj_path = Path(args.project)
    project = json.loads(proj_path.read_text(encoding="utf-8"))
    updated = fetch_assets_for_project(project, Path(args.assets), offline=args.offline)
    save_project(updated, proj_path)
    print(f"OK: медиа подготовлены в {args.assets}, обновлён {proj_path}")


def cmd_render(args: argparse.Namespace) -> None:
    res = render_project(
        project_path=Path(args.project),
        out_path=Path(args.out),
        ass_path=Path(args.ass) if args.ass else None,
        audio_path=Path(args.audio) if args.audio else None,
        style_cfg=load_style(),
        force_cloud=args.cloud,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_verify(args: argparse.Namespace) -> None:
    report = inspect_video(
        video_path=Path(args.video),
        audio_path=Path(args.audio) if args.audio else None,
        sheet_out=Path(args.sheet) if args.sheet else None,
        num_frames=args.frames,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="i11ush-shorts", description="AI-agent plugin CLI for @i11ush-style Shorts")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Interactive session start (Новости / ИИ / Приколы)")
    p_init.add_argument("--category", choices=["Новости", "ИИ", "Приколы"], default=None)
    p_init.add_argument("--topic", default=None)
    p_init.add_argument("--workspace", default="workspace")
    p_init.add_argument("--no-vision", action="store_true", help="Enable google.com/ai browser fallback mode")
    p_init.set_defaults(func=cmd_init)

    p_align = sub.add_parser("align", help="Align script & voiceover via Groq Whisper API / Whisper / fallback")
    p_align.add_argument("--script", required=True)
    p_align.add_argument("--audio", default=None)
    p_align.add_argument("--duration", type=float, default=None)
    p_align.add_argument("--lang", default="ru")
    p_align.add_argument("--watermark", default=None)
    p_align.add_argument("--no-whisper", action="store_true")
    p_align.add_argument("--no-groq", action="store_true")
    p_align.add_argument("--out", default="workspace/words.json")
    p_align.add_argument("--ass", default="workspace/subtitles.ass")
    p_align.set_defaults(func=cmd_align)

    p_plan = sub.add_parser("plan", help="Create semantic shot plan project.json from words.json")
    p_plan.add_argument("--words", required=True)
    p_plan.add_argument("--category", default="ИИ")
    p_plan.add_argument("--topic", default="")
    p_plan.add_argument("--out", default="workspace/project.json")
    p_plan.set_defaults(func=cmd_plan)

    p_prompt = sub.add_parser(
        "ai-mode-prompt",
        help="Generate fixed prompt for built-in browser at https://www.google.com/ai (no-vision fallback)",
    )
    p_prompt.add_argument("--topic", default=None, help="Topic X for the photo search")
    p_prompt.add_argument("--count", type=int, default=None, help="Exact number N of photos")
    p_prompt.add_argument("--project", default=None, help="Optional project.json to match shot count/timings")
    p_prompt.add_argument("--script", default=None, help="Path to script.txt to embed in the prompt for context")
    p_prompt.add_argument("--no-timings", action="store_true", help="Omit per-shot timings (default: include script & timings)")
    p_prompt.add_argument("--out", default=None, help="Optional path to save prompt text")
    p_prompt.set_defaults(func=cmd_ai_mode_prompt)

    p_import = sub.add_parser(
        "import-urls",
        help="Parse URL-only list from google.com/ai, filter stock domains, download & attach to project.json",
    )
    p_import.add_argument("--project", required=True)
    p_import.add_argument("--urls-file", default=None, help="Text file with numbered URL list from google.com/ai")
    p_import.add_argument("--urls", nargs="*", default=None, help="Direct URLs list")
    p_import.add_argument("--assets", default="workspace/assets")
    p_import.add_argument("--timeout", type=int, default=15)
    p_import.add_argument("--dry-run", action="store_true", help="Only parse/bind URLs without downloading")
    p_import.set_defaults(func=cmd_import_urls)

    p_fetch = sub.add_parser("fetch", help="Fetch real web photos, memes, and YouTube clips (no stock sites)")
    p_fetch.add_argument("--project", required=True)
    p_fetch.add_argument("--assets", default="workspace/assets")
    p_fetch.add_argument("--offline", action="store_true")
    p_fetch.set_defaults(func=cmd_fetch)

    p_render = sub.add_parser("render", help="Render 9:16 MP4 via FFmpeg (or GitHub Actions fallback)")
    p_render.add_argument("--project", required=True)
    p_render.add_argument("--ass", default=None)
    p_render.add_argument("--audio", default=None)
    p_render.add_argument("--out", default="workspace/final_short.mp4")
    p_render.add_argument("--cloud", action="store_true", help="Force GitHub Actions fallback bundle")
    p_render.add_argument("--force-local", action="store_true", help="Internal flag used inside CI")
    p_render.set_defaults(func=cmd_render)

    p_verify = sub.add_parser("verify", help="Run automated QA + generate contact sheet for vision check")
    p_verify.add_argument("--video", required=True)
    p_verify.add_argument("--audio", default=None)
    p_verify.add_argument("--sheet", default=None)
    p_verify.add_argument("--frames", type=int, default=6)
    p_verify.set_defaults(func=cmd_verify)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
