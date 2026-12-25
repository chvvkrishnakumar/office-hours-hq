# OFFICE HOURS — Automated YouTube Shorts Pipeline (Zero API Keys)

Standalone pipeline publishing **30 prebuilt**, `@talktoellery`-inspired workplace stories (including multi-part cliffhanger series) to **YouTube Shorts** with **zero LLM API calls and zero rate limits**:

- **30 prebuilt scripts** in `episodes/catalog.json` (standalone + 2-part and 3-part series)
- **Free local Kokoro ONNX neural voiceover** (`af_heart`, `1.05x`, Apache-2.0)
- **Parakeet word-level transcription** (`hyperframes transcribe --engine parakeet`) synced into native HTML captions + `out/captions.srt`
- **HyperFrames `0.10.69` + GSAP** Swiss-editorial vertical template (`1080×1920`, `30 fps`, `15 s`, `--quality delivery`)
- **`ffmpeg` audio mastering** (`48 kHz` stereo AAC `192 kbps`, `-14 LUFS` / `-1 dBTP`)
- **Only 1 secret required:** `YOUTUBE_TOKEN_JSON` (exact same OAuth 2.0 format used in `chvvkrishnakumar/mahabharata-shorts`).

---

## 1. Secret & Optional Variables

Under **Settings → Secrets and variables → Actions**:

| Type | Name | Value |
| --- | --- | --- |
| **Secret** | `YOUTUBE_TOKEN_JSON` | Same OAuth 2.0 `token.json` content used in `mahabharata-shorts` |
| Variable *(optional)* | `TTS_VOICE` | Default `af_heart` (`am_michael`, `af_bella`, `bm_george`) |
| Variable *(optional)* | `TTS_SPEED` | Default `1.05` (`1.0`–`1.15`) |

---

## 2. Publish This Repo to GitHub (Private or Public)

```bash
cd /home/krishna/videos/office-hours-shorts
gh repo create office-hours-hq --private --source=. --push
gh secret set YOUTUBE_TOKEN_JSON < /path/to/your-token.json
```

*(If you don't have `token.json` saved locally, regenerate it with `python3 -m pip install -r requirements-youtube.txt && python3 scripts/upload_youtube.py --auth-only` using your Google Cloud Desktop `client_secret.json`.)*

---

## 3. Run & Add More Episodes

- Open **Actions → Office Hours Daily YouTube Shorts → Run workflow**:
  - Test first with **`dry_run: true`** to inspect the generated `out/episode.mp4`, `out/captions.srt`, and `out/meta.json` artifact.
  - Run live with `unlisted` (default), `private`, or `public`.
- Once all 30 episodes are published, the workflow skips cleanly without failing. Add Episode 31+ anytime in `episodes/catalog.json`.
