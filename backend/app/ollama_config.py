from log_config import writelog
import ollama
import os
import subprocess
import time
import asyncio
import psutil
import socket
import platform

_ollama_process = None


def get_safe_threads() -> int:
    cores = psutil.cpu_count(logical=True)
    return max(1, cores - 2)


def get_available_memory() -> int:
    """Get available RAM in GB"""
    mem = psutil.virtual_memory()
    return mem.available / (1024 ** 3)


def is_ollama_running() -> bool:
    try:
        # Try multiple connection methods
        ollama.list()
        return True
    except Exception as e:
        # Check if port is actually open
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex(('127.0.0.1', 11434))
            sock.close()
            if result == 0:
                # Port is open but Ollama API not responding - server may be starting
                return False
        except:
            pass
        return False


def diagnose_environment():
    """Check for VM-related configuration issues"""
    writelog("=== Environment Diagnostics ===", "info")

    # Check for VM artifacts
    vm_detected = False
    vm_indicators = [
        'VBOX', 'VMWARE', 'VIRTUAL', 'HYPER-V', 'QEMU'
    ]

    for indicator in vm_indicators:
        for key, value in os.environ.items():
            if indicator.lower() in key.lower() or indicator.lower() in str(value).lower():
                writelog(f"VM indicator found: {key}={value}", "warning")
                vm_detected = True
                break

    # Check network interfaces (VMs often create virtual adapters)
    try:
        import netifaces
        interfaces = netifaces.interfaces()
        for iface in interfaces:
            if any(vm_key in iface.lower() for vm_key in ['vbox', 'vmnet', 'hyper-v', 'virtual']):
                writelog(f"Virtual network interface detected: {iface}", "warning")
                vm_detected = True
    except ImportError:
        pass  # netifaces not installed

    # Check for Hyper-V
    try:
        import wmi
        c = wmi.WMI()
        for service in c.Win32_Service():
            if 'hyper-v' in service.Name.lower() and service.State == 'Running':
                writelog("Hyper-V service is running", "warning")
                vm_detected = True
    except:
        pass

    # Check current IP configuration
    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        writelog(f"Hostname: {hostname}", "info")
        writelog(f"Local IP: {local_ip}", "info")

        # Check if localhost resolves properly
        localhost = socket.gethostbyname('localhost')
        writelog(f"localhost resolves to: {localhost}", "info")

        if localhost != '127.0.0.1':
            writelog("WARNING: localhost does not resolve to 127.0.0.1! This can break Ollama.", "error")
    except:
        pass

    return vm_detected


def start_ollama_server() -> bool:
    global _ollama_process

    # Diagnose environment first
    diagnose_environment()

    if is_ollama_running():
        writelog("Ollama is already running.", "info")
        return True

    try:
        avail_gb = get_available_memory()
        writelog(f"Available system memory: {avail_gb:.2f} GB", "info")

        env = os.environ.copy()

        # Clean environment - remove any VM-related variables that might interfere
        vm_vars_to_remove = [
            'VBOX_MSI_INSTALL_PATH', 'VBOX_APP_HOME',
            'VMWARE_', 'HYPERVISOR', 'VIRTUAL_ENV'
        ]
        for var in vm_vars_to_remove:
            for key in list(env.keys()):
                if var.lower() in key.lower():
                    del env[key]
                    writelog(f"Removed environment variable: {key}", "info")

        # CRITICAL: Set Ollama to bind to localhost explicitly
        env["OLLAMA_HOST"] = "127.0.0.1:11434"

        # Safer settings
        env["OLLAMA_FLASH_ATTENTION"] = "1"
        env["OLLAMA_KV_CACHE_TYPE"] = "q8_0"
        env["OLLAMA_KEEP_ALIVE"] = "1h"
        env["OLLAMA_NUM_THREADS"] = str(get_safe_threads())
        env["OLLAMA_NUM_CTX"] = "2048"  # Conservative context size

        # Windows-specific fix: prevent console window
        startupinfo = None
        creationflags = 0
        if platform.system() == "Windows":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            creationflags = subprocess.CREATE_NO_WINDOW

        writelog(f"Ollama threads set to: {env['OLLAMA_NUM_THREADS']}", "info")
        writelog(f"Ollama host: {env['OLLAMA_HOST']}", "info")

        # Start Ollama with explicit binding
        _ollama_process = subprocess.Popen(
            ['ollama', 'serve'],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            startupinfo=startupinfo,
            creationflags=creationflags,
            text=True
        )

        writelog("Waiting for Ollama to start...", "info")

        # More patient startup with progress indicators
        for attempt in range(40):
            time.sleep(0.5)

            # Check if process crashed
            if _ollama_process.poll() is not None:
                stdout, stderr = _ollama_process.communicate()
                writelog(f"Ollama process died with code: {_ollama_process.returncode}", "error")
                if stderr:
                    writelog(f"Stderr: {stderr[:500]}", "error")  # First 500 chars
                if stdout:
                    writelog(f"Stdout: {stdout[:500]}", "debug")
                return False

            # Try to connect
            if is_ollama_running():
                writelog(f"Ollama started successfully after {attempt / 2:.1f}s.", "info")
                return True

            if attempt % 10 == 0:
                writelog(f"Still waiting... ({attempt / 2:.1f}s)", "info")

        writelog("Ollama failed to start within 20 seconds.", "error")
        return False

    except FileNotFoundError:
        writelog("Ollama executable not found. Is it installed and on PATH?", "error")
        return False
    except Exception as e:
        writelog(f"Ollama startup error: {e}", "error")
        return False


