"""Timing estimation, Arabic word-level forced alignment mapping, and SRT generation."""

from __future__ import annotations

import re
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .gemini_client import WordTiming

ARABIC_DIACRITICS_RE = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670]")
NON_WORD_RE = re.compile(r"[^\w\s\u0600-\u06FF]+", re.UNICODE)


@dataclass
class CaptionCue:
    index: int
    scene_id: int
    start_sec: float
    end_sec: float
    text: str


@dataclass
class SceneTiming:
    scene_id: int
    start_sec: float
    end_sec: float
    duration_sec: float
    cues: list[CaptionCue]


def normalize_arabic(text: str) -> str:
    """Normalize Arabic text for robust fuzzy alignment matching."""
    t = ARABIC_DIACRITICS_RE.sub("", text)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    t = t.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    t = NON_WORD_RE.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def tokenize_words(text: str) -> list[str]:
    norm = normalize_arabic(text)
    return [w for w in norm.split(" ") if w]


def apply_pronunciation_glossary(text: str, glossary: dict[str, str]) -> str:
    """Replace known proper nouns with vocalized forms (longest keys first)."""
    result = text
    for key in sorted(glossary.keys(), key=len, reverse=True):
        val = glossary[key]
        if key in result and val not in result:
            result = result.replace(key, val)
    return result


