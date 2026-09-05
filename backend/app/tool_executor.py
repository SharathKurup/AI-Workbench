import asyncio
import concurrent.futures
import json
import re
from log_config import writelog
from tools.registry import TOOL_REGISTRY


def _normalize_tool_arg_value(value):
    """Normalize tool arguments so semantically similar queries collapse together."""
    if isinstance(value, str):
        normalized = value.lower()
        normalized = re.sub(r"[^a-z0-9\s]", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        common_stopwords = {
            "the", "a", "an", "and", "or", "of", "to", "for", "with", "in",
            "on", "at", "by", "from", "about", "all", "districts", "maharashtra",
            "famous", "tourist", "places", "spots", "list", "show", "create",
            "dashboard", "html", "file", "query"
        }
        tokens = [token for token in normalized.split() if token not in common_stopwords]
        return " ".join(tokens)
    if isinstance(value, (list, tuple)):
        return tuple(_normalize_tool_arg_value(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((str(key), _normalize_tool_arg_value(val)) for key, val in value.items()))
    return json.dumps(value, sort_keys=True, default=str)


def _tool_call_key(call):
    args = call.get("args") or {}
    normalized = tuple(sorted((str(key), _normalize_tool_arg_value(value)) for key, value in args.items()))
    return (call["tool"], normalized)


def _normalize_calls(calls, native=False):
    """Normalize tool calls from different formats to a common structure.
    
    Args:
        calls: List of tool calls in either XML or native Ollama format
        native: If True, expect Ollama format with function.name/function.arguments
               If False, expect XML format with tool/args keys
    
    Returns:
        List of normalized calls in {"tool": name, "args": arguments} format
    """
    if native:
        normalized = [
            {"tool": call["function"]["name"], "args": call["function"]["arguments"]}
            for call in calls
        ]
    else:
        normalized = calls

    seen = set()
    deduped = []
    for call in normalized:
        key = _tool_call_key(call)
        if key in seen:
            writelog(f"Duplicate tool call skipped: {call['tool']} {call['args']}", "info")
            continue
        seen.add(key)
        deduped.append(call)
    return deduped  # Already in normalized format

def execute_calls(calls, user_input="", native=False, seen_calls=None):
    """Unified entry point for both XML and native tool calls."""
    normalized = _normalize_calls(calls, native=native)
    return _execute_normalized_calls(normalized, user_input, seen_calls=seen_calls)

def _execute_normalized_calls(normalized_calls, user_input="", seen_calls=None):
    """Execute normalized tool calls and format results.
    
    Args:
        normalized_calls: List of calls in {"tool": name, "args": arguments} format
        user_input: Original user input for context
        seen_calls: A set of already-executed call keys to avoid duplicate tool calls
    
    Returns:
        Tuple of (results list, combined response string)
    """
    results = []
    tool_outputs = []
    seen_calls = seen_calls if seen_calls is not None else set()

    for call in normalized_calls:
        tag_name = call["tool"]
        attrs = call.get("args") or {}
        seen_key = (tag_name, tuple(sorted((str(key), _normalize_tool_arg_value(value)) for key, value in attrs.items())))

        if seen_key in seen_calls:
            formatted_result = str("Already fetched — reuse the existing result above instead of calling again.")
            _, tool_obj = TOOL_REGISTRY.get(tag_name, (None, None))
            instruction = tool_obj.get_instruction(user_input) if tool_obj else "Summarize the data in a human friendly way."
            writelog(f"Skipping duplicate tool call for '{tag_name}': {attrs}", "info")
            results.append({
                "tool": tag_name,
                "raw": formatted_result,
                "formatted": formatted_result,
                "instruction": instruction
            })
            tool_outputs.append(f"Tool: {tag_name}\nOUTPUT:\n{formatted_result}")
            continue

        seen_calls.add(seen_key)

        try:
            result = handle_tool_call(tag_name, attrs)
            writelog(f"Tool '{tag_name}' executed successfully: {result}", "info")
        except Exception as e:
            result = f"Error executing {tag_name}: {str(e)}"
            writelog(f"Tool error: {result}", "error")

        _, tool_obj = TOOL_REGISTRY.get(tag_name, (None, None))
        formatted_result = tool_obj.get_formatted_output(result) if tool_obj else str(result)
        instruction = tool_obj.get_instruction(user_input) if tool_obj else "Summarize the data in a human friendly way."
        writelog(f"Instruction for '{tag_name}': {instruction}", "info")
        
        results.append({
            "tool": tag_name,
            "raw": result,
            "formatted": formatted_result,
            "instruction": instruction
        })

        tool_outputs.append(f"Tool: {tag_name}\nOUTPUT:\n{formatted_result}")

    combined_response = "\n---\n".join(tool_outputs)
    return results, combined_response

def handle_tool_call(tag_name, attrs):
    """Handle a single tool call - supports async tools"""
    if tag_name not in TOOL_REGISTRY:
        raise ValueError(f"Unknown tool: {tag_name}. Available: {list(TOOL_REGISTRY.keys())}")

    func, _ = TOOL_REGISTRY[tag_name]

    try:
        return asyncio.run(func(attrs))
    except RuntimeError as e:
        if "asyncio.run() cannot be called from a running event loop" in str(e):
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(asyncio.run, func(attrs))
                return future.result()
        raise