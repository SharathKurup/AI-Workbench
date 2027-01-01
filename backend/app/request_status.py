"""Live status of chat requests: the current step, the time and the token counts.

chat_loop runs in a worker thread and reports here. Each report is kept for
GET /status and, when the browser is listening, also sent as an event.
"""
import threading
import time
from collections import deque

from constants import config
from response_parser import visible_so_far

TOOL_LABELS = {
    "get_websearch": "Searching the web",
    "get_news": "Checking the news",
    "get_weather": "Checking the weather",
    "get_datetime": "Checking the time",
    "get_location": "Finding the location",
    "file_io": "Saving the file",
    "get_route": "Finding the route",
}
DECIDING = "Deciding what to do"
PREPARING = "Preparing the answer"
WRITING = "Writing the answer"
TOKEN_EVENT_INTERVAL = 0.3  # seconds

# In memory only, so restarting the backend clears both.
_lock = threading.Lock()
_active: list["RequestStatus"] = []
_recent: deque = deque(maxlen=10)


class RequestStatus:
    def __init__(self, question: str = "", on_event=None):
        self.question = " ".join(question.split())[:80]
        self.shown = ""  # answer text sent to the browser so far
        self._on_event = on_event or (lambda event: None)
        self._started = time.monotonic()
        self._finished = None
        self._steps = []  # [label, start time]
        self._tools = []
        self.routes = []  # for the map
        self._model = None
        self._tokens = 0  # exact, from finished model calls
        # Only calls with a known writing time count towards the speed.
        self._timed_tokens = 0
        self._generation_seconds = 0.0
        self._live_tokens = 0  # counted so far in the running model call
        self._last_token_event = 0.0
        self._raw = ""

    # --- Reports from chat_loop and chat_with_model ---

    def step(self, label: str):
        if self._steps and self._steps[-1][0] == label:
            return
        self._steps.append([label, time.monotonic()])
        self._on_event({"type": "step", "label": label})

    def tools_started(self, names: list):
        self._show("")  # text written before a tool call is not the answer
        self._tools.extend(names)
        if len(names) == 1:
            self.step(TOOL_LABELS.get(names[0], f"Using {names[0]}"))
        else:
            self.step(f"Using {len(names)} tools")

    def route_ready(self, route: dict):
        self.routes.append(route)

    def model_started(self, model: str, label: str):
        self._model = model
        self._raw = ""
        self._show("")
        self.step(label)

    def model_chunk(self, text: str):
        """Called for each piece the model writes. One piece is about one token."""
        self._live_tokens += 1
        if self._steps and self._steps[-1][0] == DECIDING:
            self.step(PREPARING)  # it is writing text, not a tool call
        now = time.monotonic()
        if now - self._last_token_event >= TOKEN_EVENT_INTERVAL:
            self._last_token_event = now
            self._on_event({"type": "tokens", "count": self._tokens + self._live_tokens})
        if text:
            self._raw += text
            self._show(visible_so_far(self._raw, config.IS_TTS_FORMATTING))

    def model_finished(self, tokens: int | None, seconds: float | None):
        """Replace the live count with the exact totals reported by the provider.

        `seconds` is the time spent writing, or None if the provider cannot tell.
        """
        tokens = tokens or self._live_tokens
        self._tokens += tokens
        if seconds:
            self._timed_tokens += tokens
            self._generation_seconds += seconds
        self._live_tokens = 0
        self._on_event({"type": "tokens", "count": self._tokens})

    def show_final(self, text: str):
        self._show(text)

    def _show(self, text: str):
        """Send only what is new, or replace the text if it changed."""
        if text == self.shown:
            return
        if text and not self.shown:
            self.step(WRITING)
        if text.startswith(self.shown):
            self._on_event({"type": "text", "text": text[len(self.shown):]})
        else:
            self._on_event({"type": "replace", "text": text})
        self.shown = text

    # --- Results ---

    def stats(self) -> dict:
        end = self._finished or time.monotonic()
        tokens = self._tokens + self._live_tokens
        speed = self._timed_tokens / self._generation_seconds if self._generation_seconds else None
        return {
            "model": self._model,  # None when the answer did not need the model
            "seconds": round(end - self._started, 1),
            "tokens": tokens,
            "tokens_per_second": round(speed, 1) if speed else None,
            "tools": list(self._tools),
        }

    def snapshot(self) -> dict:
        end = self._finished or time.monotonic()
        steps = list(self._steps)
        ends = [start for _, start in steps[1:]] + [end]
        return {
            "question": self.question,
            "steps": [
                {"label": label, "seconds": round(stop - start, 1)}
                for (label, start), stop in zip(steps, ends)
            ],
            **self.stats(),
        }

    def __enter__(self):
        with _lock:
            _active.append(self)
        return self

    def __exit__(self, error_type, error, traceback):
        self._finished = time.monotonic()
        with _lock:
            _active.remove(self)
            _recent.appendleft({**self.snapshot(), "failed": error_type is not None})


def get_request_status() -> dict:
    with _lock:
        current = _active[-1] if _active else None
        recent = list(_recent)
    return {"current": current.snapshot() if current else None, "recent": recent}
