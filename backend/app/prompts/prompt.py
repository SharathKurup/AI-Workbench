import os
from tools.registry import TOOLS

def generate_tool_prompt():
    lines = [
        "## AVAILABLE TOOLS (Use these tools EVERY TIME needed)",
        "",
    ]
    #     "",
    #     "You MUST respond with tool calls in this exact format:",

    for i, tool in enumerate(TOOLS, 1):
        props = tool.input_schema.get("properties", {})
        params = " ".join(f'{k}="{k.upper()}"' for k in props)

        lines.append(f"TOOL {i}: <call:{tool.name} {params}/>")
        lines.append(f"- Use when: {tool.description}")
        lines.append("")

    lines += [
        "## CRITICAL INSTRUCTIONS",
        "1. When the user asks anything related to the tools above, respond ONLY with the tool call. Do not add any extra text, explanations, or fake data.",
        '2. Tool calls are XML-style tags: <call:TOOL_NAME param="value"/>',
        "3. Include the tool call in your response, then continue with explanation if needed",
        "4. Always use the tool first before trying to answer from memory",
        "5. Do not re-call a tool if the previous tool result already contains enough information to answer the user query.",
        "6. Retry a tool only when the previous attempt failed technically, not because the result was empty or low-quality.",
        "7. If multiple tools needed, include all of them in your response",
        "",
        "## Examples",
    ]

    for tool in TOOLS:
        if tool.example:
            lines.append(f"- {tool.example}")

    return "\n".join(lines)+"\n"


def getPrompts(prompt_name, is_tool=False,is_tts_formatting=False):
    match prompt_name:
        case "system":
            file_name = "system"
        case _:
            file_name = "default"

    script_dir = os.path.dirname(os.path.abspath(__file__))

    with open(os.path.join(script_dir, "goal.txt"), "r", encoding="utf-8") as f:
        goal_prompt = f.read()

    tts_prompt = ""
    if is_tts_formatting:
        with open(os.path.join(script_dir, "tts.txt"), "r", encoding="utf-8") as f:
            tts_prompt = f.read()

    tool_prompt = generate_tool_prompt() if not is_tool else ""

    with open(os.path.join(script_dir, f"{file_name}.txt"), "r", encoding="utf-8") as f:
        prompt = f.read()

    return f"{prompt}\n{tool_prompt}\n{tts_prompt}\n{goal_prompt}"