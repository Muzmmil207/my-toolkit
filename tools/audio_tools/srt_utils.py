import re
from typing import TypedDict


class SubtitleCue(TypedDict):
    index: int
    start: float
    end: float
    text: str


TIMESTAMP_PATTERN = re.compile(
    r"(?P<hours>\d{2}):(?P<mins>\d{2}):(?P<secs>\d{2})[,\.](?P<millis>\d{3})"
)


def timecode_to_seconds(tc: str) -> float:
    """Converts HH:MM:SS,mmm or HH:MM:SS.mmm to seconds as float."""
    match = TIMESTAMP_PATTERN.search(tc.strip())
    if not match:
        raise ValueError(f"Invalid timecode format: {tc}")
    hours = int(match.group("hours"))
    mins = int(match.group("mins"))
    secs = int(match.group("secs"))
    millis = int(match.group("millis"))
    return (hours * 3600) + (mins * 60) + secs + (millis / 1000.0)


def seconds_to_timecode(seconds: float) -> str:
    """Converts seconds into standard SRT timecode (HH:MM:SS,mmm)."""
    if seconds < 0:
        seconds = 0
    hours = int(seconds // 3600)
    remainder = seconds % 3600
    mins = int(remainder // 60)
    secs = int(remainder % 60)
    millis = int(round((remainder - int(remainder)) * 1000))
    if millis >= 1000:
        millis = 999
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


CUE_BLOCK_PATTERN = re.compile(
    r"(?:(?P<index>\d+)\s*\r?\n)?"
    r"(?P<start>\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(?P<end>\d{2}:\d{2}:\d{2}[,\.]\d{3})"
    r"(?:[^\r\n]*\r?\n)"
    r"(?P<text>[\s\S]*?)(?=(?:\r?\n\s*\r?\n|\Z))",
    re.MULTILINE,
)


def parse_srt(content: str) -> list[SubtitleCue]:
    """
    Parses a standard .srt subtitle text string into a structured list of cues.
    Strips subtitle HTML tags like <i>, <b>, <font>, etc.
    """
    # Remove BOM if present
    content = content.lstrip("\ufeff")
    
    # Normalize line endings
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    
    cues: list[SubtitleCue] = []
    blocks = re.split(r"\n\s*\n+", content.strip())
    
    idx_counter = 1
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        
        lines = block.split("\n")
        time_line_index = -1
        
        for i, line in enumerate(lines):
            if "-->" in line:
                time_line_index = i
                break
                
        if time_line_index == -1:
            continue
            
        time_line = lines[time_line_index]
        arrow_parts = time_line.split("-->")
        if len(arrow_parts) != 2:
            continue
            
        try:
            start_sec = timecode_to_seconds(arrow_parts[0])
            end_sec = timecode_to_seconds(arrow_parts[1])
        except ValueError:
            continue
            
        text_lines = lines[time_line_index + 1 :]
        raw_text = " ".join([l.strip() for l in text_lines if l.strip()])
        # Strip simple HTML formatting tags
        clean_text = re.sub(r"<[^>]+>", "", raw_text).strip()
        
        if clean_text:
            cues.append(
                {
                    "index": idx_counter,
                    "start": round(start_sec, 3),
                    "end": round(end_sec, 3),
                    "text": clean_text,
                }
            )
            idx_counter += 1
            
    return cues
