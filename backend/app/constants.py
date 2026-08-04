import os
from dotenv import load_dotenv
load_dotenv()

class config:
    MODEL_NAME = os.getenv("MODEL_NAME")
    TOMORROW_API_KEY = os.getenv("TOMORROW_API_KEY")
    TOMORROW_BASE_URL = os.getenv("TOMORROW_BASE_URL")
    SEARXNG_BASE_URL = os.getenv("SEARXNG_BASE_URL")
    NEWS_API_KEY = os.getenv("NEWS_API_KEY")
    NEWS_API_BASE_URL = os.getenv("NEWS_API_BASE_URL")
    TTS_VOICE = os.getenv("TTS_VOICE")
    TTS_URL = os.getenv("TTS_URL")
    IS_TTS_FORMATTING = os.getenv("IS_TTS_FORMATTING", "False").lower() == "true"
    NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
    OLLAMA_THINK = os.getenv("OLLAMA_THINK", "false").lower() == "true"
    SEARXNG = os.getenv("SEARXNG_BASE_URL")