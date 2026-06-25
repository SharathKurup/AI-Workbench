from enum import Enum
from dataclasses import dataclass, field
import time


class ReadyState(str, Enum):
    STARTING = "starting"
    WARMING_UP = "warming_up"  # NEW: model loading in progress
    READY = "ready"
    FAILED = "failed"
    DEGRADED = "degraded"  # NEW: backend running but model failed


@dataclass
class AppReadiness:
    state: ReadyState = ReadyState.STARTING
    ollama_running: bool = False
    model_loaded: bool = False
    docker_ok: bool = True
    error: str | None = None
    last_checked: float = field(default_factory=time.time)
    warmup_attempts: int = 0  # NEW: track attempts
    warmup_max_attempts: int = 3  # NEW: max attempts

    def to_dict(self):
        return {
            "state": self.state,
            "ollama": self.ollama_running,
            "model": self.model_loaded,
            "docker": self.docker_ok,
            "error": self.error,
            "last_checked": self.last_checked,
            "warmup_attempts": self.warmup_attempts,
            "warmup_max_attempts": self.warmup_max_attempts,
        }


# Single shared instance
readiness = AppReadiness()