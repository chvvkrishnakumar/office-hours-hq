#!/usr/bin/env python3
"""
Publish the same rendered vertical MP4 to Instagram Reels via Instagram Login (Graph API v25.0).

Adapted from chvvkrishnakumar/mahabharata-shorts/instagram_reels.py:
  - Uses INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_USERNAME secrets.
  - Verifies the token's username matches INSTAGRAM_USERNAME before publishing.
  - Uploads the MP4 temporarily to the repo's `reels-transfer` prerelease so Meta can fetch it,
    auto-creating the prerelease if missing, and deletes the asset immediately in finally:.
  - No artificial 1-reel-per-day cap: supports scheduled AND manual runs and multi-part series.
  - Automatically appends YouTube cross-links (channel + exact Short link when available).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "automation_state.json"
RELEASE = "reels-transfer"


def graph(token: str, path: str, **fields) -> dict:
    data = urlencode(fields).encode() if fields else None
    req = Request(
        "https://graph.instagram.com/v25.0/" + path,
        data=data,
        headers={"Authorization": "Bearer " + token},
    )
    try:
        with urlopen(req, timeout=60) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Instagram API returned HTTP {exc.code}. Check token and permissions.") from None


def gh(*args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("INSTAGRAM_")}
    return subprocess.check_output(["gh", *args], text=True, env=env).strip()


def ensure_transfer_release() -> None:
    try:
        gh("release", "view", RELEASE)
    except subprocess.CalledProcessError:
        print(f"[instagram] Creating prerelease '{RELEASE}' for temporary MP4 transfers ...")
        gh(
            "release", "create", RELEASE,
            "--prerelease",
            "--title", "Reels Transfer",
            "--notes", "Temporary public MP4 transfer host for Instagram Reels uploads. Assets are auto-deleted.",
        )


@contextmanager
def transfer(video_path: Path):
    if video_path.is_symlink() or video_path.suffix.lower() != ".mp4":
        raise ValueError("Expected a regular .mp4 file for Instagram transfer.")
    run_id = os.environ.get("GITHUB_RUN_ID", str(int(time.time())))
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    name = f"reel-{run_id}-{attempt}.mp4"
    asset = video_path.parent / name
    if asset.exists():
        asset.unlink()
    asset.hardlink_to(video_path)
    ensure_transfer_release()
    try:
        gh("release", "upload", RELEASE, str(asset), "--clobber")
        repo = os.environ["GITHUB_REPOSITORY"]
        url = f"https://github.com/{repo}/releases/download/{RELEASE}/{name}"
        yield url
    finally:
        asset.unlink(missing_ok=True)
        try:
            gh("release", "delete-asset", RELEASE, name, "--yes")
        except subprocess.CalledProcessError:
            print(f"::warning::Could not delete temporary release asset {name}; check {RELEASE}.")


def build_caption(meta: dict, youtube_id: str | None) -> str:
    caption = (meta.get("instagram_caption") or meta.get("title") or "").strip()
    yt_handle = os.environ.get("YOUTUBE_HANDLE", "").strip().lstrip("@")
    extras: list[str] = []
    if youtube_id and "youtu.be/" not in caption.lower() and "youtube.com/" not in caption.lower():
        extras.append(f"Watch on YouTube Shorts: https://youtu.be/{youtube_id}")
    elif yt_handle and "youtube.com/" not in caption.lower():
        extras.append(f"Watch full series on YouTube: https://youtube.com/@{yt_handle}")
    if extras:
        caption = caption + "\n\n" + "\n".join(extras)
    return caption[:2200]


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


def save_state(state: dict, state_path: Path) -> None:
    pending = state_path.with_suffix(".pending")
    pending.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pending.replace(state_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload vertical MP4 to Instagram Reels.")
    parser.add_argument("--video", type=Path, default=ROOT / "out" / "episode.mp4")
    parser.add_argument("--meta", type=Path, default=ROOT / "out" / "meta.json")
    parser.add_argument("--state", type=Path, default=STATE_PATH)
    parser.add_argument("--youtube-id-file", type=Path, default=ROOT / "out" / "youtube_id.txt")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    meta = json.loads(args.meta.read_text(encoding="utf-8"))
    yt_id = None
    if args.youtube_id_file.exists():
        candidate = args.youtube_id_file.read_text(encoding="utf-8").strip()
        if candidate and candidate != "DRY_RUN":
            yt_id = candidate

    caption = build_caption(meta, yt_id)
    if args.dry_run:
        print(f"[instagram dry-run] File: {args.video}")
        print(f"                    Caption:\n{caption}\n")
        return

    token = os.environ.pop("INSTAGRAM_ACCESS_TOKEN", "").strip()
    expected = os.environ.get("INSTAGRAM_USERNAME", "").strip().lstrip("@").lower()
    if not token or not expected:
        raise RuntimeError("Missing INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_USERNAME.")

    identity = graph(token, "me?fields=user_id,username")
    if identity["username"].lower() != expected:
        raise RuntimeError("Instagram account mismatch. Publishing blocked.")
    user_id = str(identity["user_id"])
    if not user_id.isdecimal():
        raise RuntimeError("Invalid Instagram user ID.")

    state = load_state(args.state)
    ep_num = int(meta.get("episode") or 1)
    key = str(ep_num)

    # Clear/verify any interrupted container before creating a new one
    pending = state.get("pending_reel")
    if pending:
        if pending.get("episode") == ep_num and pending.get("user_id") == user_id:
            status = graph(token, f"{pending['container']}?fields=status_code").get("status_code")
            if status == "PUBLISHED":
                state.setdefault("reels", {})[key] = {
                    "uploaded_at": datetime.now(timezone.utc).isoformat(),
                    "confirmed": True,
                }
                state["pending_reel"] = None
                save_state(state, args.state)
                print(f"[instagram] Confirmed previously published Reel {ep_num}.")
                return
            if status not in ("ERROR", "EXPIRED"):
                raise RuntimeError("Previous Reel publication uncertain. Check Instagram before retrying.")
            state["pending_reel"] = None
            save_state(state, args.state)
        else:
            raise RuntimeError("Unresolved pending_reel in automation_state.json; review before retrying.")

    with transfer(args.video) as url:
        container = graph(
            token,
            f"{user_id}/media",
            media_type="REELS",
            video_url=url,
            caption=caption,
            share_to_feed="true",
        )["id"]
        if not re.fullmatch(r"[0-9]+", container):
            raise RuntimeError("Invalid Instagram container ID.")
        for _ in range(24):
            time.sleep(15)
            status = graph(token, f"{container}?fields=status_code").get("status_code")
            print(f"[instagram] Processing status: {status}")
            if status == "FINISHED":
                break
            if status != "IN_PROGRESS":
                raise RuntimeError(f"Instagram could not process Reel (status={status}).")
        else:
            raise RuntimeError("Timed out waiting for Instagram to finish processing.")

    state["pending_reel"] = {"episode": ep_num, "container": container, "user_id": user_id}
    save_state(state, args.state)

    media = graph(token, f"{user_id}/media_publish", creation_id=container)
    state.setdefault("reels", {})[key] = {
        "instagram_id": media["id"],
        "part_number": meta.get("part_number", 1),
        "total_parts": meta.get("total_parts", 1),
        "series_title": meta.get("series_title", ""),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    state["pending_reel"] = None
    save_state(state, args.state)
    print(f"[instagram] Published Reel ep {ep_num} -> media_id={media['id']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"::error::Instagram publishing stopped: {exc}", file=sys.stderr)
        sys.exit(1)
