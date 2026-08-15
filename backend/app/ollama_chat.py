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
        message = response.get("message", {})
        thinking = None
        if isinstance(message, dict):
            thinking = message.pop("thinking", None)
        elif hasattr(message, "get"):
            thinking = message.get("thinking")
            if thinking is not None:
                try:
                    message.pop("thinking", None)
                except Exception:
                    pass
        if thinking is not None:
            writelog(f"Ollama thinking: {thinking}", "info")
        return message
    except Exception as e:
        writelog(f"Error calling Ollama API: {e}", "error")
        raise