from log_config import writelog
import ollama
import os
import subprocess
import time
import psutil

_ollama_process = None

def get_safe_threads() -> int:
    cores = psutil.cpu_count(logical=True)
    return max(1, cores - 2)

def is_ollama_running() -> bool:
    try:
        ollama.list()
        return True
    except Exception:
        return False

def get_ollama_status(model_name: str) -> dict:
    """Return whether Ollama is running and whether the model is in memory."""
    try:
        loaded = ollama.Client(timeout=3).ps().models
    except Exception:
        return {"running": False, "loaded": False}
    wanted = model_name.removesuffix(":latest")
    return {
        "running": True,
        "loaded": any((m.model or "").removesuffix(":latest") == wanted for m in loaded),
    }

def start_ollama_server() -> bool:
    global _ollama_process
    if is_ollama_running():
        writelog("Ollama is already running.", "info")
        return True

    try:
        env = os.environ.copy()
        env["OLLAMA_FLASH_ATTENTION"] = "1"
        env["OLLAMA_KV_CACHE_TYPE"] = "q8_0"
        env["OLLAMA_KEEP_ALIVE"] = '1h'
        env["OLLAMA_NUM_THREADS"] = str(get_safe_threads())
        writelog(f"Ollama threads set to: {env['OLLAMA_NUM_THREADS']}", "info")

        _ollama_process = subprocess.Popen(
            ['ollama', 'serve'], env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

        writelog("Waiting for Ollama to start...", "info")
        for attempt in range(20):
            time.sleep(1)
            if is_ollama_running():
                writelog(f"Ollama started successfully after {attempt + 1}s.", "info")
                return True
            writelog(f"Waiting... ({attempt + 1}/20)", "info")

        writelog("Ollama failed to start within 20 seconds.", "error")
        return False

    except FileNotFoundError:
        writelog("Ollama executable not found. Is it installed and on PATH?", "error")
        return False
    except Exception as e:
        writelog(f"Ollama startup error: {e}", "error")
        return False

def cleanup_ollama() -> None:
    if _ollama_process:
        _ollama_process.terminate()
        writelog("Ollama process terminated.", "info")

def check_model_capability(model_name: str) -> bool:
    try:
        model_details = ollama.show(model_name)
        capabilities = getattr(model_details, "capabilities", [])
        if "tools" in capabilities:
            writelog(f"Model '{model_name}' supports tools.", "info")
            return True
        else:
            writelog(f"Model '{model_name}' does NOT support tools. Available: {capabilities}", "info")
            return False
    except Exception as e:
        writelog(f"Model '{model_name}' check failed: {e}", "error")
        return False