#!/usr/bin/env python3
"""MVP Phase 1: Short-Form Video Production Pipeline CLI.

Supports a clean two-step workflow with NO TTS API required:
  Step 1 (Plan / Pre-Voice):
      python3 run_pipeline.py --script samples/mohieddin_script.txt --project mohieddin
      -> Generates grounding report, vocalized voiceover script, storyboard,
         estimated SRT, and an editable Premiere Pro 2025 FCP7 XML rough cut.

  Step 2 (Sync / Post-Voice — after dropping manual voiceover into voiceover/):
      python3 run_pipeline.py --project mohieddin
      -> Reuses cached storyboard (0 LLM RPD wasted!), auto-detects voiceover.*,
         extracts exact word-level timestamps via Gemini Transcribe 1 (Free Tier 300 RPD),
         and regenerates synced SRT + Premiere Pro XML linking your voiceover & assets!
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.env_loader import load_dotenv
from pipeline.gemini_client import GeminiClient, WordTiming
from pipeline.premiere_xml import generate_premiere_xml
from pipeline.prompts import (
    STRICT_STORYBOARD_SYSTEM_INSTRUCTION,
    build_repair_prompt,
    build_storyboard_prompt,
)
from pipeline.qa_validators import validate_storyboard
from pipeline.reporters import (
    write_grounding_report,
    write_storyboard_markdown,
    write_voiceover_script,
)
from pipeline.schemas import STORYBOARD_SCHEMA
from pipeline.timing_and_srt import (
    align_scenes_to_word_timings,
    apply_pronunciation_glossary,
    compute_estimated_timings,
    get_wav_duration_sec,
    write_srt,
)
from pipeline.tts_openrouter import OpenRouterTTSClient

SUPPORTED_AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".ogg", ".flac")


def _load_json(path: Path, default: Any) -> Any:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _detect_manual_audio(run_dir: Path, explicit_audio: str | None) -> Path | None:
    if explicit_audio:
        p = Path(explicit_audio).expanduser().resolve()
        if not p.exists():
            raise FileNotFoundError(f"Audio file not found: {p}")
        return p

    vo_dir = run_dir / "voiceover"
    if not vo_dir.exists():
        return None
    for ext in SUPPORTED_AUDIO_EXTS:
        candidate = vo_dir / f"voiceover{ext}"
        if candidate.exists():
            return candidate
    for p in sorted(vo_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in SUPPORTED_AUDIO_EXTS:
            return p
    return None


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")
    cfg = _load_json(ROOT_DIR / "config" / "pipeline_config.json", {})
    glossary = _load_json(ROOT_DIR / "config" / "pronunciation_glossary.json", {})

    parser = argparse.ArgumentParser(
        description="Automated Short-Form Video Pipeline (MVP Phase 1 — Skippable Voiceover)"
    )
    parser.add_argument("--script", type=str, help="Path to input Arabic script .txt file")
    parser.add_argument("--text", type=str, help="Inline Arabic script text")
    parser.add_argument("--project", type=str, required=True, help="Project folder name under runs/")
    parser.add_argument("--audio", type=str, default=None, help="Optional manual voiceover audio file")
    parser.add_argument(
        "--tts",
        type=str,
        choices=["skip", "fish-s3-free", "fish-s3"],
        default="skip",
        help="TTS engine: 'skip' (manual voiceover), 'fish-s3-free' (OpenRouter free), or 'fish-s3' (OpenRouter paid)",
    )
    parser.add_argument("--tts-speed", type=float, default=1.0, help="TTS playback speed (0.5-2.0)")
    parser.add_argument("--tts-voice", type=str, default=None, help="Optional Fish Audio voice ID")
    parser.add_argument(
        "--tts-ref",
        type=str,
        default=None,
        help="Reference audio clip (.mp3/.wav) for stateless voice locking via input_references (defaults to voices/golden_egyptian_male.mp3 if present)",
    )
    parser.add_argument(
        "--tts-instructions",
        type=str,
        default=None,
        help="Optional global delivery instructions for Fish Audio S3 Pro",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=cfg.get("default_model", "gemini-3.5-flash-lite"),
        help="Gemini model for storyboarding (default: gemini-3.5-flash-lite — 500 RPD free tier)",
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=int(cfg.get("default_target_duration_sec", 40)),
        help="Target video duration in seconds (default: 40)",
    )
    parser.add_argument(
        "--dialect",
        type=str,
        default=cfg.get("default_dialect", "ar-EG"),
        help="Arabic dialect code (default: ar-EG)",
    )
    parser.add_argument(
        "--aspect",
        type=str,
        choices=["9:16", "4:5", "16:9"],
        default=cfg.get("default_aspect_ratio", "9:16"),
        help="Output sequence aspect ratio (default: 9:16)",
    )
    parser.add_argument("--force-llm", action="store_true", help="Re-run Gemini storyboard even if cached")
    parser.add_argument(
        "--skip-align",
        action="store_true",
        help="Skip Gemini Transcribe 1 even if audio exists (use proportional duration timing)",
    )
    args = parser.parse_args()

    run_dir = ROOT_DIR / "runs" / args.project
    assets_dir = run_dir / "assets"
    voiceover_dir = run_dir / "voiceover"
    run_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)
    voiceover_dir.mkdir(parents=True, exist_ok=True)

    state_path = run_dir / "state.json"
    state: dict[str, Any] = _load_json(state_path, {})

    # 1. Resolve input script (either new input or cached from previous run)
    script_cache_path = run_dir / "00_input_script.txt"
    if args.script:
        script_text = Path(args.script).read_text(encoding="utf-8").strip()
        script_cache_path.write_text(script_text + "\n", encoding="utf-8")
    elif args.text:
        script_text = args.text.strip()
        script_cache_path.write_text(script_text + "\n", encoding="utf-8")
    elif script_cache_path.exists():
        script_text = script_cache_path.read_text(encoding="utf-8").strip()
    else:
        print("Error: Provide --script <file> or --text '...' on the first run.", file=sys.stderr)
        return 1

    script_hash = _sha256(script_text)
    storyboard_json_path = run_dir / "03_storyboard.json"

    client: GeminiClient | None = None

    def get_client() -> GeminiClient:
        nonlocal client
        if client is None:
            rl = cfg.get("rate_limit") or {}
            client = GeminiClient(
                default_model=args.model,
                fallback_models=cfg.get("fallback_models") or ["gemini-3.1-flash-lite", "gemini-helium"],
                transcribe_model=cfg.get("transcribe_model", "gemini-transcribe-1"),
                openrouter_fallback_model=cfg.get("openrouter_fallback_model", "nvidia/nemotron-3.5-super-vl:free"),
                max_retries=int(rl.get("max_retries", 3)),
                base_backoff_sec=float(rl.get("base_backoff_sec", 2.0)),
            )
        return client

    # 2. Stage 1 & 2: Grounding + Storyboard (Idempotent — skips LLM if script unchanged)
    need_llm = (
        args.force_llm
        or not storyboard_json_path.exists()
        or state.get("script_hash") != script_hash
    )

    if need_llm:
        print(f"[1/4] Calling Gemini ({args.model}) with strict compiler prompt...")
        prompt = build_storyboard_prompt(
            script_text=script_text,
            target_duration_sec=args.duration,
            dialect=args.dialect,
            glossary=glossary,
        )
        storyboard, model_used = get_client().generate_structured_json(
            prompt=prompt,
            system_instruction=STRICT_STORYBOARD_SYSTEM_INSTRUCTION,
            schema=STORYBOARD_SCHEMA,
            model=args.model,
            temperature=0.1,
        )

        # Deterministic Verbatim & Diacritic QA Gate (with up to 2 targeted auto-repair retries)
        qa = validate_storyboard(script_text, storyboard)
        repair_attempt = 0
        while not qa.passed and repair_attempt < 2:
            repair_attempt += 1
            print(f"      ! QA Gate caught {len(qa.violations)} violation(s) -> auto-repair #{repair_attempt}...")
            for v in qa.violations:
                print(f"        - {v}")
            repair_prompt = build_repair_prompt(
                script_text=script_text,
                previous_json=storyboard,
                violations=qa.violations,
                glossary=glossary,
            )
            storyboard, model_used = get_client().generate_structured_json(
                prompt=repair_prompt,
                system_instruction=STRICT_STORYBOARD_SYSTEM_INSTRUCTION,
                schema=STORYBOARD_SCHEMA,
                model=args.model,
                temperature=0.0,
            )
            qa = validate_storyboard(script_text, storyboard)

        storyboard_json_path.write_text(
            json.dumps(storyboard, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        state["script_hash"] = script_hash
        state["model_used"] = model_used
        state["qa_passed"] = qa.passed
        state["qa_stats"] = qa.stats
        if qa.passed:
            print(
                f"      ✓ Storyboard PASSED strict QA ({len(storyboard.get('scenes', []))} scenes | "
                f"{qa.stats['original_word_count']}/{qa.stats['narration_word_count']} words exact | "
                f"diacritic density: {qa.stats['diacritic_density']:.1%})"
            )
        else:
            print(f"      ⚠ Storyboard saved with remaining QA warnings: {qa.violations}")
    else:
        storyboard = _load_json(storyboard_json_path, {})
        model_used = state.get("model_used", args.model)
        print(f"[1/4] Using cached storyboard ({len(storyboard.get('scenes', []))} scenes) — 0 LLM calls used.")

    scenes = storyboard.get("scenes") or []

    # Always refresh HITL reports (Grounding + Manual Voiceover Script)
    write_grounding_report(
        storyboard=storyboard,
        target_duration_sec=args.duration,
        model_used=model_used,
        output_path=run_dir / "01_grounding_report.md",
    )
    write_voiceover_script(
        storyboard=storyboard,
        glossary=glossary,
        output_path=run_dir / "02_voiceover_script.txt",
    )

    # 3. Stage 3: Skippable or Automated Voiceover (Fish Audio S3 Pro via OpenRouter)
    audio_path = _detect_manual_audio(run_dir, args.audio)
    if audio_path is None and args.tts in ("fish-s3-free", "fish-s3"):
        tts_model = "fish-audio/s3-pro:free" if args.tts == "fish-s3-free" else "fish-audio/s3-pro"
        default_ref = ROOT_DIR / "voices" / "golden_egyptian_male.mp3"
        ref_path = Path(args.tts_ref).expanduser().resolve() if args.tts_ref else (default_ref if default_ref.exists() else None)
        ref_transcript = None
        if ref_path is not None:
            ref_txt = ref_path.with_suffix(".txt")
            if ref_txt.exists():
                ref_transcript = ref_txt.read_text(encoding="utf-8").strip()

        # When voice is locked via reference audio, prefer clean lightly-vocalized text for maximum Egyptian naturalness
        s3_parts = []
        for sc in scenes:
            raw_txt = (
                (sc.get("vocalized_text") or sc.get("narration_text") or "")
                if ref_path is not None
                else (sc.get("fish_audio_s3_text") or sc.get("vocalized_text") or sc.get("narration_text") or "")
            )
            s3_parts.append(apply_pronunciation_glossary(raw_txt, glossary).strip())
        s3_prompt = "\n".join(s3_parts)
        (run_dir / "02_fish_s3_prompt.txt").write_text(s3_prompt + "\n", encoding="utf-8")

        out_mp3 = voiceover_dir / "voiceover.mp3"
        lock_msg = f" [locked to {ref_path.name}]" if ref_path else " [unlocked]"
        print(f"[2/4] Generating voiceover via OpenRouter ({tts_model}){lock_msg}...")
        tts_client = OpenRouterTTSClient(model=tts_model)
        tts_info = tts_client.synthesize_to_file(
            text=s3_prompt,
            output_path=out_mp3,
            voice=args.tts_voice,
            instructions=args.tts_instructions,
            speed=args.tts_speed,
            reference_audio_path=ref_path,
            reference_transcript=ref_transcript,
            response_format="mp3",
        )
        audio_path = out_mp3
        print(f"      ✓ Voiceover generated: {out_mp3.name} ({tts_info['bytes']:,} bytes)")

    word_timings_path = run_dir / "04_word_timings.json"
    timing_mode = "estimated_no_audio"

    if audio_path is None:
        print("[2/4] Voiceover stage SKIPPED (no manual audio found in voiceover/).")
        print("      -> Using estimated timing (~2.3 words/sec). Drop voiceover.mp3/.wav later to sync!")
        scene_timings = compute_estimated_timings(
            scenes=scenes,
            words_per_sec=float(cfg.get("estimated_words_per_sec", 2.3)),
        )
        srt_path = run_dir / "04_captions_estimated.srt"
        xml_path = run_dir / "05_rough_cut_estimated.xml"
    else:
        print(f"[2/4] Manual voiceover detected: {audio_path.name}")
        audio_sig = f"{audio_path.name}:{audio_path.stat().st_size}:{int(audio_path.stat().st_mtime)}"
        word_timings: list[WordTiming] = []

        if not args.skip_align:
            if word_timings_path.exists() and state.get("audio_sig") == audio_sig:
                cached_words = _load_json(word_timings_path, [])
                word_timings = [WordTiming(**w) for w in cached_words]
                print(f"      ✓ Reusing cached word timestamps ({len(word_timings)} words).")
            else:
                print(
                    f"      -> Aligning audio with {cfg.get('transcribe_model', 'gemini-transcribe-1')} "
                    "(Free Tier: 300 RPD)..."
                )
                vocab = list(glossary.keys()) + [
                    g.get("entity_or_claim", "")
                    for g in (storyboard.get("grounding_checks") or [])
                    if g.get("entity_or_claim")
                ]
                try:
                    _, word_timings = get_client().transcribe_with_word_timestamps(
                        audio_path=audio_path,
                        language_code=args.dialect,
                        custom_vocabulary=vocab,
                    )
                    word_timings_path.write_text(
                        json.dumps([w.__dict__ for w in word_timings], ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    state["audio_sig"] = audio_sig
                    print(f"      ✓ Extracted {len(word_timings)} word-level timestamps.")
                except Exception as exc:
                    print(f"      ! Alignment failed ({exc}); falling back to proportional timing.")

        if word_timings:
            timing_mode = "synced_gemini_transcribe"
            scene_timings = align_scenes_to_word_timings(scenes, word_timings)
        else:
            timing_mode = "proportional_audio_duration"
            wav_dur = get_wav_duration_sec(audio_path)
            scene_timings = compute_estimated_timings(
                scenes=scenes,
                words_per_sec=float(cfg.get("estimated_words_per_sec", 2.3)),
                total_audio_duration_sec=wav_dur,
            )

        srt_path = run_dir / "04_captions_synced.srt"
        xml_path = run_dir / "05_rough_cut_premiere.xml"

    # 4. Stage 4: Write SRT, Storyboard Markdown, and Premiere Pro 2025 XML
    print("[3/4] Generating SRT captions and Storyboard guide...")
    cue_count = write_srt(scene_timings, srt_path)
    write_storyboard_markdown(
        storyboard=storyboard,
        scene_timings=scene_timings,
        timing_mode=timing_mode,
        output_path=run_dir / "03_storyboard.md",
    )

    print("[4/4] Generating Adobe Premiere Pro 2025 FCP7 XML rough cut...")
    xml_stats = generate_premiere_xml(
        project_name=f"{args.project}_rough_cut",
        scenes=scenes,
        scene_timings=scene_timings,
        assets_dir=assets_dir,
        output_xml_path=xml_path,
        audio_path=audio_path,
        aspect_ratio=args.aspect,
        fps=int(cfg.get("fps", 30)),
    )

    state["timing_mode"] = timing_mode
    state["last_xml"] = xml_path.name
    state["last_srt"] = srt_path.name
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n" + "=" * 68)
    print(f"DONE! Project output ready in: {run_dir}")
    print(f"  - Grounding Report (HITL #1): {run_dir / '01_grounding_report.md'}")
    print(f"  - Manual Voiceover Script:    {run_dir / '02_voiceover_script.txt'}")
    print(f"  - Storyboard & Search Guide:  {run_dir / '03_storyboard.md'}")
    print(f"  - Captions SRT ({cue_count} cues):   {srt_path}")
    print(
        f"  - Premiere Pro XML:           {xml_path} "
        f"({xml_stats['total_sec']}s | assets linked: {xml_stats['linked_assets']} | "
        f"placeholders: {xml_stats['placeholder_clips']})"
    )
    if audio_path is None:
        print("\nNext step (manual voiceover):")
        print(f"  1. Copy text from {run_dir / '02_voiceover_script.txt'} to your manual TTS tool.")
        print(f"  2. Save the audio file inside: {voiceover_dir / 'voiceover.mp3'} (or .wav)")
        print(f"  3. Drop any scene images into: {assets_dir} (as scene_01.jpg, scene_02.jpg, ...)")
        print(f"  4. Re-run: python3 run_pipeline.py --project {args.project}")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
