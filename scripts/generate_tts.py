#!/usr/bin/env python3
"""
Generate free local neural TTS voiceover with Kokoro ONNX (zero paid APIs).

Downloads kokoro-v1.0.onnx and voices-v1.0.bin into ~/.cache/kokoro once (cached in CI),
synthesizes out/narration.txt, and normalizes loudness to -14 LUFS / -1 dBTP via ffmpeg.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = Path(os.environ.get("KOKORO_CACHE_DIR", Path.home() / ".cache" / "kokoro"))

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"


def ensure_file(path: Path, url: str) -> Path:
    if path.exists() and path.stat().st_size > 1_000_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    print(f"[tts] Downloading {path.name} ...")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize voiceover WAV using free local Kokoro ONNX.")
    parser.add_argument("--text-file", type=Path, default=ROOT / "out" / "narration.txt")
    parser.add_argument("--output", type=Path, default=ROOT / "out" / "narration.wav")
    parser.add_argument("--voice", default=os.environ.get("TTS_VOICE", "af_heart"))
    parser.add_argument("--speed", type=float, default=float(os.environ.get("TTS_SPEED", "1.05")))
    parser.add_argument("--lang", default=os.environ.get("TTS_LANG", "en-us"))
    args = parser.parse_args()

    text = args.text_file.read_text(encoding="utf-8").strip()
    if not text:
        raise RuntimeError(f"Narration text file is empty: {args.text_file}")

    model_path = ensure_file(CACHE_DIR / "kokoro-v1.0.onnx", MODEL_URL)
    voices_path = ensure_file(CACHE_DIR / "voices-v1.0.bin", VOICES_URL)

    import soundfile as sf
    from kokoro_onnx import Kokoro

    print(f"[tts] Synthesizing {len(text.split())} words (voice={args.voice}, speed={args.speed}) ...")
    kokoro = Kokoro(str(model_path), str(voices_path))
    samples, sample_rate = kokoro.create(text, voice=args.voice, speed=args.speed, lang=args.lang)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = args.output.with_suffix(".raw.wav")
    sf.write(str(raw_wav), samples, sample_rate)

    # Normalize to 48 kHz stereo -14 LUFS / -1 dBTP for YouTube Shorts & Instagram Reels
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(raw_wav),
            "-af", "loudnorm=I=-14:TP=-1:LRA=11",
            "-ac", "2", "-ar", "48000",
            str(args.output),
        ],
        check=True,
    )
    raw_wav.unlink(missing_ok=True)

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(args.output),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    dur = float(probe.stdout.strip() or "0")
    print(f"[tts] Wrote {args.output} ({dur:.2f}s)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Error: {exc}")
