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

    # If the model emitted tool call markers, treat this as an intermediate
    # response and do NOT extract or return a <tts> piece. This prevents
    # intermediate acknowledgements (e.g. "Let me check...") from being
    # used as the spoken TTS output during multi-step tool execution.
    if re.search(r'<call:[^>]+/>', raw):
        return ParsedResponse(None, raw)

    if "<tts>" in raw and "</tts>" in raw:
        display, tts = extract_tts(raw)
        tts_val = tts if tts else None
        display = display.strip() if display else ""
        return ParsedResponse(tts_val, display)

    return ParsedResponse(None, raw)
