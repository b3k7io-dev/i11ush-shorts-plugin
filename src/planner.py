"""Semantic shot planner matching @i11ush pacing and visual storytelling."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from .align import load_style


EMOTION_TRIGGERS = {
    "panic": ["взлом", "украли", "паник", "срочно", "страшн", "ужас", "опасно", "угроз", "конец", "апокалипсис"],
    "sarcasm": ["отличн", "гениальн", "конечно же", "идея", "повезло", "абсолютно нормальн", "живите с этим"],
    "shock": ["обнаружил", "оказалось", "пугающ", "шок", "внезапно", "невероятн", "фейл", "ошибк"],
    "suspicion": ["напрягл", "подозрительн", "странн", "вопрос", "почему", "не так", "тихий"],
    "greed_consume": ["впитыва", "учиться", "данных", "миллион", "тонн", "много", "всё подряд"],
    "writing_peak": ["описани", "текстов", "промпт", "запрос", "сценари", "написал", "нарисовал"],
    "choice": ["выбор", "быстрее чем", "вместо", "или", "лучше чем", "сравнен"],
    "realization": ["теперь", "оказывается", "на самом деле", "понима", "узнал", "восстановил"],
}

UI_TRIGGERS = ["уведомлени", "обновите", "парол", "аккаунт", "настройк", "сообщени", "телеграм", "ios", "чат"]
PROMPT_TRIGGERS = ["сделай так", "напиши", "промпт", "совмести", "запрос:", "нейросеть умеет"]


def _detect_emotion(text: str) -> Optional[str]:
    low = text.lower()
    for emotion, keys in EMOTION_TRIGGERS.items():
        if any(k in low for k in keys):
            return emotion
    return None


def _extract_entities(text: str) -> List[str]:
    """Extract proper nouns / capitalized product names / acronyms for grounded search."""
    cleaned = re.sub(r"[^\wА-Яа-яЁёA-Za-z0-9\- ]", " ", text)
    words = cleaned.split()
    entities: List[str] = []
    for i, w in enumerate(words):
        if len(w) <= 1:
            continue
        is_latin = bool(re.match(r"^[A-Za-z][A-Za-z0-9\-]+$", w))
        is_caps = i > 0 and w[0].isupper()
        if is_latin or is_caps:
            if w not in entities:
                entities.append(w)
    return entities


def _choose_shot_kind(
    phrase: str,
    shot_idx: int,
    meme_count: int,
    target_meme_ratio: float,
    category: str,
    prev_kind: str = '',
) -> Dict[str, str]:
    low = phrase.lower()
    emotion = _detect_emotion(phrase)
    entities = _extract_entities(phrase)

    if any(t in low for t in PROMPT_TRIGGERS):
        return {
            "kind": "prompt_mockup",
            "query": phrase[:90],
            "card_title": "AI Prompt",
            "emotion": "writing_peak",
        }

    if any(t in low for t in UI_TRIGGERS) and category in ("Новости", "ИИ"):
        return {
            "kind": "screenshot_ui",
            "query": " ".join(entities[:3]) or phrase[:60],
            "card_title": "Важное уведомление" if "обновите" in low else "Системное сообщение",
            "emotion": emotion or "panic",
        }

    current_ratio = meme_count / max(1, shot_idx)
    if emotion and prev_kind != "meme_reaction" and current_ratio < min(target_meme_ratio, 0.35):
        return {
            "kind": "meme_reaction",
            "query": emotion,
            "card_title": "",
            "emotion": emotion,
        }

    if entities:
        query = " ".join(entities[:3]) + " photo"
        return {
            "kind": "literal_photo",
            "query": query,
            "card_title": "",
            "emotion": emotion or "",
        }

    # Fall back to meaningful key nouns (still avoiding generic background fluff)
    keywords = [w for w in re.findall(r"[А-Яа-яЁёA-Za-z]{4,}", phrase)][:4]
    return {
        "kind": "literal_photo" if category != "Приколы" else "stock_footage",
        "query": " ".join(keywords) if keywords else category,
        "card_title": "",
        "emotion": emotion or "",
    }


def plan_shots_from_words(
    words: List[Dict],
    category: str = "ИИ",
    topic: str = "",
    style_cfg: Optional[Dict] = None,
) -> Dict:
    """Group word timings into 0.9–2.0s visual beats (matching @i11ush fast cut rhythm) and assign grounded shot queries."""
    cfg = style_cfg or load_style()
    pacing = cfg["pacing"]
    min_s = float(pacing["min_shot_sec"])
    target_s = float(pacing["target_shot_sec"])
    max_s = float(pacing["max_shot_sec"])
    cat_cfg = pacing["categories"].get(category, pacing["categories"]["ИИ"])
    meme_ratio = float(cat_cfg.get("meme_ratio", pacing["meme_ratio_target"]))

    shots: List[Dict] = []
    if not words:
        return {"category": category, "topic": topic, "shots": shots}

    bucket: List[Dict] = []
    meme_count = 0

    def flush_bucket() -> None:
        nonlocal meme_count
        if not bucket:
            return
        start = float(bucket[0]["start"])
        end = float(bucket[-1]["end"])
        phrase = " ".join(str(b["word"]) for b in bucket).strip()
        spec = _choose_shot_kind(phrase, len(shots), meme_count, meme_ratio, category, prev_kind=shots[-1]['kind'] if shots else '')
        if spec["kind"] == "meme_reaction":
            meme_count += 1
        shots.append(
            {
                "id": f"shot_{len(shots) + 1:03d}",
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(max(0.4, end - start), 3),
                "phrase": phrase,
                "kind": spec["kind"],
                "query": spec["query"],
                "emotion": spec["emotion"],
                "card_title": spec["card_title"],
                "layout": "auto",  # auto -> split_blur for horizontal/square, full_bleed for vertical
                "media_path": None,
                "source_url": None,
            }
        )
        bucket.clear()

    for idx, w in enumerate(words):
        bucket.append(w)
        dur = float(bucket[-1]["end"]) - float(bucket[0]["start"])
        ends_sentence = str(w["word"]).endswith((".", "!", "?", "…"))
        ends_clause = str(w["word"]).endswith((",", ";", ":"))
        is_last = idx == len(words) - 1

        if is_last:
            flush_bucket()
        elif ends_sentence and dur >= min_s * 0.85:
            flush_bucket()
        elif ends_clause and dur >= target_s * 0.9:
            flush_bucket()
        elif dur >= max_s:
            flush_bucket()

    # Merge tiny trailing shot if < 1.1s
    if len(shots) >= 2 and shots[-1]["duration"] < 0.75:
        prev = shots[-2]
        last = shots.pop()
        prev["end"] = last["end"]
        prev["duration"] = round(prev["end"] - prev["start"], 3)
        prev["phrase"] = f"{prev['phrase']} {last['phrase']}".strip()

    return {
        "schema_version": "1.0",
        "style_profile": cfg["profile_name"],
        "category": category,
        "topic": topic,
        "total_duration": round(float(words[-1]["end"]), 3),
        "shot_count": len(shots),
        "meme_count": meme_count,
        "shots": shots,
    }


def save_project(project: Dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path
