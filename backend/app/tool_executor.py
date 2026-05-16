import asyncio
import concurrent.futures
from log_config import writelog
from tools.registry import TOOL_REGISTRY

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
        return [
            {"tool": call["function"]["name"], "args": call["function"]["arguments"]}
            for call in calls
        ]
    return calls  # Already in normalized format

def execute_calls(calls, user_input="", native=False):
    """Unified entry point for both XML and native tool calls."""
    normalized = _normalize_calls(calls, native=native)
    return _execute_normalized_calls(normalized, user_input)

def _execute_normalized_calls(normalized_calls, user_input=""):
    """Execute normalized tool calls and format results.
    
    Args:
        normalized_calls: List of calls in {"tool": name, "args": arguments} format
        user_input: Original user input for context
    
    Returns:
        Tuple of (results list, combined response string)
    """
    results = []
    tool_outputs = []

    for call in normalized_calls:
        tag_name = call["tool"]
        attrs = call["args"]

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