#!/usr/bin/env python3
"""
Convert Parakeet word-level timestamps (template/assets/transcript.json) into:
  1. Compact 3-to-4-word phrase cues injected into out/vars.json["captions_json"]
  2. Clean SRT sidecar at out/captions.srt (for YouTube closed captions upload)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def format_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def chunk_words(words: list[dict], max_words: int = 4, max_chars: int = 26) -> list[dict]:
    cues: list[dict] = []
    buf: list[dict] = []

    def flush() -> None:
        if not buf:
            return
        text = " ".join(str(w.get("text", "")).strip() for w in buf).strip()
        if text:
            cues.append({
                "text": text,
                "start": round(float(buf[0]["start"]), 3),
                "end": round(max(float(buf[-1]["end"]), float(buf[0]["start"]) + 0.35), 3),
            })
        buf.clear()

    for w in words:
        token = str(w.get("text", "")).strip()
        if not token:
            continue
        cur_len = sum(len(str(x.get("text", "")).strip()) + 1 for x in buf)
        if buf and (len(buf) >= max_words or cur_len + len(token) > max_chars):
            flush()
        buf.append(w)
        if token.endswith((".", "?", "!")):
            flush()
    flush()
    return cues


def main() -> None:
    parser = argparse.ArgumentParser(description="Inject Parakeet captions into vars.json and write captions.srt.")
    parser.add_argument("--transcript", type=Path, default=ROOT / "template" / "assets" / "transcript.json")
    parser.add_argument("--vars", type=Path, default=ROOT / "out" / "vars.json")
    parser.add_argument("--srt", type=Path, default=ROOT / "out" / "captions.srt")
    args = parser.parse_args()

    if not args.transcript.exists():
        print(f"[captions] Transcript not found at {args.transcript}; leaving captions_json empty.")
        return

    raw = json.loads(args.transcript.read_text(encoding="utf-8"))
    words = raw if isinstance(raw, list) else raw.get("words", [])
    cues = chunk_words(words)

    vars_data = json.loads(args.vars.read_text(encoding="utf-8"))
    vars_data["captions_json"] = json.dumps(cues, ensure_ascii=False)
    tmp = args.vars.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(vars_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(args.vars)

    if cues:
        blocks = [
            f"{i}\n{format_srt_time(c['start'])} --> {format_srt_time(c['end'])}\n{c['text']}"
            for i, c in enumerate(cues, start=1)
        ]
        args.srt.parent.mkdir(parents=True, exist_ok=True)
        args.srt.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
        print(f"[captions] Wrote {len(cues)} synced cues into {args.vars} and {args.srt}")
    else:
        print("[captions] Transcript contained 0 words.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Error: {exc}")
