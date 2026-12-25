#!/usr/bin/env python3
"""
Upload rendered MP4 to YouTube reusing the exact OAuth 2.0 configuration and
YOUTUBE_TOKEN_JSON secret contract from chvvkrishnakumar/mahabharata-shorts/automate.py.

Automatically appends Instagram cross-link when INSTAGRAM_USERNAME is set.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "automation_state.json"
CLIENT_SECRET_PATH = ROOT / "client_secret.json"
TOKEN_PATH = ROOT / "token.json"

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def load_state(state_path: Path = STATE_PATH) -> dict:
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


def save_state(state: dict, state_path: Path = STATE_PATH) -> None:
    pending = state_path.with_suffix(".pending")
    pending.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pending.replace(state_path)


def store_credentials(creds) -> None:
    if not creds.refresh_token:
        raise RuntimeError("Google did not issue a refresh token.")
    with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", delete=False, encoding="utf-8") as tmp:
        tmp.write(creds.to_json())
    Path(tmp.name).replace(TOKEN_PATH)


def get_youtube_client():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError("Missing YouTube API libraries. Run: python -m pip install -r requirements.txt") from exc

    creds = None
    env_token = os.environ.pop("YOUTUBE_TOKEN_JSON", "").strip()
    if os.environ.get("GITHUB_ACTIONS") and not env_token:
        raise RuntimeError("Missing YOUTUBE_TOKEN_JSON")
    if env_token:
        creds = Credentials.from_authorized_user_info(json.loads(env_token), SCOPES)
    elif TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            if not env_token:
                store_credentials(creds)
        else:
            if not CLIENT_SECRET_PATH.exists():
                raise FileNotFoundError(
                    f"Missing {CLIENT_SECRET_PATH}. Set YOUTUBE_TOKEN_JSON or save Desktop OAuth client_secret.json."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), SCOPES)
            creds = flow.run_local_server(
                host="127.0.0.1",
                port=0,
                authorization_prompt_message="Complete authorization in your browser.",
                access_type="offline",
                prompt="select_account consent",
            )
            store_credentials(creds)

    return build("youtube", "v3", credentials=creds)


def ensure_instagram_crosslink(description: str) -> str:
    insta_user = os.environ.get("INSTAGRAM_USERNAME", "").strip().lstrip("@")
    if not insta_user or "instagram.com/" in description.lower():
        return description[:5000]
    link = f"\n\nFollow on Instagram for daily Reels & scripts: https://instagram.com/{insta_user}"
    return (description.rstrip() + link)[:5000]


def upload_to_youtube(
    youtube,
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    privacy: str = "unlisted",
    category_id: str = "24",
    language: str = "en",
    publish_at: str | None = None,
    dry_run: bool = False,
) -> tuple[str, bool]:
    safe_title = title[:100]
    full_desc = ensure_instagram_crosslink(description)
    status_body: dict = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": False,
    }
    target = None
    if publish_at:
        target = datetime.fromisoformat(publish_at.replace("Z", "+00:00"))
        if target.tzinfo is None or target <= datetime.now(timezone.utc) + timedelta(minutes=3):
            raise ValueError("Publication must be at least three minutes in the future with a timezone.")
        status_body["publishAt"] = publish_at

    if dry_run:
        print(f"[youtube dry-run] File: {video_path}")
        print(f"                  Title: {safe_title}")
        print(f"                  Privacy: {status_body['privacyStatus']}")
        print(f"                  Tags: {tags}")
        print(f"                  Description:\n{full_desc}\n")
        return "DRY_RUN", True

    if not video_path.exists() or video_path.stat().st_size == 0:
        raise FileNotFoundError(f"Video file missing or empty: {video_path}")

    from googleapiclient.http import MediaFileUpload

    body = {
        "snippet": {
            "title": safe_title,
            "description": full_desc,
            "tags": tags,
            "categoryId": category_id,
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": status_body,
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print(f"[youtube] Uploading {video_path.name} -> '{safe_title}' ...")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"          {int(status.progress() * 100)}%")

    video_id = response["id"]
    print(f"[youtube] Done: https://youtu.be/{video_id}")
    confirmed = True
    if publish_at and target is not None:
        reported = response.get("status", {}).get("publishAt") or ""
        try:
            confirmed = response.get("status", {}).get("privacyStatus") == "private" and (
                datetime.fromisoformat(reported.replace("Z", "+00:00")) == target
            )
        except ValueError:
            confirmed = False
    return video_id, confirmed


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload Office Hours MP4 to YouTube Shorts.")
    parser.add_argument("--video", type=Path, default=ROOT / "out" / "episode.mp4")
    parser.add_argument("--meta", type=Path, default=ROOT / "out" / "meta.json")
    parser.add_argument("--state", type=Path, default=STATE_PATH)
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], default=os.environ.get("YOUTUBE_PRIVACY", "unlisted"))
    parser.add_argument("--category-id", default=os.environ.get("YOUTUBE_CATEGORY_ID", "24"))
    parser.add_argument("--language", default=os.environ.get("YOUTUBE_LANGUAGE", "en"))
    parser.add_argument("--publish-at")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--auth-only", action="store_true")
    args = parser.parse_args()

    if args.auth_only:
        get_youtube_client()
        print("Authentication successful. token.json saved.")
        return

    meta = json.loads(args.meta.read_text(encoding="utf-8"))
    state = load_state(args.state)
    ep_num = int(meta.get("episode") or 1)
    key = str(ep_num)

    youtube = None if args.dry_run else get_youtube_client()
    video_id, confirmed = upload_to_youtube(
        youtube=youtube,
        video_path=args.video,
        title=meta["title"],
        description=meta["description"],
        tags=meta.get("tags") or ["workplace stories", "Shorts"],
        privacy=args.privacy,
        category_id=args.category_id,
        language=args.language,
        publish_at=args.publish_at,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        return

    state.setdefault("shorts", {})[key] = {
        "youtube_id": video_id,
        "title": meta["title"],
        "topic": meta.get("topic", ""),
        "series_title": meta.get("series_title", ""),
        "part_number": meta.get("part_number", 1),
        "total_parts": meta.get("total_parts", 1),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    save_state(state, args.state)

    # Expose video ID to Instagram uploader for exact cross-linking
    out_id = args.meta.parent / "youtube_id.txt"
    out_id.write_text(video_id + "\n", encoding="utf-8")
    print(f"[youtube] Saved episode {ep_num} -> {video_id}")

    if not confirmed:
        raise RuntimeError("YouTube did not confirm publication time. Check YouTube Studio.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Error: {exc}")
