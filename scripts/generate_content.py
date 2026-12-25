#!/usr/bin/env python3
"""
Select the next prebuilt workplace story episode from episodes/catalog.json.

Zero external API calls and zero API keys required (avoids free-tier rate limits).
Tracks uploaded episode IDs in automation_state.json["shorts"] so standalone episodes
and multi-part cliffhanger series (Part 1/2 -> Part 2/2, etc.) publish cleanly in order.

Outputs:
  - out/vars.json       -> HyperFrames composition variables
  - out/meta.json       -> YouTube publishing metadata
  - out/narration.txt   -> Spoken script for free local Kokoro TTS
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "episodes" / "catalog.json"
STATE_PATH = ROOT / "automation_state.json"
DEFAULT_OUT_DIR = ROOT / "out"


def load_catalog(path: Path) -> list[dict]:
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list) or not items:
        raise ValueError(f"Catalog is empty or invalid: {path}")
    return sorted(items, key=lambda x: int(x["id"]))


def load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "edition": "office-hours-shorts",
        "series_queue": [],
        "shorts": {},
        "reels": {},
        "pending_reel": None,
        "used_topics": [],
    }


def select_episode(catalog: list[dict], state: dict, explicit_id: int | None) -> dict | None:
    if explicit_id is not None:
        match = next((e for e in catalog if int(e["id"]) == explicit_id), None)
        if not match:
            raise ValueError(f"Episode {explicit_id} not found in {CATALOG_PATH}")
        return match
    uploaded = state.get("shorts", {})
    for ep in catalog:
        key = str(int(ep["id"]))
        if key not in uploaded or not uploaded[key].get("youtube_id"):
            return ep
    return None


def format_badge(ep_id: int, part_num: int, total_parts: int) -> str:
    if total_parts > 1:
        return f"OFFICE HOURS · PART {part_num}/{total_parts}"
    return f"OFFICE HOURS · EP {ep_id:02d}"


def build_description(ep: dict) -> str:
    parts = [ep["description"].strip()]
    total = int(ep.get("total_parts", 1))
    num = int(ep.get("part_number", 1))
    if total > 1:
        parts.append(f"Part {num} of {total} — subscribe so you don't miss the next part.")
    parts.append("#WorkplaceStories #OfficePolitics #CareerAdvice #Shorts")
    return "\n\n".join(parts)[:4900]


def atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Pick the next prebuilt Office Hours episode (no API key needed).")
    parser.add_argument("--catalog", type=Path, default=CATALOG_PATH)
    parser.add_argument("--state", type=Path, default=STATE_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--episode", type=int, help="Optional explicit episode ID from catalog.json.")
    parser.add_argument("--github-output", type=Path, help="Optional GITHUB_OUTPUT file to write has_episode=true/false.")
    args = parser.parse_args()

    catalog = load_catalog(args.catalog)
    state = load_state(args.state)
    ep = select_episode(catalog, state, args.episode)

    if ep is None:
        print(f"[content] All {len(catalog)} prebuilt episodes have already been uploaded. Add more to {args.catalog}.")
        if args.github_output:
            with args.github_output.open("a", encoding="utf-8") as fh:
                fh.write("has_episode=false\n")
        return

    ep_id = int(ep["id"])
    part_num = int(ep.get("part_number", 1))
    total_parts = int(ep.get("total_parts", 1))
    badge = format_badge(ep_id, part_num, total_parts)

    vars_payload = {
        "part_badge": badge,
        "hook_line": ep["hook_line"].strip(),
        "boss_name": ep["boss_name"].strip(),
        "boss_msg_1": ep["boss_msg_1"].strip(),
        "boss_msg_2": ep["boss_msg_2"].strip(),
        "smart_reply": ep["smart_reply"].strip(),
        "boss_retreat": ep["boss_retreat"].strip(),
        "cta_text": ep["cta_text"].strip(),
        "captions_json": "[]",
    }

    narration = " ".join(ep["narration"].split()).strip()
    meta_payload = {
        "episode": ep_id,
        "source": "catalog",
        "topic": ep.get("series_title", ep["title"]),
        "series_title": ep.get("series_title", ""),
        "part_number": part_num,
        "total_parts": total_parts,
        "title": ep["title"].strip()[:70],
        "description": build_description(ep),
        "tags": ep.get("tags") or ["workplace stories", "office politics", "career advice"],
        "narration": narration,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(args.out_dir / "vars.json", vars_payload)
    atomic_write_json(args.out_dir / "meta.json", meta_payload)
    (args.out_dir / "narration.txt").write_text(narration + "\n", encoding="utf-8")

    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as fh:
            fh.write("has_episode=true\n")

    print(f"[content] Selected Episode {ep_id:02d} ({badge}): {meta_payload['title']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Error: {exc}")
