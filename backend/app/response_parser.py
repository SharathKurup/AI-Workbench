import re
from typing import NamedTuple
from tts import extract_tts
from parser import has_text_tool_call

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


def split_answer(content: str, tts_formatting: bool) -> ParsedResponse:
    """Split a finished answer into the spoken part and the text shown in chat."""
    if not tts_formatting:
        return ParsedResponse(None, content)
    parsed = parse_model_response(content)
    display = (parsed.display.strip() or content) if parsed.tts else content
    # Hard fallback strip
    display = re.sub(r'\n*<tts>.*?</tts>', '', display, flags=re.DOTALL).strip()
    display = re.sub(r'\n\*{3,}\s*$', '', display).strip()
    return ParsedResponse(parsed.tts, display)


# How much of a reply without a <tts> part to wait for before showing it, in
# case the tag is still coming.
HOLD_CHARS = 100


def _may_be_label(text: str, label: str) -> bool:
    """True if `text` could be the start of a label such as "2. Display version:"."""
    letters = re.sub(r"[\s*#]", "", text).lower()
    return label.startswith(letters) or label[2:].startswith(letters)


def visible_so_far(raw: str, tts_formatting: bool) -> str:
    """Return the part of an unfinished reply that is safe to show in chat.

    Hides the spoken part, the labels copied from tts.txt and tool calls
    written as text.
    """
    if has_text_tool_call(raw):
        return ""
    if tts_formatting:
        if "<tts>" in raw:
            spoken, closed, rest = raw.partition("</tts>")
            if not closed or _may_be_label(rest, "2.displayversion:"):
                return ""
        elif len(raw) < HOLD_CHARS or _may_be_label(raw, "1.spokenversion:"):
            return ""
    # Leave out a tag that has only partly arrived, such as "<call".
    raw = re.sub(r"<[^<>\n]{0,20}$", "", raw)
    return split_answer(raw, tts_formatting).display
