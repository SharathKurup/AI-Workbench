import re
import xml.etree.ElementTree as ET
from log_config import writelog

def parse_calls(xml_tag):
    try:
        wrapped = f'<root xmlns:call="tool">{xml_tag}</root>'
        root = ET.fromstring(wrapped)

        results = []
        for elem in root:
            tag_name = elem.tag.rsplit('}', 1)[-1]
            results.append({
                "tool": tag_name,
                "args": elem.attrib
            })
        return results

    except ET.ParseError as e:
        writelog(f"XML parsing error: {e}. Input was: {xml_tag}", "error")
        return []


TEXT_TOOL_CALL = re.compile(r"<tool_code>|```tool_code|<call:\w+")


def has_text_tool_call(content) -> bool:
    """True if a native-mode reply contains a tool call written as plain text."""
    return isinstance(content, str) and bool(TEXT_TOOL_CALL.search(content))


HTML_DOCUMENT = re.compile(r"(?:<!doctype html[^>]*>\s*)?<html\b.*?</html>", re.DOTALL | re.IGNORECASE)
SAVE_CLAIM = re.compile(r"file_io|\b(?:has|have|is|was|been|successfully|and)\s+(?:\w+\s+)?saved\b", re.IGNORECASE)
HTML_FILENAME = re.compile(r"[\w-]+\.html\b", re.IGNORECASE)
# The code block or fake call around the page, which should not be shown in chat.
PAGE_WRAPPERS = (
    re.compile(r"<tool_code>.*?</tool_code>", re.DOTALL),
    re.compile(r"```\w*\n.*?```", re.DOTALL),
)


def extract_unsaved_page(content) -> dict | None:
    """Find an HTML page the model claims it saved but only wrote in its reply.

    Returns {"filename", "html", "reply"}, where `reply` has the page removed,
    or None if the reply does not look like that.
    """
    if not isinstance(content, str):
        return None
    page = HTML_DOCUMENT.search(content)
    outside = content[:page.start()] + content[page.end():] if page else ""
    filename = HTML_FILENAME.search(outside)
    if not page or not filename or not SAVE_CLAIM.search(outside):
        return None

    html = page.group(0)
    if '=\\"' in html:  # written as a quoted string argument
        html = html.replace('\\"', '"')

    reply = content
    for wrapper in PAGE_WRAPPERS:
        reply = wrapper.sub(lambda m: "" if page.group(0) in m.group(0) else m.group(0), reply)
    reply = reply.replace(page.group(0), "")
    return {"filename": filename.group(0), "html": html, "reply": reply.strip()}


# The user wants a file: "save ...", or "create/make/write ... file/note/...".
FILE_REQUEST = re.compile(
    r"\b(?:save|store|export)\b"
    r"|\b(?:create|make|write|generate|build)\b[^\n]*\b(?:file|note|html|markdown|dashboard)s?\b",
    re.IGNORECASE,
)
# A question about an earlier file, such as "Where did you save it?"
FILE_QUESTION = re.compile(r"^\s*(?:where|what|which|when|why|how|who|did|do|does|is|are|was|were|has|have)\b", re.IGNORECASE)
_DONE = r"(?:saved|created|stored|written|generated|exported)"
_FILE = r"(?:file|note|document|page|dashboard|report|folder)s?"
FILE_CLAIM = re.compile(
    rf"\bI(?:['\u2019]ve|\s+have)?\s+(?:\w+\s+){{0,2}}{_DONE}\b[^\n]{{0,100}}\b{_FILE}\b"
    rf"|\b{_FILE}\b[^\n]{{0,100}}\b(?:has|have|was|were|is)\s+(?:\w+\s+){{0,2}}{_DONE}\b"
    r"|\bsaved\s+(?:\w+\s+)?(?:to|in|as|under)\b",
    re.IGNORECASE,
)


def claims_unsaved_file(user_input: str, content) -> bool:
    """True if the user asked for a file and the reply says it was saved.

    Call this only when no file was saved during the request.
    """
    return (
        isinstance(content, str)
        and bool(FILE_REQUEST.search(user_input))
        and not FILE_QUESTION.match(user_input)
        and bool(FILE_CLAIM.search(content))
    )
