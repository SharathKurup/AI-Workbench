import re
from typing import NamedTuple
from tts import extract_tts

class ParsedResponse(NamedTuple):
    tts: str | None
    display: str


def parse_model_response(raw: str) -> ParsedResponse:
    """Parse a raw model response into tts and display parts.

    Rules:
    - If <tts>...</tts> tags exist, use them for spoken audio.
    - Else, if the response contains a clear two-part structure with a spoken section
      followed by a display section, treat the first section as tts and the second as display.
    - Else: tts is None and display is full response.

    Returns ParsedResponse(tts, display)
    """
    if raw is None:
        return ParsedResponse(None, "")
    if not isinstance(raw, str):
        raw = str(raw)
    raw = raw.strip()

    if "<tts>" in raw and "</tts>" in raw:
        display, tts = extract_tts(raw)
        tts_val = tts if tts else None
        display = display.strip() if display else ""
        return ParsedResponse(tts_val, display)

    # Support a simple two-part response where the first paragraph is the spoken version
    # and the second part is the fuller display version.
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", raw) if p.strip()]
    if len(paragraphs) >= 2:
        first = paragraphs[0]
        rest = "\n\n".join(paragraphs[1:])
        if first and rest:
            return ParsedResponse(first, rest)

    return ParsedResponse(None, raw)
