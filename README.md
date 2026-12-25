# OFFICE HOURS — Automated Workplace Shorts & Reels

Standalone pipeline publishing relatable `@talktoellery`-inspired workplace stories (single episodes or automatic **multi-part series**) to **both YouTube Shorts and Instagram Reels** with:

- **Gemini (`google-genai`)** structured script generation + automatic multi-part queue in `automation_state.json`
- **Free local Kokoro ONNX neural voiceover** (zero paid TTS APIs)
- **Parakeet word-level transcription** (`hyperframes transcribe --engine parakeet`) synced into native HTML captions + `out/captions.srt`
- **HyperFrames + GSAP** crisp Swiss-editorial vertical template (`1080×1920`, `30 fps`, `15 s`)
- **Cross-linking** between YouTube Shorts and Instagram Reels (`https://instagram.com/<handle>` ↔ `https://youtu.be/<id>` / `https://youtube.com/@<handle>`)
- **Public repo requirement**: GitHub Actions temporarily uploads each Reel MP4 to the `reels-transfer` prerelease so Meta can fetch `video_url`, then deletes the asset right after processing.

---

## 1. GitHub Secrets & Variables

Set these under **Settings → Secrets and variables → Actions**:

### Required Secrets
| Secret | Value |
| --- | --- |
| `GEMINI_API_KEY` | Google AI Studio API key |
| `YOUTUBE_TOKEN_JSON` | Same OAuth 2.0 `token.json` content used in `chvvkrishnakumar/mahabharata-shorts` |
| `INSTAGRAM_ACCESS_TOKEN` | Long-lived Instagram Login token (see setup guide below) |
| `INSTAGRAM_USERNAME` | Your exact Instagram handle without `@` (checked before every post) |

### Optional Repository Variables
| Variable | Default | Example |
| --- | --- | --- |
| `YOUTUBE_HANDLE` | *(empty)* | `yourchannelhandle` (used for cross-links on Instagram) |
| `TTS_VOICE` | `af_heart` | `am_michael`, `af_bella`, `bm_george` |
| `TTS_SPEED` | `1.05` | `1.0` – `1.15` |

---

## 2. How to Create & Upload Instagram Tokens (Instagram Login, Graph API v25.0)

1. **Convert your Instagram account to Professional** (Creator or Business) in the Instagram app: *Settings → Account type and tools → Switch to professional account*.
2. **Create a Meta App** at [developers.facebook.com/apps](https://developers.facebook.com/apps):
   - Choose **Other → Business** (or **Create App → Instagram API**).
   - Add the **Instagram** product and choose **API setup with Instagram login**.
3. **Add your Instagram account as an Instagram Tester**:
   - *App roles → Roles → Add People → Instagram Tester* → enter your handle.
   - Accept the invite inside Instagram: *Settings → Website permissions → Apps and websites → Tester invites*.
4. **Enable required permissions** on the Instagram Login setup page:
   - `instagram_business_basic`
   - `instagram_business_content_publish`
5. **Generate a User Access Token** right inside *Instagram → API setup with Instagram login → Generate access tokens* (valid 60 days for long-lived tokens; renew before expiry).
6. **Save the secrets into this GitHub repo**:
   ```bash
   gh secret set INSTAGRAM_USERNAME --body "your_exact_handle"
   gh secret set INSTAGRAM_ACCESS_TOKEN   # paste token when prompted
   ```

*(YouTube uploads work immediately even before Instagram secrets are added; the workflow skips Instagram with a warning until both secrets exist.)*

---

## 3. Publish This Repo to GitHub (Public)

```bash
cd /home/krishna/videos/office-hours-shorts
git add .
git commit -m "Initial Office Hours Shorts & Reels pipeline"
gh repo create office-hours-hq --public --source=. --push

gh secret set GEMINI_API_KEY
gh secret set YOUTUBE_TOKEN_JSON < /path/to/your-existing-token.json
gh variable set YOUTUBE_HANDLE --body "yourchannelhandle"
```

Then run a dry test: **Actions → Office Hours Daily Shorts & Reels → Run workflow → check `dry_run`**.

---

## 4. Multi-Part Series Behavior

- When Gemini writes a 2- or 3-part workplace story, Part 1 publishes immediately and Parts 2–3 are saved to `automation_state.json["series_queue"]`.
- Subsequent scheduled or manual runs automatically pop the next queued part (no extra Gemini call) and stamp `PART 2/3` on both the video badge and titles/captions.
- Use the `topic` + `parts` workflow inputs anytime you want to start a custom 1-, 2-, or 3-part series.
