"""The common shape every model provider uses.

chat_loop works only with these classes. Each provider translates between them
and its own API, so adding a provider does not change the rest of the app.

Messages are dicts with `role` and a string `content`. Two kinds carry more:
- assistant: `tool_calls`, a list of ToolCall
- tool: `tool_call_id` and `tool_name`, which say which call it answers
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    name: str
    arguments: dict
    id: str = ""
    error: str | None = None  # set when the arguments could not be read


@dataclass
class Reply:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class ProviderError(Exception):
    """A problem to show to the user. The message must never contain a key."""


class Provider(ABC):
    def __init__(self, model: str):
        self.model = model

    def start(self):
        """Get ready when the backend starts. Raise ProviderError if that fails."""

    def stop(self):
        """Clean up when the backend stops."""

    @abstractmethod
    def supports_tools(self) -> bool:
        """False makes the app describe the tools in the prompt instead."""

    @abstractmethod
    def chat(self, messages: list, tools: list | None = None, progress=None) -> Reply:
        """Send the conversation and return the whole reply.

        Call progress.model_chunk() for each piece and progress.model_finished()
        at the end, so the browser can show the reply while it is written.
        """

    @abstractmethod
    def status(self) -> dict:
        """Return the state shown in the status panel:

        name: what the user knows the service as
        available: whether it can be reached
        loaded: whether the model is in memory, or None if that is not known
        problem: what to do if it is not available, otherwise None
        """
