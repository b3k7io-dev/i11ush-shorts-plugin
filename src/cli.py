"""CLI entrypoint for i11ush-shorts-plugin (v1.5.0)."""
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
from .qa import audit_project, inspect_video
from .render import render_project


def cmd_init(args: argparse.Namespace) -> None:
    print("\n=== i11ush Shorts Generator (v1.5.0) ===")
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
        force_local=args.force_local,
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




def cmd_audit(args: argparse.Namespace) -> None:
    report = audit_project(
        project_path=Path(args.project),
        ass_path=Path(args.ass) if args.ass else None,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ok"] and not args.allow_issues:
        raise SystemExit(1)


def cmd_build(args: argparse.Namespace) -> None:
    """One-command pipeline: align -> plan -> fetch -> audit -> render -> verify."""
    ws = Path(args.workspace)
    ws.mkdir(parents=True, exist_ok=True)
    words_path = ws / "words.json"
    ass_path = ws / "subtitles.ass"
    proj_path = ws / "project.json"
    assets_dir = ws / "assets"
    out_video = Path(args.out) if args.out else Path("Videos/final_short.mp4")

    script_text = Path(args.script).read_text(encoding="utf-8")
    audio_path = Path(args.audio) if args.audio else None
    words, method = align_script_to_audio(script_text=script_text, audio_path=audio_path, language=args.lang)
    words_path.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
    generate_ass_subtitles(words, ass_path)
    print(f"[1/5 align] {method}: {len(words)} слов -> {ass_path}")

    project = plan_shots_from_words(words, category=args.category, topic=args.topic or "")
    save_project(project, proj_path)
    print(f"[2/5 plan] {project['shot_count']} кадров (мемов: {project['meme_count']}) -> {proj_path}")

    updated = fetch_assets_for_project(project, assets_dir, offline=args.offline)
    save_project(updated, proj_path)
    print(f"[3/5 fetch] медиа подготовлены -> {assets_dir}")

    audit = audit_project(proj_path, ass_path)
    print(f"[4/5 audit] ok={audit['ok']}, уникальных={audit['unique_assets']}/{audit['shot_count']}, пробелов субтитров={audit['subtitle_gaps']}")
    if audit["issues"] and not args.force:
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        raise SystemExit("Аудит выявил ошибки перед рендером (используй --force чтобы продолжить).")

    res = render_project(proj_path, out_video, ass_path=ass_path, audio_path=audio_path, style_cfg=load_style(), force_cloud=args.cloud)
    print("[5/5 render]", json.dumps(res, ensure_ascii=False))
    if res.get("mode") == "local_ffmpeg" and out_video.exists():
        qa_rep = inspect_video(out_video, audio_path=audio_path)
        print("[QA]", json.dumps(qa_rep, ensure_ascii=False, indent=2))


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
    p_render.add_argument("--out", default="Videos/final_short.mp4")
    p_render.add_argument("--cloud", action="store_true", help="Force GitHub Actions fallback bundle")
    p_render.add_argument("--force-local", action="store_true", help="Internal flag used inside CI")
    p_render.set_defaults(func=cmd_render)

    p_verify = sub.add_parser("verify", help="Run automated QA + generate contact sheet for vision check")
    p_verify.add_argument("--video", required=True)
    p_verify.add_argument("--audio", default=None)
    p_verify.add_argument("--sheet", default=None)
    p_verify.add_argument("--frames", type=int, default=6)
    p_verify.set_defaults(func=cmd_verify)


    p_audit = sub.add_parser("audit", help="Pre-render audit: duplicates, meme ratio, image sizes, subtitle gaps")
    p_audit.add_argument("--project", required=True)
    p_audit.add_argument("--ass", default=None)
    p_audit.add_argument("--allow-issues", action="store_true")
    p_audit.set_defaults(func=cmd_audit)

    p_build = sub.add_parser("build", help="One-command pipeline: align -> plan -> fetch -> audit -> render -> verify")
    p_build.add_argument("--script", required=True)
    p_build.add_argument("--audio", default=None)
    p_build.add_argument("--category", default="Новости")
    p_build.add_argument("--topic", default="")
    p_build.add_argument("--lang", default="ru")
    p_build.add_argument("--workspace", default="workspace")
    p_build.add_argument("--out", default=None)
    p_build.add_argument("--offline", action="store_true")
    p_build.add_argument("--cloud", action="store_true")
    p_build.add_argument("--force", action="store_true")
    p_build.set_defaults(func=cmd_build)

    p_speedrun = sub.add_parser("speedrun", help="Build context bundle + draft script for 2-5 YouTube Shorts speedrun")
    p_speedrun.add_argument("--items", nargs="+", required=True, help="2-5 Shorts URLs, local mp4 paths, or summaries")
    p_speedrun.add_argument("--topic", default="Спидран по YouTube Shorts")
    p_speedrun.add_argument("--out", default="workspace/speedrun_context.json")
    p_speedrun.add_argument("--script-out", default="workspace/script.txt")
    def _cmd_speedrun(a: argparse.Namespace) -> None:
        from .speedrun import build_speedrun_bundle, save_speedrun_bundle
        bundle = build_speedrun_bundle(a.items, topic=a.topic)
        save_speedrun_bundle(bundle, Path(a.out), Path(a.script_out) if a.script_out else None)
        print(f"OK [speedrun]: {bundle['count']} шортсов -> {a.out} | черновик сценария -> {a.script_out}")
    p_speedrun.set_defaults(func=_cmd_speedrun)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