def cleanup_ollama() -> None:
    global _ollama_process
    if _ollama_process:
        try:
            _ollama_process.terminate()
            _ollama_process.wait(timeout=5)
        except:
            try:
                _ollama_process.kill()
            except:
                pass
        _ollama_process = None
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


# ─────────────────────────────────────────────────────────
# REVISED: Warm-up logic with better error handling
# ─────────────────────────────────────────────────────────

def warm_up_model_sync(model_name: str, warm_up_num_ctx: int = 512) -> None:
    """Force the model to load by running a minimal inference call."""

    writelog(f"Warming up model '{model_name}' (num_ctx={warm_up_num_ctx})...", "info")

    # First verify Ollama is responding with a simple list
    try:
        models = ollama.list()
        writelog(f"Ollama is responsive. Models: {[m.get('name', '') for m in models.get('models', [])]}", "info")
    except Exception as e:
        raise RuntimeError(f"Ollama not responding: {e}")

    # Use a very minimal prompt
    response = ollama.chat(
        model=model_name,
        messages=[{"role": "user", "content": "hi"}],
        options={
            "num_predict": 2,
            "num_ctx": warm_up_num_ctx,
            "temperature": 0.0,
        },
    )

    content = response.get("message", {}).get("content", "")
    if not content:
        raise RuntimeError("Warmup response was empty")

    writelog(f"Model '{model_name}' warm-up succeeded: '{content[:20]}...'", "info")


def warm_up_model_with_fallback(model_name: str) -> bool:
    """Try multiple warmup strategies, focusing on connectivity."""

    # Strategy 1: Try with very small context
    contexts_to_try = [256, 512, 1024]
    last_error = None

    for ctx in contexts_to_try:
        try:
            writelog(f"Attempting warmup with ctx={ctx}", "info")
            warm_up_model_sync(model_name, warm_up_num_ctx=ctx)
            writelog(f"Warmup successful with ctx={ctx}", "info")
            return True
        except Exception as e:
            error_msg = str(e)
            last_error = error_msg

            # If it's a connection error, retry with next context
            if "connect" in error_msg.lower() or "timeout" in error_msg.lower():
                writelog(f"Connection issue with ctx={ctx}, will retry", "warning")
                # Try to check if Ollama is still running
                if not is_ollama_running():
                    writelog("Ollama stopped responding, restarting...", "error")
                    return False
                time.sleep(2)
                continue

            # For other errors, log and continue
            writelog(f"Warmup with ctx={ctx} failed: {error_msg}", "warning")
            time.sleep(1)

    writelog(f"All warmup strategies failed. Last error: {last_error}", "error")
    return False


async def warm_up_model_with_retries(
        model_name: str,
        retries: int = 2,
        delay_seconds: int = 2,
) -> bool:
    """Async wrapper with retries."""
    loop = asyncio.get_event_loop()

    for attempt in range(1, retries + 1):
        writelog(f"Warmup attempt {attempt}/{retries}...", "info")

        try:
            success = await loop.run_in_executor(
                None,
                warm_up_model_with_fallback,
                model_name
            )
            if success:
                writelog(f"Model '{model_name}' warmed up successfully", "info")
                return True
        except Exception as e:
            writelog(f"Warmup attempt {attempt} failed: {e}", "warning")

            # Check if Ollama is still alive
            if not is_ollama_running():
                writelog("Ollama crashed, restarting...", "error")
                return False

        if attempt < retries:
            writelog(f"Waiting {delay_seconds}s before retry...", "info")
            await asyncio.sleep(delay_seconds)

    writelog(f"Model '{model_name}' failed to warm up after {retries} attempts", "error")
    return False