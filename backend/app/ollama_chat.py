import ollama
from log_config import writelog
from constants import config

def chat_with_model(model_name, messages, tools=None, progress=None):
    """Call the model and return its whole message.

    The reply is read piece by piece, so `progress` can report it live. Ollama
    sends a tool call in one piece, so nothing arrives while it is written.
    """
    try:
        writelog(f"Calling Ollama API with model: {model_name}", "info")
        kwargs = {
            "model": model_name,
            "messages": messages,
            "options": {"num_ctx": config.NUM_CTX},
            "think": config.OLLAMA_THINK,
            "stream": True,
        }
        if tools:
            kwargs["tools"] = tools

        content, thinking, tool_calls = [], [], []
        last = None
        for last in ollama.chat(**kwargs):
            message = last.message
            if message.content:
                content.append(message.content)
            if message.thinking:
                thinking.append(message.thinking)
            if message.tool_calls:
                tool_calls.extend(message.tool_calls)
            if progress and (message.content or message.thinking):
                progress.model_chunk(message.content or "")

        # The last piece carries the exact totals. Durations are in nanoseconds.
        if progress and last:
            progress.model_finished(last.eval_count, (last.eval_duration or 0) / 1e9)
        if thinking:
            writelog(f"Ollama thinking: {''.join(thinking)}", "info")
        return {"role": "assistant", "content": "".join(content), "tool_calls": tool_calls or None}
    except Exception as e:
        writelog(f"Error calling Ollama API: {e}", "error")
        raise
