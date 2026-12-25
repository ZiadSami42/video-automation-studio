"""JSON Schemas for structured Gemini Interactions API responses."""

from __future__ import annotations

from typing import Any

STORYBOARD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "title",
        "estimated_total_duration_sec",
        "duration_warning",
        "grounding_checks",
        "pronunciation_notes",
        "scenes",
    ],
    "properties": {
        "title": {
            "type": "string",
            "description": "Short Arabic title for the video (3-6 words) suitable for the intro hook card.",
        },
        "subtitle": {
            "type": "string",
            "description": "Optional short location/context subtitle for the intro card (e.g. في كفر شكر).",
        },
        "estimated_total_duration_sec": {
            "type": "number",
            "description": "Estimated total voiceover duration in seconds.",
        },
        "duration_warning": {
            "type": ["string", "null"],
            "description": "Warning if the script is too long or too short for the target duration, else null.",
        },
        "grounding_checks": {
            "type": "array",
            "description": "Entities, historical claims, dates, and locations extracted from the script for human fact-checking.",
            "items": {
                "type": "object",
                "required": ["entity_or_claim", "category", "risk_level", "verification_note"],
                "properties": {
                    "entity_or_claim": {"type": "string"},
                    "category": {
                        "type": "string",
                        "enum": ["person", "place", "date", "historical_claim", "organization"],
                    },
                    "risk_level": {
                        "type": "string",
                        "enum": ["low", "medium", "high"],
                    },
                    "verification_note": {
                        "type": "string",
                        "description": "Concrete note in Arabic on what the editor should double-check.",
                    },
                },
            },
        },
        "pronunciation_notes": {
            "type": "array",
            "description": "Arabic proper nouns or tricky words with recommended diacritics for voiceover reading.",
            "items": {
                "type": "object",
                "required": ["original", "vocalized", "note"],
                "properties": {
                    "original": {"type": "string"},
                    "vocalized": {"type": "string"},
                    "note": {"type": "string"},
                },
            },
        },
        "scenes": {
            "type": "array",
            "description": "Ordered visual scenes (3-5 seconds each) covering 100% of the script text verbatim.",
            "items": {
                "type": "object",
                "required": [
                    "scene_id",
                    "role",
                    "narration_text",
                    "vocalized_text",
                    "caption_chunks",
                    "visual_type",
                    "visual_description",
                    "search_queries",
                    "ai_image_prompt",
                    "fallback_visual",
                    "camera_motion",
                ],
                "properties": {
                    "scene_id": {"type": "integer"},
                    "role": {
                        "type": "string",
                        "enum": ["hook", "body", "location_link", "outro"],
                    },
                    "narration_text": {
                        "type": "string",
                        "description": "Exact verbatim segment of the original Arabic script for this scene (zero dropped/added/altered words).",
                    },
                    "vocalized_text": {
                        "type": "string",
                        "description": "Exact same letters as narration_text with surgical light diacritics ONLY on glossary proper nouns and genuinely ambiguous Egyptian words (NO MSA case endings, NO tags).",
                    },
                    "caption_chunks": {
                        "type": "array",
                        "description": "Short on-screen caption lines (2-4 Arabic words each) covering 100% of narration_text verbatim in exact order.",
                        "items": {"type": "string"},
                    },
                    "visual_type": {
                        "type": "string",
                        "enum": ["archival_photo", "modern_location_clip", "daily_life_broll", "ai_symbolic", "brand_outro"],
                    },
                    "visual_description": {
                        "type": "string",
                        "description": "Clear Arabic description of what should appear on screen.",
                    },
                    "search_queries": {
                        "type": "object",
                        "required": ["exact_ar", "exact_en", "broll_en", "broad_fallback_en"],
                        "properties": {
                            "exact_ar": {
                                "type": "string",
                                "description": "Exact Arabic entity/place query for Wikimedia & local archives.",
                            },
                            "exact_en": {
                                "type": "string",
                                "description": "Exact English/transliterated entity/place query for Wikimedia Commons & Internet Archive.",
                            },
                            "broll_en": {
                                "type": "string",
                                "description": "3-5 concrete visual English keywords for Pexels/Pixabay/Openverse stock search.",
                            },
                            "broad_fallback_en": {
                                "type": "string",
                                "description": "Broader regional/thematic English query if exact search returns nothing.",
                            },
                        },
                    },
                    "ai_image_prompt": {
                        "type": ["string", "null"],
                        "description": "Usually null (Real-Media-First policy). Only populate for abstract/symbolic scenes with NO real person or place.",
                    },
                    "fallback_visual": {
                        "type": "string",
                        "description": "Fallback option if the exact archival photo is unavailable (e.g. map zoom, general era archive, or typography card).",
                    },
                    "camera_motion": {
                        "type": "string",
                        "enum": ["ken_burns_zoom_in", "ken_burns_pan_left", "ken_burns_pan_right", "static", "live_cut"],
                    },
                },
            },
        },
    },
}
