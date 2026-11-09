import json
from typing import Any


def format_seconds_srt(seconds: float) -> str:
    """Formats seconds as SRT timestamp: HH:MM:SS,mmm"""
    total_seconds = max(0.0, float(seconds))
    millis = int(round((total_seconds - int(total_seconds)) * 1000))
    # Handle rounding up to 1000ms
    if millis >= 1000:
        total_seconds += 1
        millis = 0
    total_secs_int = int(total_seconds)
    secs = total_secs_int % 60
    total_minutes = total_secs_int // 60
    mins = total_minutes % 60
    hours = total_minutes // 60
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def format_seconds_vtt(seconds: float) -> str:
    """Formats seconds as WebVTT timestamp: HH:MM:SS.mmm"""
    total_seconds = max(0.0, float(seconds))
    millis = int(round((total_seconds - int(total_seconds)) * 1000))
    if millis >= 1000:
        total_seconds += 1
        millis = 0
    total_secs_int = int(total_seconds)
    secs = total_secs_int % 60
    total_minutes = total_secs_int // 60
    mins = total_minutes % 60
    hours = total_minutes // 60
    return f"{hours:02d}:{mins:02d}:{secs:02d}.{millis:03d}"


def generate_srt(cues: list[dict[str, Any]]) -> str:
    """Generates SubRip (.srt) subtitle string from cues."""
    blocks = []
    index = 1
    for cue in cues:
        text = (cue.get("text") or "").strip()
        if not text:
            continue
        start = cue.get("start", 0.0)
        end = cue.get("end", start + cue.get("dur", 0.0))
        blocks.append(
            f"{index}\n{format_seconds_srt(start)} --> {format_seconds_srt(end)}\n{text}\n"
        )
        index += 1
    return "\n".join(blocks)


def generate_vtt(cues: list[dict[str, Any]]) -> str:
    """Generates WebVTT (.vtt) subtitle string from cues."""
    lines = ["WEBVTT", ""]
    index = 1
    for cue in cues:
        text = (cue.get("text") or "").strip()
        if not text:
            continue
        start = cue.get("start", 0.0)
        end = cue.get("end", start + cue.get("dur", 0.0))
        lines.append(str(index))
        lines.append(f"{format_seconds_vtt(start)} --> {format_seconds_vtt(end)}")
        lines.append(text)
        lines.append("")
        index += 1
    return "\n".join(lines)


def generate_txt(transcript_instance, include_timestamps: bool = False, language_code: str | None = None) -> str:
    """Generates plain text transcript, optionally with [MM:SS] timestamps."""
    if not include_timestamps:
        return transcript_instance.get_full_text(language_code)

    cues = transcript_instance.get_clean_cues(language_code)
    lines = []
    for cue in cues:
        lines.append(f"[{cue['start_formatted']}] {cue['text']}")
    return "\n".join(lines)


def generate_json_export(transcript_instance) -> str:
    """Generates formatted JSON string of the complete raw transcript data."""
    return json.dumps(transcript_instance.raw_data, indent=2, ensure_ascii=False)
