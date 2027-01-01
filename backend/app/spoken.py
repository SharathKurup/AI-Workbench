"""The short spoken version of an answer.

It is written after the answer, in a request of its own. When these rules were
part of the system prompt, the model often announced a tool instead of calling it.
"""
import re
import time
from pathlib import Path

from log_config import writelog
from tts import clean_for_tts

MAX_CHARS = 600  # about 40 seconds of speech
SHORT_ANSWER_CHARS = 200

# Older chats have the earlier speech rules saved in their system prompt.
_OLD_RULES = re.compile(r"^## Audio Response\n.*?(?=^## Goal$|\Z)", re.DOTALL | re.MULTILINE)


def without_speech_rules(system_prompt: str) -> str:
    return _OLD_RULES.sub("", system_prompt)


def _request() -> str:
    return (Path(__file__).parent / "prompts" / "tts.txt").read_text(encoding="utf-8").strip()


def _can_be_read_as_is(answer: str) -> bool:
    """A short plain reply, such as a greeting. The voice reads digits badly."""
    return len(answer) <= SHORT_ANSWER_CHARS and not re.search(r"[\d\n*_`#|<>\[\]$/]", answer)


def _shorten(text: str) -> str:
    """Cut a text that is too long after its last full sentence."""
    if len(text) <= MAX_CHARS:
        return text
    cut = text[:MAX_CHARS]
    end = max(cut.rfind(mark) for mark in (". ", "! ", "? ", "। "))
    return cut[:end + 1] if end > 0 else cut.rsplit(" ", 1)[0]


def write_spoken(provider, messages: list, tools: list | None) -> str | None:
    """Ask the model to say its last answer in a few words. Returns None if it cannot.

    The whole conversation and the same tools are sent again on purpose. The model
    has already read them, so it only has to read the request at the end.
    """
    answer = messages[-1]["content"]
    if _can_be_read_as_is(answer):
        return answer
    started = time.monotonic()
    try:
        reply = provider.chat(messages + [{"role": "user", "content": _request()}], tools=tools)
    except Exception as e:
        # The answer is already on the screen, so this is not worth an error there.
        writelog(f"Could not write the spoken version: {e}", "warning")
        return None
    text = re.sub(r"</?tts>", "", reply.content)
    text = "" if reply.tool_calls or "<call:" in text else _shorten(clean_for_tts(text))
    if not text:
        writelog("The model wrote no usable spoken version", "warning")
        return None
    writelog(f"Spoken version written in {time.monotonic() - started:.1f}s: {text}", "info")
    return text
