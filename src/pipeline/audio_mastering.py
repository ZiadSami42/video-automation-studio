"""Broadcast-grade EBU R128 Audio Mastering for 4-stem short-form video mixing.

Solves cross-source and intra-source loudness/harshness variance BEFORE Remotion renders:
  1. Voiceover stem:        EBU R128 loudnorm -> -14 LUFS (TP -1.5 dB, 48 kHz stereo)
  2. BGM stem:              EBU R128 loudnorm -> -16 LUFS (TP -2.0 dB, 48 kHz stereo)
  3. SFX stem:              EBU R128 loudnorm -> -18 LUFS (TP -2.0 dB, 48 kHz stereo)
  4. Video ambient stem:    Extracted from MP4 + EBU R128 loudnorm -> -26 LUFS (TP -3.0 dB, 48 kHz)
                            so natural street/river sounds sit smoothly underneath voiceover
                            without harsh spikes or volume jumps across clips.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def _ffmpeg_bin() -> str | None:
    """Resolve native FFmpeg executable for Windows, macOS, or Linux (never run Linux binary on Windows)."""
    nm = ROOT_DIR / "remotion-studio" / "node_modules" / "@remotion"
    candidates: list[Path] = []
    if os.name == "nt":
        candidates.append(nm / "compositor-win32-x64-msvc" / "ffmpeg.exe")
    elif sys.platform == "darwin":
        candidates.append(nm / "compositor-darwin-arm64" / "ffmpeg")
        candidates.append(nm / "compositor-darwin-x64" / "ffmpeg")
    else:
        candidates.append(nm / "compositor-linux-x64-gnu" / "ffmpeg")
        candidates.append(nm / "compositor-linux-arm64-gnu" / "ffmpeg")

    for c in candidates:
        if c.exists() and c.is_file():
            return str(c)
    return shutil.which("ffmpeg")


def master_audio_stem(
    src_path: Path,
    dest_path: Path,
    *,
    target_lufs: float = -14.0,
    true_peak: float = -1.5,
    lra: float = 7.0,
    bitrate: str = "192k",
) -> Path:
    """Apply EBU R128 loudnorm + 48kHz stereo resampling to any audio file."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg:
        shutil.copy2(src_path, dest_path)
        return dest_path
    af = f"aresample=48000,loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}"
    cmd = [
        ffmpeg,
        "-v", "error",
        "-y",
        "-i", str(src_path),
        "-vn",
        "-af", af,
        "-ac", "2",
        "-ar", "48000",
        "-c:a", "libmp3lame",
        "-b:a", bitrate,
        str(dest_path),
    ]
    subprocess.check_call(cmd)
    return dest_path


def extract_and_master_video_ambient(
    video_path: Path,
    dest_mp3_path: Path,
    *,
    target_lufs: float = -26.0,
) -> Path | None:
    """Extract natural ambient audio from a Google Flow MP4 and normalize to -26 LUFS.

    Returns None gracefully if the video has no audio stream.
    """
    dest_mp3_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg:
        return None
    af = f"aresample=48000,loudnorm=I={target_lufs}:TP=-3.0:LRA=11"
    cmd = [
        ffmpeg,
        "-v", "error",
        "-y",
        "-i", str(video_path),
        "-vn",
        "-af", af,
        "-ac", "2",
        "-ar", "48000",
        "-c:a", "libmp3lame",
        "-b:a", "128k",
        str(dest_mp3_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0 or not dest_mp3_path.exists() or dest_mp3_path.stat().st_size < 500:
        if dest_mp3_path.exists():
            dest_mp3_path.unlink()
        return None
    return dest_mp3_path
