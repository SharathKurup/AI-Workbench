import re
from typing import NamedTuple
from tts import extract_tts

class ParsedResponse(NamedTuple):
    tts: str | None
    display: str


def parse_model_response(raw: str) -> ParsedResponse:
    """Parse a raw model response into tts and display parts.

    Rules:
    - If <tts>...</tts> tags exist, use them (tts may be empty string -> treated as None).
    - Else: if the response contains two or more paragraphs separated by blank lines,
      treat the first paragraph as the spoken version (tts) and the remainder as display.
    - Else: tts is None and display is full response.

    Returns ParsedResponse(tts, display)
    """
    if raw is None:
        return ParsedResponse(None, "")
    if not isinstance(raw, str):
        raw = str(raw)
    raw = raw.strip()
    # Check for explicit tags first
    if "<tts>" in raw and "</tts>" in raw:
        display, tts = extract_tts(raw)
        tts_val = tts if tts else None
        display = display.strip() if display else ""
        return ParsedResponse(tts_val, display)

    # Split on two or more newlines — first paragraph could be intended TTS
    parts = re.split(r"\n{2,}", raw, maxsplit=1)
    if len(parts) == 2:
        first, rest = parts[0].strip(), parts[1].strip()
        # If first paragraph is non-empty and rest is non-empty, treat as tts+display
        if first and rest:
            return ParsedResponse(first, rest)

    # Fallback: no separate TTS
    return ParsedResponse(None, raw)
