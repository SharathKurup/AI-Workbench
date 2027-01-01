import json
import os
from dotenv import load_dotenv
load_dotenv()

def _list(value: str) -> list[str]:
    """Split a comma-separated value. Browsers send origins without a final slash."""
    return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]

def _json(value: str):
    """Parse JSON. Returns None if it is not valid, which is reported at startup."""
    try:
        return json.loads(value)
    except ValueError:
        return None

class config:
    # Where this server runs, who may call it and where it keeps its data.
    # `or` also covers a property that is present but blank.
    BACKEND_HOST = os.getenv("BACKEND_HOST") or "127.0.0.1"
    BACKEND_PORT = int(os.getenv("BACKEND_PORT") or "8000")
    FRONTEND_ORIGINS = _list(os.getenv("FRONTEND_ORIGINS") or "http://localhost:3000,http://127.0.0.1:3000")
    WORKSPACE_DIR = os.getenv("WORKSPACE_DIR") or "workspace"

    # The model and the service it runs on. The LLM_* settings below LLM_PROVIDER
    # apply only to "openai_compatible", and the OLLAMA_* settings only to "ollama".
    MODEL_NAME = os.getenv("MODEL_NAME")
    LLM_PROVIDER = (os.getenv("LLM_PROVIDER") or "ollama").strip().lower()
    LLM_BASE_URL = os.getenv("LLM_BASE_URL")
    LLM_API_KEY = os.getenv("LLM_API_KEY")
    LLM_SUPPORTS_TOOLS = (os.getenv("LLM_SUPPORTS_TOOLS") or "true").lower() == "true"
    LLM_EXTRA_BODY = _json(os.getenv("LLM_EXTRA_BODY") or "{}")
    NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX") or "8192")
    # A small Ollama model that writes chat titles. Blank keeps the first message.
    TITLE_MODEL = (os.getenv("TITLE_MODEL") or "").strip()
    OLLAMA_THINK = os.getenv("OLLAMA_THINK", "false").lower() == "true"

    # The route tool. Without an address, the model is not told about it.
    OSRM_BASE_URL = (os.getenv("OSRM_BASE_URL") or "").strip().rstrip("/")
    # Servers with motorcycle rules (see routing/). Without them, motorcycles use the car rules.
    OSRM_BIKE_URL = (os.getenv("OSRM_BIKE_URL") or "").strip().rstrip("/")
    OSRM_SCENIC_URL = (os.getenv("OSRM_SCENIC_URL") or "").strip().rstrip("/")
    BIKE_SPEED_KMH = float(os.getenv("BIKE_SPEED_KMH") or "55")
    CAR_SPEED_KMH = float(os.getenv("CAR_SPEED_KMH") or "65")

    # The background of the route map. Without the file, only the route line is shown.
    MAP_FILE = os.getenv("MAP_FILE") or "../maps/data/india.pmtiles"

    TOMORROW_API_KEY = os.getenv("TOMORROW_API_KEY")
    TOMORROW_BASE_URL = os.getenv("TOMORROW_BASE_URL")
    SEARXNG_BASE_URL = os.getenv("SEARXNG_BASE_URL")
    NEWS_API_KEY = os.getenv("NEWS_API_KEY")
    NEWS_API_BASE_URL = os.getenv("NEWS_API_BASE_URL")
    TTS_VOICE = os.getenv("TTS_VOICE")
    TTS_URL = os.getenv("TTS_URL")
    IS_TTS_FORMATTING = os.getenv("IS_TTS_FORMATTING", "False").lower() == "true"
    SEARXNG = os.getenv("SEARXNG_BASE_URL")

    @staticmethod
    def validate_required_env_vars() -> None:
        required = [
            "MODEL_NAME",
            "TTS_URL",
            "TTS_VOICE",
            "TOMORROW_API_KEY",
            "TOMORROW_BASE_URL",
            "SEARXNG_BASE_URL",
            "NEWS_API_KEY",
            "NEWS_API_BASE_URL",
        ]
        missing = [var for var in required if getattr(config, var) is None]
        if missing:
            raise EnvironmentError(
                f"Missing required environment variables: {', '.join(missing)}. "
                "Please set them before starting the application."
            )