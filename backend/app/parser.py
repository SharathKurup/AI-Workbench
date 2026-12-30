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
