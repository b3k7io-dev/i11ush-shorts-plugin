"""YouTube Shorts Speedrun helper for @i11ush style (v1.4.0).

Accepts 2–5 source Shorts (URLs, local mp4 files, or short descriptions/transcripts)
and builds a structured context bundle + starter script in the signature
"спидран по youtube shorts, поехали" format.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List


def build_speedrun_bundle(
    items: List[str],
    topic: str = "Спидран по YouTube Shorts",
    intro: str = "спидран по youtube shorts, поехали",
    outro: str = "подпишись, если хочешь следующую часть",
) -> Dict:
    """Create a structured speedrun context JSON for 2–5 Shorts items."""
    cleaned = [x.strip() for x in items if (x or "").strip()]
    segments = []
    script_lines = [intro]

    for idx, raw in enumerate(cleaned, start=1):
        is_url = raw.startswith("http://") or raw.startswith("https://")
        is_file = Path(raw).exists() if not is_url else False
        source_type = "url" if is_url else ("local_video" if is_file else "text_summary")
        segments.append(
            {
                "index": idx,
                "source_type": source_type,
                "source": raw,
                "summary_hint": (
                    f"Выжми суть шортса #{idx} в 1–2 резких предложения + ирония/факт"
                    if source_type != "text_summary"
                    else raw
                ),
                "target_sec": 12.0,
            }
        )
        if source_type == "text_summary":
            script_lines.append(raw)
        else:
            script_lines.append(f"[шортс #{idx}: подставь 1–2 предложения сути по источнику {raw}]")

    if outro.strip():
        script_lines.append(outro.strip())

    return {
        "mode": "shorts_speedrun",
        "topic": topic,
        "count": len(segments),
        "segments": segments,
        "script_draft": "\n".join(script_lines) + "\n",
    }


def save_speedrun_bundle(bundle: Dict, out_json: Path, out_script: Path | None = None) -> Path:
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    if out_script is not None:
        out_script.parent.mkdir(parents=True, exist_ok=True)
        out_script.write_text(bundle["script_draft"], encoding="utf-8")
    return out_json
