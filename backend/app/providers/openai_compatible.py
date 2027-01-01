"""Any service that offers the OpenAI "chat completions" API."""
import json
import time
from urllib.parse import urlparse

import requests

from constants import config
from log_config import writelog

from .base import Provider, ProviderError, Reply, ToolCall

CONNECT_TIMEOUT = 10
# The longest silence allowed. A local model can be silent for minutes while it
# writes a tool call.
READ_TIMEOUT = 900
STATUS_CACHE_SECONDS = 60  # the panel asks every 1.5 seconds while it is open


class OpenAICompatibleProvider(Provider):
    def __init__(self, model: str):
        super().__init__(model)
        self._base_url = (config.LLM_BASE_URL or "").rstrip("/")
        self._name = urlparse(self._base_url).netloc.rpartition("@")[2]
        self._status = None
        self._status_time = 0.0

    def start(self):
        if not self._base_url.startswith(("http://", "https://")):
            raise ProviderError("LLM_BASE_URL must be set to an address that starts with http:// or https://.")
        if not isinstance(config.LLM_EXTRA_BODY, dict):
            raise ProviderError("LLM_EXTRA_BODY must be a JSON object.")
        writelog(f"Using model '{self.model}' from {self._name}", "info")

    def supports_tools(self) -> bool:
        return config.LLM_SUPPORTS_TOOLS  # the API has no standard way to ask

    def chat(self, messages, tools=None, progress=None) -> Reply:
        writelog(f"Calling {self._name} with model: {self.model}", "info")
        body = {
            "model": self.model,
            "messages": [self._to_openai(message) for message in messages],
            "stream": True,
            "stream_options": {"include_usage": True},  # ask for the token total
            **config.LLM_EXTRA_BODY,
        }
        if tools:
            body["tools"] = tools

        first_piece = None
        reply, calls, tokens = Reply(), _ToolCallBuilder(), None
        try:
            with self._request("POST", "/chat/completions", json=body, stream=True, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)) as response:
                self._check(response)
                for event in self._events(response):
                    # Some services send null or leave fields out, hence the `or`.
                    tokens = (event.get("usage") or {}).get("completion_tokens") or tokens
                    for choice in event.get("choices") or []:
                        delta = choice.get("delta") or {}
                        text = delta.get("content") or ""
                        thinking = delta.get("reasoning_content") or delta.get("reasoning")
                        reply.content += text
                        calls.add(delta.get("tool_calls") or [])
                        if first_piece is None and (text or thinking):
                            first_piece = time.monotonic()
                        if progress and (text or thinking):
                            progress.model_chunk(text)
        except requests.RequestException as e:
            # The error text can contain the address, so log only its type.
            writelog(f"Connection to {self._name} failed: {type(e).__name__}", "error")
            raise ProviderError(f"Lost or could not open the connection to {self._name}. Check LLM_BASE_URL and your connection.") from None

        reply.tool_calls = calls.finish()
        if progress:
            # The API does not report the writing time, so measure it from the first
            # piece. A tool call can arrive all at once, which says nothing about it.
            timed = first_piece is not None and not reply.tool_calls
            progress.model_finished(tokens, time.monotonic() - first_piece if timed else None)
        return reply

    def status(self) -> dict:
        if self._status is None or time.monotonic() - self._status_time > STATUS_CACHE_SECONDS:
            self._status = self._check_status()
            self._status_time = time.monotonic()
        return self._status

    def _check_status(self) -> dict:
        problem = None
        try:
            with self._request("GET", "/models", timeout=5) as response:
                if response.status_code in (401, 403):
                    problem = f"{self._name} rejected the API key. Check LLM_API_KEY."
                elif response.status_code >= 500:
                    problem = f"{self._name} has a problem (error {response.status_code}). Try again later."
                # Anything else means it is reachable. Not every service has /models.
        except requests.RequestException:
            problem = f"{self._name} cannot be reached. Check LLM_BASE_URL and your connection."
        return {"name": self._name, "available": problem is None, "loaded": None, "problem": problem}

    def _request(self, method: str, path: str, **options) -> requests.Response:
        headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {}
        return requests.request(method, self._base_url + path, headers=headers, **options)

    def _check(self, response: requests.Response):
        """Turn an error response into a message that says what to do."""
        code = response.status_code
        if code < 400:
            return
        if code in (401, 403):  # its text can include part of the key
            message = f"{self._name} rejected the API key. Check LLM_API_KEY."
        elif code == 404:
            message = f"{self._name} does not know this model or address. Check MODEL_NAME and LLM_BASE_URL."
        elif code == 429:
            message = f"{self._name} refused the request: too many requests, or no credit left."
        elif code >= 500:
            message = f"{self._name} has a problem (error {code}). Try again later."
        else:
            message = f"{self._name} refused the request (error {code}): {self._clean(_error_text(response))}"
        writelog(message, "error")
        raise ProviderError(message)

    def _events(self, response: requests.Response):
        """Yield each `data:` line of the stream as a dict."""
        for line in response.iter_lines():
            if not line.startswith(b"data:"):
                continue  # blank lines and keep-alive comments
            data = line[len(b"data:"):].strip()
            if data == b"[DONE]":
                return
            try:
                event = json.loads(data)
            except ValueError:
                raise ProviderError(f"{self._name} sent a reply that could not be read.") from None
            if event.get("error"):
                message = f"{self._name} stopped with an error: {self._clean(_message_of(event['error']))}"
                writelog(message, "error")
                raise ProviderError(message)
            yield event

    @staticmethod
    def _clean(text: str) -> str:
        if config.LLM_API_KEY:
            text = text.replace(config.LLM_API_KEY, "[key]")
        return text[:300]

    @staticmethod
    def _to_openai(message: dict) -> dict:
        """OpenAI matches a tool result to its call by ID, and sends arguments as JSON text."""
        result = {"role": message["role"], "content": message["content"]}
        if message.get("tool_calls"):
            result["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                }
                for call in message["tool_calls"]
            ]
        if message["role"] == "tool":
            result["tool_call_id"] = message["tool_call_id"]
        return result


