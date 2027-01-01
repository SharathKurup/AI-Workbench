"""Short chat titles, written by a small local model (TITLE_MODEL).

A separate model is used so that the main one is not disturbed: Ollama can keep
reusing the conversation the main model has already read.
"""
import re

import ollama

from constants import config
from log_config import writelog

MAX_LENGTH = 60
MAX_WORDS = 10

PROMPT = (
    "Write a title of 3 to 6 words for a chat that starts with the message below. "
    "Use the same language as the message. Do not answer the message. "
    "Reply with the title only.\n\nMessage: "
)

_GREETING = re.compile(
    r"(hi+|hello|hey+|hiya|yo|namaste|namaskar|नमस्ते|नमस्कार|good (morning|afternoon|evening)|how are you|thanks|thank you)"
    r"(\s+(there|nova|all|everyone))?",
    re.IGNORECASE,
)


def is_greeting(message: str) -> bool:
    """True if the message says nothing about the topic of the chat."""
    parts = [part.strip() for part in re.split(r"[,.!?\n]+", message) if part.strip()]
    return all(_GREETING.fullmatch(part) for part in parts)


def clean_title(text: str) -> str | None:
    """Tidy what the model wrote. Returns None if it does not look like a title."""
    line = next((line for line in text.splitlines() if line.strip()), "")
    line = re.sub(r"^\W*title\W*:", "", line.strip(), flags=re.IGNORECASE)
    line = " ".join(line.split()).strip(" \"'“”‘’`*#.:;,-")
    if not line or len(line) > MAX_LENGTH or len(line.split()) > MAX_WORDS:
        return None
    return line


def write_title(question: str) -> str | None:
    """Ask the small model for a title. Returns None if the answer is unusable."""
    options = {"num_ctx": 1024, "num_predict": 24, "temperature": 0}
    keep_alive = "1m"
    if config.TITLE_MODEL == config.MODEL_NAME:
        # Other settings would make Ollama load the main model again.
        options["num_ctx"] = config.NUM_CTX
        keep_alive = None
    else:
        # Stay off the graphics card, so the main model is not pushed out of it.
        options["num_gpu"] = 0
    reply = ollama.Client(timeout=60).chat(
        model=config.TITLE_MODEL,
        messages=[{"role": "user", "content": PROMPT + question[:500]}],
        options=options,
        keep_alive=keep_alive,
        think=False,
    )
    title = clean_title(reply.message.content or "")
    writelog(f"Chat title from {config.TITLE_MODEL}: {title!r}", "info")
    return title