def get_wav_duration_sec(audio_path: Path) -> float | None:
    """Return exact WAV duration using Python stdlib wave (None for non-WAV)."""
    if audio_path.suffix.lower() != ".wav":
        return None
    try:
        with wave.open(str(audio_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return frames / float(rate)
    except Exception:
        return None
    return None


def compute_estimated_timings(
    scenes: list[dict[str, Any]],
    words_per_sec: float = 2.3,
    total_audio_duration_sec: float | None = None,
) -> list[SceneTiming]:
    """Compute estimated scene and caption timings from word counts.

    If `total_audio_duration_sec` is known (e.g. manual WAV dropped in with --skip-align),
    scales all durations proportionally to match the exact audio length.
    """
    raw_scene_durations: list[float] = []
    for scene in scenes:
        chunks = scene.get("caption_chunks") or [scene.get("narration_text", "")]
        word_count = sum(max(1, len(tokenize_words(c))) for c in chunks)
        est = max(1.8, word_count / max(0.5, words_per_sec))
        raw_scene_durations.append(est)

    total_est = sum(raw_scene_durations) or 1.0
    scale = (total_audio_duration_sec / total_est) if total_audio_duration_sec else 1.0

    results: list[SceneTiming] = []
    cursor = 0.0
    cue_idx = 1

    for scene, raw_dur in zip(scenes, raw_scene_durations):
        scene_dur = round(raw_dur * scale, 3)
        scene_start = round(cursor, 3)
        scene_end = round(cursor + scene_dur, 3)

        chunks = [c.strip() for c in (scene.get("caption_chunks") or []) if c.strip()]
        if not chunks:
            chunks = [str(scene.get("narration_text", "")).strip()]

        chunk_weights = [max(1, len(tokenize_words(c))) for c in chunks]
        total_weight = sum(chunk_weights) or 1

        cues: list[CaptionCue] = []
        cue_cursor = scene_start
        for i, (chunk_text, weight) in enumerate(zip(chunks, chunk_weights)):
            if i == len(chunks) - 1:
                cue_end = scene_end
            else:
                cue_end = round(cue_cursor + scene_dur * (weight / total_weight), 3)
            cues.append(
                CaptionCue(
                    index=cue_idx,
                    scene_id=int(scene["scene_id"]),
                    start_sec=round(cue_cursor, 3),
                    end_sec=max(round(cue_cursor + 0.2, 3), cue_end),
                    text=chunk_text,
                )
            )
            cue_idx += 1
            cue_cursor = cue_end

        results.append(
            SceneTiming(
                scene_id=int(scene["scene_id"]),
                start_sec=scene_start,
                end_sec=scene_end,
                duration_sec=round(scene_end - scene_start, 3),
                cues=cues,
            )
        )
        cursor = scene_end

    return results


def align_scenes_to_word_timings(
    scenes: list[dict[str, Any]],
    word_timings: list[WordTiming],
) -> list[SceneTiming]:
    """Align storyboard scenes and caption chunks to exact word timestamps."""
    if not word_timings:
        return compute_estimated_timings(scenes)

    total_audio_end = max(w.end_sec for w in word_timings)
    total_words_avail = len(word_timings)

    # Flatten all caption chunks with their expected normalized word counts
    flat_chunks: list[tuple[int, str, int]] = []
    for scene in scenes:
        sid = int(scene["scene_id"])
        chunks = [c.strip() for c in (scene.get("caption_chunks") or []) if c.strip()]
        if not chunks:
            chunks = [str(scene.get("narration_text", "")).strip()]
        for chunk in chunks:
            wc = max(1, len(tokenize_words(chunk)))
            flat_chunks.append((sid, chunk, wc))

    total_expected_words = sum(wc for _, _, wc in flat_chunks) or 1

    # Walk word_timings proportionally with local token-match nudging
    norm_stream = [normalize_arabic(w.text) for w in word_timings]
    word_cursor = 0
    cue_idx = 1
    cues_by_scene: dict[int, list[CaptionCue]] = {int(s["scene_id"]): [] for s in scenes}

    consumed_expected = 0
    for chunk_i, (sid, chunk_text, wc) in enumerate(flat_chunks):
        chunk_tokens = tokenize_words(chunk_text)
        start_idx = min(word_cursor, total_words_avail - 1)

        if chunk_i == len(flat_chunks) - 1:
            end_idx = total_words_avail - 1
        else:
            consumed_expected += wc
            target_end = int(round((consumed_expected / total_expected_words) * total_words_avail)) - 1
            target_end = max(start_idx, min(total_words_avail - 1, target_end))

            # Nudge end_idx within +/- 2 words if the last token matches
            if chunk_tokens:
                last_tok = chunk_tokens[-1]
                for delta in (0, -1, 1, -2, 2):
                    probe = target_end + delta
                    if start_idx <= probe < total_words_avail and norm_stream[probe] == last_tok:
                        target_end = probe
                        break
            end_idx = target_end

        c_start = round(word_timings[start_idx].start_sec, 3)
        c_end = round(word_timings[end_idx].end_sec, 3)
        if c_end <= c_start:
            c_end = round(c_start + 0.35, 3)

        cues_by_scene[sid].append(
            CaptionCue(
                index=cue_idx,
                scene_id=sid,
                start_sec=c_start,
                end_sec=c_end,
                text=chunk_text,
            )
        )
        cue_idx += 1
        word_cursor = min(total_words_avail - 1, end_idx + 1)

    # Assemble continuous SceneTiming blocks with no gaps between scenes
    results: list[SceneTiming] = []
    prev_end = 0.0
    for idx, scene in enumerate(scenes):
        sid = int(scene["scene_id"])
        sc_cues = cues_by_scene.get(sid) or []
        s_start = round(prev_end, 3)
        if idx == len(scenes) - 1:
            s_end = round(max(total_audio_end, sc_cues[-1].end_sec if sc_cues else prev_end + 1.5), 3)
        elif sc_cues:
            s_end = round(max(s_start + 0.5, sc_cues[-1].end_sec), 3)
        else:
            s_end = round(s_start + 2.0, 3)

        results.append(
            SceneTiming(
                scene_id=sid,
                start_sec=s_start,
                end_sec=s_end,
                duration_sec=round(s_end - s_start, 3),
                cues=sc_cues,
            )
        )
        prev_end = s_end

    return results


def format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def write_srt(scene_timings: list[SceneTiming], output_path: Path) -> int:
    """Write standard UTF-8 SRT caption file compatible with Premiere Pro 2025 & CapCut."""
    lines: list[str] = []
    count = 0
    for st in scene_timings:
        for cue in st.cues:
            count += 1
            lines.append(str(count))
            lines.append(
                f"{format_srt_timestamp(cue.start_sec)} --> {format_srt_timestamp(cue.end_sec)}"
            )
            lines.append(cue.text)
            lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return count
