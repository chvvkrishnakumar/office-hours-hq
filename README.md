# OFFICE HOURS — Automated YouTube Shorts Pipeline

Standalone pipeline publishing relatable `@talktoellery`-inspired workplace stories (single episodes or automatic **multi-part series**) to **YouTube Shorts** with:

- **Gemini (`google-genai`, `gemini-2.5-flash`)** structured script generation + automatic multi-part queue in `automation_state.json`
- **Free local Kokoro ONNX neural voiceover** (`af_heart`, `1.05x`, zero paid APIs)
- **Parakeet word-level transcription** (`hyperframes transcribe --engine parakeet`) synced into native HTML captions + `out/captions.srt`
- **HyperFrames `0.10.69` + GSAP** Swiss-editorial vertical template (`1080×1920`, `30 fps`, `15 s`, `--quality delivery`)
- **`ffmpeg` audio mastering** (`48 kHz` stereo AAC `192 kbps`, `-14 LUFS` / `-1 dBTP`)
- Reuses the exact `YOUTUBE_TOKEN_JSON` OAuth 2.0 uploader config from `chvvkrishnakumar/mahabharata-shorts` without modifying that repo.

*(Instagram Reels helper `scripts/upload_instagram.py` is kept on disk if you ever want to re-enable it later, and is currently disabled in the workflow.)*

---

## 1. GitHub Secrets & Optional Variables

Add under **Settings → Secrets and variables → Actions**:

### Required Secrets (only 2!)
| Secret | Value |
| --- | --- |
| `GEMINI_API_KEY` | Free API key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| `YOUTUBE_TOKEN_JSON` | Same OAuth 2.0 `token.json` content used in `chvvkrishnakumar/mahabharata-shorts` |

### Optional Repository Variables
| Variable | Default | Options |
| --- | --- | --- |
| `TTS_VOICE` | `af_heart` | `am_michael`, `af_bella`, `bm_george` |
| `TTS_SPEED` | `1.05` | `1.0` – `1.15` |

---

## 2. Publish This Repo to GitHub (Private or Public)

```bash
cd /home/krishna/videos/office-hours-shorts
gh repo create office-hours-hq --private --source=. --push

gh secret set GEMINI_API_KEY
gh secret set YOUTUBE_TOKEN_JSON < /path/to/your-token.json
```

*(If you don't have `token.json` locally, generate one with `python3 -m pip install -r requirements-youtube.txt && python3 scripts/upload_youtube.py --auth-only` using your Google Cloud Desktop `client_secret.json`.)*

---

## 3. Run & Test

Open **Actions → Office Hours Daily YouTube Shorts → Run workflow**:
1. First run: check **`dry_run: true`** to verify generation, voiceover, Parakeet captions, and rendered `out/episode.mp4` (uploaded as a 7-day Actions artifact).
2. Live run: uncheck `dry_run` and pick `unlisted` (default), `private`, or `public`.

Multi-part stories automatically store Parts 2–3 in `automation_state.json["series_queue"]`, and subsequent runs publish each part in order with `PART X/Y` badges and titles.
