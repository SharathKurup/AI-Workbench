import re
import requests
from log_config import writelog
from constants import config

def extract_tts(content: str) -> tuple[str, str]:
    match = re.search(r'<tts>(.*?)</tts>', content, re.DOTALL)
    if match:
        tts_content = match.group(1).strip()
        # display_content = content[:match.start()].strip()
        display_content = content[match.end():].strip()
        # Remove trailing markdown artifacts like *** 
        display_content = re.sub(r'\n\*{3,}\s*$', '', display_content).strip()
        return display_content, tts_content
    return content, None

def clean_for_tts(content: str) -> str:
    # Remove <tts> tags if present
    content = re.sub(r'<tts>.*?</tts>', '', content, flags=re.DOTALL)
    # Remove math notation — must be before other processing
    content = re.sub(r'\$\$.*?\$\$', '', content, flags=re.DOTALL)
    content = re.sub(r'\$[^\$]+\$', '', content)
    # Remove LaTeX commands like \times, \text{}, \frac{}{} etc
    content = re.sub(r'\\[a-zA-Z]+\{[^}]*\}', '', content)  # \text{m/s}, \frac{a}{b}
    content = re.sub(r'\\[a-zA-Z]+', '', content)            # \times, \alpha etc
    # Remove scientific notation like 3 x 10^8
    content = re.sub(r'\d+\s*\^\s*\d+', '', content)
    # Remove code blocks
    content = re.sub(r'```[\s\S]*?```', 'code block', content)
    content = re.sub(r'`[^`]+`', '', content)
    # Remove headings
    content = re.sub(r'#{1,6}\s+', '', content)
    # Remove bold/italic
    content = re.sub(r'\*{1,3}([^*]+)\*{1,3}', r'\1', content)
    content = re.sub(r'_{1,2}([^_]+)_{1,2}', r'\1', content)
    # Remove links
    content = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', content)
    # Remove bullet points
    content = re.sub(r'^\s*[-*•]\s+', '', content, flags=re.MULTILINE)
    content = re.sub(r'^\s*\d+\.\s+', '', content, flags=re.MULTILINE)
    # Remove horizontal rules
    content = re.sub(r'^\s*[-*_]{3,}\s*$', '', content, flags=re.MULTILINE)
    # Convert newlines to pauses
    content = re.sub(r'\n{2,}', '. ', content)
    content = re.sub(r'\n', ' ', content)
    # Remove all remaining special characters except basic punctuation
    content = re.sub(r'[#>|~^\\]', '', content)
    # Clean up extra spaces
    content = re.sub(r'\s+', ' ', content).strip()
    return content


def prepare_for_tts(content: str) -> str:
    """
    Prepare content for TTS based on IS_TTS_FORMATTING flag.
    Returns cleaned text ready for TTS.
    """
    writelog(f"IS_TTS_FORMATTING: {config.IS_TTS_FORMATTING}", "info")
    if config.IS_TTS_FORMATTING:
        _, tts_content = extract_tts(content)
        writelog(f"Extracted TTS content: {tts_content}", "info")
        if tts_content:
            return tts_content
        # fallback to cleaner if tag missing
        writelog("TTS tag not found, falling back to markdown stripper", "warning")
        return clean_for_tts(content)
    else:
        return clean_for_tts(content)

def speak_raw(tts_text: str) -> bytes | None:
    """Send already-clean text directly to KittenTTS — skips prepare_for_tts"""
    timeout = max(30, len(tts_text) // 20 * 4)
    writelog(f"speak_raw: {len(tts_text)} chars, timeout {timeout}s", "info")
    try:
        response = requests.post(
            config.TTS_URL,
            json={"text": tts_text, "voice": config.TTS_VOICE, "speed": 1.0},
            timeout=timeout
        )
        if response.status_code == 200 and response.headers.get("content-type") == "audio/wav":
            writelog("TTS audio generated successfully", "info")
            return response.content
        else:
            writelog(f"TTS error: {response.status_code} - {response.text[:200]}", "error")
            return None
    except Exception as e:
        writelog(f"TTS request failed: {e}", "error")
        return None

def speak(content: str) -> bytes | None:
    """Full pipeline — extracts and cleans before sending to KittenTTS"""
    tts_text = prepare_for_tts(content)
    return speak_raw(tts_text)

# def speak(content: str) -> bytes | None:
    # tts_text = prepare_for_tts(content)
    # # print(f"Prepared TTS text: {tts_text}")
    # writelog(f"Sending to TTS: {tts_text[:100]}...", "info")

    # timeout = max(30, len(tts_text) // 20 * 2)
    # writelog(f"TTS timeout: {timeout}s", "info")

    # try:
    #     response = requests.post(
    #         config.TTS_URL,
    #         json={"text": tts_text, "voice": config.TTS_VOICE, "speed": 1.0},
    #         timeout=timeout
    #     )
    #     # Validate it's actually audio, not a JSON error response
    #     if response.status_code == 200 and response.headers.get("content-type") == "audio/wav":
    #         writelog("TTS audio generated successfully", "info")
    #         return response.content
    #     else:
    #         writelog(f"TTS error: {response.status_code} - {response.text[:200]}", "error")
    #         return None
    # except Exception as e:
    #     writelog(f"TTS request failed: {e}", "error")
    #     return None