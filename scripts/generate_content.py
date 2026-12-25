#!/usr/bin/env python3
"""
Generate @talktoellery-inspired relatable workplace Shorts (single or multi-part series)
using Gemini (google-genai) with Pydantic structured JSON output.

Supports queued multi-part stories in automation_state.json["series_queue"]:
  - If a previous story generated Part 2/3, pops the next queued part immediately
    (zero extra Gemini call, keeps sequential continuity on both YouTube & Instagram).
  - Otherwise asks Gemini for a fresh 1-to-3-part workplace story series.

Outputs:
  - out/vars.json             -> HyperFrames composition variables
  - out/meta.json             -> YouTube + Instagram cross-linked publishing metadata
  - out/narration.txt         -> Natural spoken script for free local Kokoro TTS
  - out/remaining_parts.json  -> Any remaining parts (Part 2..N) to enqueue on success
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "automation_state.json"
DEFAULT_OUT_DIR = ROOT / "out"
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

SEED_TOPICS = [
    "Boss pings you at 5:55 PM on Friday asking for a 'quick' 40-slide deck before dinner",
    "Manager asks you to chip in $50 for their boss's birthday gift",
    "Your coworker takes credit for your project during the all-hands meeting",
    "HR sends a 'quick optional survey' that isn't actually anonymous",
    "Boss denies your PTO two days before your booked flight",
    "Manager asks you to install a tracking app on your personal phone",
    "You get promoted in title with zero raise and double the workload",
    "Coworker keeps booking 4:45 PM meetings with no agenda",
    "Your boss asks you to train your cheaper replacement before letting you know",
    "Company calls everyone 'family' right before announcing mandatory Saturday shifts",
    "Manager texts 'call me asap' with zero context while you are at dinner",
    "Client keeps adding 'one tiny tweak' five rounds past the signed scope",
]


def load_models():
    from pydantic import BaseModel, Field

    class WorkplacePart(BaseModel):
        part_number: int = Field(..., ge=1, le=5)
        total_parts: int = Field(..., ge=1, le=5)
        series_title: str = Field(..., description="Short recurring story title (3-6 words).")
        title: str = Field(
            ...,
            description=(
                "Honest, high-retention YouTube Short title under 70 characters. "
                "Lead with the relatable conflict. Include 'Part X/Y' only when total_parts > 1."
            ),
        )
        description: str = Field(
            ...,
            description=(
                "YouTube description under 800 characters. Start with 1-2 punchy lines summarizing "
                "the exact workplace tension, plus a brief takeaway. Do NOT include Instagram links "
                "(the script appends cross-links automatically)."
            ),
        )
        instagram_caption: str = Field(
            ...,
            description=(
                "Punchy Instagram Reels caption (2-4 short lines) that makes viewers comment their "
                "own story. Do NOT include YouTube links (the script appends cross-links automatically)."
            ),
        )
        hook_line: str = Field(
            ...,
            description="Second-person frame-0 hook, 7-12 words (e.g. 'Your boss pings you at 5:55 PM on Friday.').",
        )
        boss_name: str = Field(..., description="Fictional sender label like 'Marcus (VP)' or 'Dana (HR)'.")
        boss_msg_1: str = Field(..., description="First realistic message bubble, 5-10 words.")
        boss_msg_2: str = Field(..., description="Escalation message bubble, 4-9 words.")
        smart_reply: str = Field(
            ...,
            description=(
                "Exact boundary-setting script the viewer can copy-paste (10-18 words), calm and "
                "politely firm, zero hostility."
            ),
        )
        boss_retreat: str = Field(
            ...,
            description=(
                "Cliffhanger line (if not final part) or satisfying manager backtrack (if final part), "
                "6-12 words."
            ),
        )
        cta_text: str = Field(..., description="Short closing CTA, 4-7 words (e.g. 'Save this for next Friday.').")
        narration: str = Field(
            ...,
            description=(
                "Natural deadpan English voiceover script sized for ~14 seconds (28-40 words). "
                "Matches the exact hook -> message -> boundary reply -> payoff beats."
            ),
        )

    class WorkplaceSeries(BaseModel):
        parts: list[WorkplacePart] = Field(
            ...,
            min_length=1,
            max_length=3,
            description="1 part for a crisp standalone story; 2 or 3 parts if the story has richer escalation.",
        )

    return WorkplaceSeries, WorkplacePart


def load_state(state_path: Path) -> dict:
    if state_path.exists():
        return json.loads(state_path.read_text(encoding="utf-8"))
    return {
        "edition": "office-hours-shorts",
        "series_queue": [],
        "shorts": {},
        "reels": {},
        "pending_reel": None,
        "used_topics": [],
    }


def next_episode_number(state: dict) -> int:
    ids = [int(k) for k in state.get("shorts", {}) if str(k).isdigit()]
    ids.extend(int(k) for k in state.get("reels", {}) if str(k).isdigit())
    return (max(ids) + 1) if ids else 1


def pick_topic(state: dict, explicit_topic: str | None) -> str:
    if explicit_topic and explicit_topic.strip():
        return explicit_topic.strip()
    used = {t.strip().lower() for t in state.get("used_topics", [])}
    for topic in SEED_TOPICS:
        if topic.lower() not in used:
            return topic
    ep = next_episode_number(state)
    return f"An absurd everyday office politics moment everyone survives (Story #{ep})"


def clean_text(value: str, max_len: int | None = None) -> str:
    s = " ".join(str(value).split()).strip()
    return s[:max_len].strip() if max_len else s


def format_badge(ep_num: int, part_num: int, total_parts: int) -> str:
    if total_parts > 1:
        return f"OFFICE HOURS · PART {part_num}/{total_parts}"
    return f"OFFICE HOURS · EP {ep_num:02d}"


def build_youtube_description(base_desc: str, part_num: int, total_parts: int, insta_user: str) -> str:
    parts = [base_desc.strip()]
    if total_parts > 1:
        parts.append(f"Part {part_num} of {total_parts} in this workplace series — subscribe so you don't miss the next part.")
    if insta_user:
        handle = insta_user.lstrip("@")
        parts.append(f"Follow on Instagram for daily Reels & scripts: https://instagram.com/{handle}")
    parts.append("#WorkplaceStories #OfficePolitics #CareerAdvice #Shorts")
    return "\n\n".join(parts)[:4900]


def build_instagram_caption(base_cap: str, part_num: int, total_parts: int, yt_handle: str) -> str:
    parts = [base_cap.strip()]
    if total_parts > 1:
        parts.append(f"Part {part_num}/{total_parts} — follow for the next part.")
    if yt_handle:
        handle = yt_handle.lstrip("@")
        parts.append(f"Watch full series on YouTube: https://youtube.com/@{handle}")
    parts.append("#workplacestories #corporatelife #careeradvice #officehumor #reels")
    return "\n\n".join(parts)[:2150]


def build_tags(topic: str, title: str) -> list[str]:
    base = [
        "workplace stories",
        "office politics",
        "toxic boss",
        "corporate life",
        "career advice",
        "how to say no at work",
        "workplace boundaries",
        "office humor",
    ]
    for word in ("Slack", "HR", "PTO", "meeting", "manager", "coworker", "promotion", "Friday"):
        if word.lower() in f"{topic} {title}".lower() and word not in base:
            base.append(word)
    tags: list[str] = []
    total = 0
    for tag in base:
        if total + len(tag) + 3 > 450:
            break
        tags.append(tag)
        total += len(tag) + 3
    return tags


def generate_series_with_gemini(topic: str, used_topics: list[str], model: str, forced_parts: int | None):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")

    from google import genai
    from google.genai import types

    WorkplaceSeries, _ = load_models()
    client = genai.Client(api_key=api_key)

    avoid_block = ""
    if used_topics:
        recent = "\n".join(f"- {t}" for t in used_topics[-20:])
        avoid_block = f"\nAvoid repeating these topics:\n{recent}\n"

    parts_rule = (
        f"Create EXACTLY {forced_parts} part(s) (total_parts={forced_parts})."
        if forced_parts
        else "Create 1 part if concise, or 2-3 cliffhanger parts if the workplace drama merits escalation."
    )

    prompt = (
        "You write viral, deadpan, hyper-relatable 15-second vertical workplace story Shorts "
        "inspired by the @talktoellery storytelling rhythm: second-person hook -> escalating corporate "
        "message -> calm, killer boundary script -> satisfying manager backtrack (or cliffhanger).\n"
        "Use completely original fictional characters and realistic everyday office situations.\n"
        f"Topic: {topic}\n"
        f"{parts_rule}\n"
        f"{avoid_block}\n"
        "Constraints:\n"
        "- No brand names or trademarked app names (say 'ping' or 'message').\n"
        "- Keep every field punchy so it fits comfortably inside a 9:16 mobile card.\n"
        "- narration must be 28-40 words total, natural spoken English, zero stage directions.\n"
        "- Never include URLs or hashtags inside description/instagram_caption (added by script).\n"
    )

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=WorkplaceSeries,
            temperature=0.8,
        ),
    )

    if getattr(response, "parsed", None) is not None:
        return WorkplaceSeries.model_validate(response.parsed)
    raw = (response.text or "").strip()
    if not raw:
        raise RuntimeError("Gemini returned an empty response.")
    return WorkplaceSeries.model_validate_json(raw)


def atomic_write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Office Hours workplace story vars/meta/narration.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--state", type=Path, default=STATE_PATH)
    parser.add_argument("--topic", help="Optional explicit story topic.")
    parser.add_argument("--parts", type=int, choices=[1, 2, 3], help="Force 1, 2, or 3 parts for a new story.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    state = load_state(args.state)
    episode_number = next_episode_number(state)
    insta_user = os.environ.get("INSTAGRAM_USERNAME", "").strip()
    yt_handle = os.environ.get("YOUTUBE_HANDLE", "").strip()

    queue = list(state.get("series_queue", []))
    remaining_parts: list[dict] = []

    if queue and not args.topic:
        current = queue[0]
        remaining_parts = queue[1:]
        topic = current.get("topic", current.get("series_title", "Workplace Series"))
        source = "queue"
    else:
        topic = pick_topic(state, args.topic)
        print(f"[generate] Episode {episode_number:03d} | model={args.model} | topic={topic}")
        series = generate_series_with_gemini(topic, state.get("used_topics", []), args.model, args.parts)
        total = len(series.parts)
        all_parts = []
        for idx, p in enumerate(series.parts, start=1):
            d = p.model_dump()
            d["part_number"] = idx
            d["total_parts"] = total
            d["topic"] = topic
            all_parts.append(d)
        current = all_parts[0]
        remaining_parts = all_parts[1:]
        source = "gemini"

    part_num = int(current.get("part_number", 1))
    total_parts = int(current.get("total_parts", 1))
    part_badge = format_badge(episode_number, part_num, total_parts)

    vars_payload = {
        "part_badge": part_badge,
        "hook_line": clean_text(current["hook_line"], 72),
        "boss_name": clean_text(current["boss_name"], 28),
        "boss_msg_1": clean_text(current["boss_msg_1"], 68),
        "boss_msg_2": clean_text(current["boss_msg_2"], 58),
        "smart_reply": clean_text(current["smart_reply"], 120),
        "boss_retreat": clean_text(current["boss_retreat"], 80),
        "cta_text": clean_text(current["cta_text"], 46),
        "captions_json": "[]",
    }

    title = clean_text(current["title"], 70)
    if total_parts > 1 and f"Part {part_num}" not in title:
        suffix = f" (Part {part_num}/{total_parts})"
        title = title[: 70 - len(suffix)].rstrip() + suffix

    narration = clean_text(current["narration"])

    meta_payload = {
        "episode": episode_number,
        "source": source,
        "topic": topic,
        "series_title": clean_text(current.get("series_title", "")),
        "part_number": part_num,
        "total_parts": total_parts,
        "title": title,
        "description": build_youtube_description(current["description"], part_num, total_parts, insta_user),
        "instagram_caption": build_instagram_caption(current["instagram_caption"], part_num, total_parts, yt_handle),
        "tags": build_tags(topic, title),
        "narration": narration,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(args.out_dir / "vars.json", vars_payload)
    atomic_write_json(args.out_dir / "meta.json", meta_payload)
    atomic_write_json(args.out_dir / "remaining_parts.json", remaining_parts)
    (args.out_dir / "narration.txt").write_text(narration + "\n", encoding="utf-8")

    print(f"[generate] Source={source} | Ep {episode_number:03d} | Part {part_num}/{total_parts} | Queued next={len(remaining_parts)}")
    print(f"[generate] Title: {title}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Error: {exc}")
