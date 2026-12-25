#!/usr/bin/env python3
"""Commit remaining multi-part story items and topic history into automation_state.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--meta", type=Path, default=ROOT / "out" / "meta.json")
    parser.add_argument("--remaining", type=Path, default=ROOT / "out" / "remaining_parts.json")
    parser.add_argument("--state", type=Path, default=ROOT / "automation_state.json")
    args = parser.parse_args()

    meta = json.loads(args.meta.read_text(encoding="utf-8"))
    remaining = json.loads(args.remaining.read_text(encoding="utf-8")) if args.remaining.exists() else []
    state = json.loads(args.state.read_text(encoding="utf-8"))

    # Persist remaining parts for multi-part series continuity
    state["series_queue"] = remaining

    topic = str(meta.get("topic", "")).strip()
    if topic:
        used = state.setdefault("used_topics", [])
        if topic not in used:
            used.append(topic)

    pending = args.state.with_suffix(".pending")
    pending.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pending.replace(args.state)
    print(f"[state] Queue updated ({len(remaining)} part(s) remaining). Recorded topic: {topic}")


if __name__ == "__main__":
    main()
