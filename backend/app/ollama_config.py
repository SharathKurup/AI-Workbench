from log_config import writelog
import ollama
import os
import subprocess
import time

_ollama_process = None

def is_ollama_running():
    try:
        ollama.list()
        return True
    except Exception:
        return False
    
def start_ollama_server():
    global _ollama_process
    if is_ollama_running(): return True
    try:
        env = os.environ.copy()
        env["OLLAMA_FLASH_ATTENTION"] = "1"
        env["OLLAMA_KV_CACHE_TYPE"] = "q8_0"  # Another 2026 speed optimization

        _ollama_process = subprocess.Popen(
            ['ollama', 'serve'], env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        for i in range(20):
            if is_ollama_running():
                writelog(f"Ollama started successfully.","info")
                return True
            time.sleep(1)
        return False
    except Exception as e:
        writelog(f"Ollama startup error: {e}","error")
        return False

def cleanup_ollama():
    if _ollama_process:
        _ollama_process.terminate()
        writelog("Ollama process terminated.", "info")

def check_model_capability(model_name):
    try:
        model_details = ollama.show(model_name)
        # print(f"Model '{model_name}' details: {model_details}")
        capabilities = getattr(model_details, "capabilities", [])
        if "tools" in capabilities:
            writelog(f"Model '{model_name}' supports tools.","info")
            return True
        else:
            writelog(f"Model '{model_name}' does NOT support tools. Available: {capabilities}", "info")
            return False
                
    except Exception as e:
        writelog(f"Model '{model_name}' check failed: {e}", "error")
        return False
