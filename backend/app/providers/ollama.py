"""Ollama, through its own API."""
import os
import subprocess
import time

import ollama
import psutil

from constants import config
from log_config import writelog

from .base import Provider, ProviderError, Reply, ToolCall


class OllamaProvider(Provider):
    def __init__(self, model: str):
        super().__init__(model)
        self._process = None  # set only if this app started the server

    def start(self):
        if self._is_running():
            writelog("Ollama server is already running.", "info")
            return
        writelog("Ollama server is not running. Attempting to start it...", "warning")
        self._start_server()

    def stop(self):
        if self._process:
            self._process.terminate()
            self._process = None
            writelog("Ollama process terminated.", "info")

    def supports_tools(self) -> bool:
        try:
            capabilities = getattr(ollama.show(self.model), "capabilities", None) or []
        except Exception as e:
            writelog(f"Model '{self.model}' check failed: {e}", "error")
            return False
        writelog(f"Model '{self.model}' capabilities: {capabilities}", "info")
        return "tools" in capabilities

    def chat(self, messages, tools=None, progress=None) -> Reply:
        """Ollama sends a tool call in one piece, so nothing arrives while it is written."""
        writelog(f"Calling Ollama with model: {self.model}", "info")
        request = {
            "model": self.model,
            "messages": [self._to_ollama(message) for message in messages],
            "options": {"num_ctx": config.NUM_CTX},
            "think": config.OLLAMA_THINK,
            "stream": True,
        }
        if tools:
            request["tools"] = tools

        reply, thinking, last = Reply(), [], None
        try:
            for last in ollama.chat(**request):
                message = last.message
                if message.content:
                    reply.content += message.content
                if message.thinking:
                    thinking.append(message.thinking)
                for call in message.tool_calls or []:
                    reply.tool_calls.append(ToolCall(
                        name=call.function.name,
                        arguments=dict(call.function.arguments or {}),
                        id=f"call_{len(reply.tool_calls) + 1}",  # Ollama has no IDs
                    ))
                if progress and (message.content or message.thinking):
                    progress.model_chunk(message.content or "")
        except Exception as e:
            writelog(f"Error calling Ollama: {e}", "error")
            raise

        # The last piece carries the exact totals. Durations are in nanoseconds.
        if progress and last:
            progress.model_finished(last.eval_count, (last.eval_duration or 0) / 1e9)
        if thinking:
            writelog(f"Ollama thinking: {''.join(thinking)}", "info")
        return reply

    def status(self) -> dict:
        try:
            models = ollama.Client(timeout=3).ps().models
        except Exception:
            return {
                "name": "Ollama",
                "available": False,
                "loaded": False,
                "problem": "Ollama is not running. Start it to get answers.",
            }
        wanted = self.model.removesuffix(":latest")
        loaded = any((m.model or "").removesuffix(":latest") == wanted for m in models)
        return {"name": "Ollama", "available": True, "loaded": loaded, "problem": None}

    @staticmethod
    def _to_ollama(message: dict) -> dict:
        """Ollama matches a tool result to its call by tool name, not by ID."""
        result = {"role": message["role"], "content": message["content"]}
        if message.get("tool_calls"):
            result["tool_calls"] = [
                {"function": {"name": call.name, "arguments": call.arguments}}
                for call in message["tool_calls"]
            ]
        if message["role"] == "tool":
            result["tool_name"] = message["tool_name"]
        return result

    @staticmethod
    def _is_running() -> bool:
        try:
            ollama.list()
            return True
        except Exception:
            return False

    def _start_server(self):
        env = os.environ.copy()
        env["OLLAMA_FLASH_ATTENTION"] = "1"
        env["OLLAMA_KV_CACHE_TYPE"] = "q8_0"
        env["OLLAMA_KEEP_ALIVE"] = "1h"
        env["OLLAMA_NUM_THREADS"] = str(max(1, psutil.cpu_count(logical=True) - 2))
        try:
            self._process = subprocess.Popen(
                ["ollama", "serve"], env=env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            raise ProviderError("Ollama was not found. Is it installed and on PATH?")

        writelog("Waiting for Ollama to start...", "info")
        for attempt in range(20):
            time.sleep(1)
            if self._is_running():
                writelog(f"Ollama started successfully after {attempt + 1}s.", "info")
                return
        raise ProviderError("Ollama did not start within 20 seconds.")
