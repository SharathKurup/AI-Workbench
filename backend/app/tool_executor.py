import asyncio
import concurrent.futures
import json
from log_config import writelog
from tools.registry import TOOL_REGISTRY

LOG_CHARS = 3000  # a route holds hundreds of map points

def _comparable(value):
    """Ignore upper/lower case and extra spaces, so "Pune" and " pune" are the same."""
    return " ".join(value.split()).casefold() if isinstance(value, str) else value


def _call_key(call):
    """Identify a call, to notice when the model repeats it.

    Only calls that ask for the same thing may match. Words must not be dropped
    to catch rephrased searches: different searches would then look the same.
    """
    arguments = call.arguments
    if call.name != "file_io":  # for a file, every character matters
        arguments = {name: _comparable(value) for name, value in arguments.items()}
    return (call.name, json.dumps(arguments, sort_keys=True, default=str))


def _failed(result) -> bool:
    return isinstance(result, dict) and result.get("success") is False


def execute_calls(calls, user_input="", seen_calls=None):
    """Run tool calls and format the results.

    Every call gets exactly one result, in the same order, even if it is a
    repeat or cannot be run. OpenAI-style services reject a conversation in
    which a call has no result.

    Args:
        calls: List of ToolCall
        user_input: Original user input for context
        seen_calls: A set of already-executed call keys to avoid duplicate tool calls
    
    Returns:
        Tuple of (results list, combined response string)
    """
    results = []
    tool_outputs = []
    seen_calls = seen_calls if seen_calls is not None else set()

    for call in calls:
        tag_name = call.name
        attrs = call.arguments
        seen_key = _call_key(call)

        if seen_key in seen_calls:
            formatted_result = str("Already fetched — reuse the existing result above instead of calling again.")
            _, tool_obj = TOOL_REGISTRY.get(tag_name, (None, None))
            instruction = tool_obj.get_instruction(user_input) if tool_obj else "Summarize the data in a human friendly way."
            writelog(f"Skipping duplicate tool call for '{tag_name}': {attrs}", "info")
            results.append({
                "id": call.id,
                "tool": tag_name,
                "raw": formatted_result,
                "formatted": formatted_result,
                "instruction": instruction
            })
            tool_outputs.append(f"Tool: {tag_name}\nOUTPUT:\n{formatted_result}")
            continue

        try:
            if call.error:
                raise ValueError(call.error)
            result = handle_tool_call(tag_name, attrs)
            if not _failed(result):  # a failed call may be tried again
                seen_calls.add(seen_key)
            writelog(f"Tool '{tag_name}' executed successfully: {str(result)[:LOG_CHARS]}", "info")
        except Exception as e:
            result = f"Error executing {tag_name}: {str(e)}"
            writelog(f"Tool error: {result}", "error")

        _, tool_obj = TOOL_REGISTRY.get(tag_name, (None, None))
        formatted_result = tool_obj.get_formatted_output(result) if tool_obj else str(result)
        instruction = tool_obj.get_instruction(user_input) if tool_obj else "Summarize the data in a human friendly way."
        writelog(f"Instruction for '{tag_name}': {instruction}", "info")
        
        results.append({
            "id": call.id,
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