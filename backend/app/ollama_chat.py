import ollama
from log_config import writelog
from constants import config

def chat_with_model(model_name, messages, tools=None):
    try:
        writelog(f"Calling Ollama API with model: {model_name}", "info")
        kwargs = {
            "model": model_name,
            "messages": messages,
            "options": {"num_ctx": config.NUM_CTX},
            "think": config.OLLAMA_THINK,
        }
        if tools:
            kwargs["tools"] = tools
        response = ollama.chat(**kwargs)
        return response["message"]
    except Exception as e:
        writelog(f"Error calling Ollama API: {e}", "error")
        raise