class _ToolCallBuilder:
    """Puts tool calls together. One call can arrive in many pieces."""

    def __init__(self):
        self._calls = []  # {"id", "name", "arguments"} in order
        self._by_index = {}

    def add(self, pieces: list):
        for piece in pieces:
            index, call_id = piece.get("index"), piece.get("id")
            call = self._by_index.get(index)
            # Later pieces of a call have no ID. A new ID means a new call, even
            # from services that send the same index every time, or none.
            if call is None or (call_id and call["id"] and call_id != call["id"]):
                call = {"id": "", "name": "", "arguments": ""}
                self._calls.append(call)
                self._by_index[index] = call
            function = piece.get("function") or {}
            call["id"] = call["id"] or call_id or ""
            call["name"] = call["name"] or function.get("name") or ""
            arguments = function.get("arguments") or ""
            call["arguments"] += arguments if isinstance(arguments, str) else json.dumps(arguments)

    def finish(self) -> list[ToolCall]:
        result = []
        for number, call in enumerate(self._calls, start=1):
            arguments, error = {}, None
            try:
                arguments = json.loads(call["arguments"] or "{}")
            except ValueError:
                error = "The arguments were not valid JSON. Call the tool again with valid JSON."
            if not isinstance(arguments, dict):
                arguments, error = {}, "The arguments must be a JSON object. Call the tool again."
            result.append(ToolCall(call["name"], arguments, call["id"] or f"call_{number}", error))
        return result


def _message_of(error) -> str:
    return str(error.get("message") or error) if isinstance(error, dict) else str(error)


def _error_text(response: requests.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text
    return _message_of(body.get("error") or body) if isinstance(body, dict) else str(body)
