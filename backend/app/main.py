import atexit
from constants import config
from ollama_chat import chat_with_model
from log_config import writelog
from fastapi import FastAPI
import uvicorn
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from ollama_config import is_ollama_running, start_ollama_server, cleanup_ollama, check_model_capability
from prompts.prompt import getPrompts
from parser import parse_calls
import re
from tool_executor import execute_calls
from tools.registry import get_ollama_tools

# import weather
from tools import weather  # Ensure this is imported after config is loaded

app = FastAPI()

# 1. Define who is allowed to talk to your API
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MODEL_NAME = config.MODEL_NAME
is_tool = check_model_capability(MODEL_NAME)
system_instruction = getPrompts("system", is_tool=is_tool)
ollama_tools = get_ollama_tools() if is_tool else None
print(system_instruction)  # Log system instruction at startup for debugging
# Global message history (for FastAPI sessions)
messages = [{"role": "system", "content": system_instruction}]

def process_native_tool_calls(response):
    """Extract tool calls from native Ollama response"""
    tool_calls = getattr(response, "tool_calls", None)  # response is message dict
    if not tool_calls:
        tool_calls = response.get("tool_calls") if isinstance(response, dict) else None
    return tool_calls or None

def build_tool_message(results, combined_response, user_input):
    if len(results) > 1:
        instruction = f"Combine the information into a clear, structured response in a very understandable and human friendly way for the query: {user_input}"
    else:
        result = results[0]
        instruction = result["instruction"]  # comes from tool_executor now
    writelog(f"Building tool message with instruction: {instruction}", "info")
    return {
        'role': 'system',
        'content': f"OUTPUT:\n{combined_response}\n\nINSTRUCTION:\n{instruction}"
    }


def process_tool_calls(content):
    """Extract and parse tool calls from content"""
    xml_match = re.findall(r'<call:[^>]+/>', content)
    if xml_match:
        xml_string = "".join(xml_match)
        writelog(f"Found {len(xml_match)} tool call(s): {xml_string}", "info")
        return parse_calls(xml_string)
    return None


def chat_loop(user_input, messages_list):
    """
    Execute a chat loop with tool handling.
    Handles chain-of-thought: if model calls tools, execute them and loop again.
    
    Args:
        user_input: The user's input message
        messages_list: The conversation history
        
    Returns:
        The final assistant response content
    """
    messages_list.append({"role": "user", "content": user_input})

    while True:
        writelog("Calling Ollama API", "info")
        response = chat_with_model(MODEL_NAME, messages_list, tools=ollama_tools)
        content = response.get("content", "")

        messages_list.append({"role": "assistant", "content": content})
        # writelog(f"Model response: {str(content)[:100]}...", "info")
        writelog(f"Model response: {str(content)}...", "info")

        calls = process_native_tool_calls(response) if is_tool else process_tool_calls(content)

        if calls:
            results, combined_response = execute_calls(calls, user_input, native=is_tool)
            tool_message = build_tool_message(results, combined_response, user_input)
            messages_list.append(tool_message)
            writelog("Tool(s) executed, continuing loop", "info")
            continue

        writelog("No tool calls detected, returning response", "info")
        return content



def main():
    """Console-based chat interface"""
    print("Welcome to the AI Workbench!")
    print("Type 'exit' or 'quit' to end the conversation.\n")
    
    # Create a separate message list for console session
    console_messages = [{"role": "system", "content": system_instruction}]
    
    while True:
        user_input = input("\nYou: ").strip()
        if user_input.lower() in ['exit', 'quit']:
            print("Goodbye!")
            break
        
        if not user_input:
            continue
        
        try:
            response = chat_loop(user_input, console_messages)
            print(f"\nAssistant: {response}")
        except Exception as e:
            writelog(f"Error in chat loop: {str(e)}", "error")
            print(f"Error: {str(e)}")


# FastAPI endpoints
@app.get("/health")
def health():
    return {"status": "ok"}


class Message(BaseModel):
    content: str


@app.post("/chat")
def chat_endpoint(message: Message):
    """Chat endpoint for API calls"""
    user_input = message.content
    writelog(f"Chat endpoint called with: {user_input}", "info")
    
    try:
        response = chat_loop(user_input, messages)
        return {
            "role": "assistant",
            "content": response
        }
    except Exception as e:
        writelog(f"Error in chat endpoint: {str(e)}", "error")
        return {
            "role": "assistant",
            "content": f"Error: {str(e)}"
        }


@app.get("/history")
def history():
    """Get conversation history"""
    return {"history": messages}


if __name__ == "__main__":
    if not is_ollama_running():
        writelog("Ollama server is not running. Attempting to start it...", "warning")
        if not start_ollama_server():
            writelog("Failed to start Ollama server. Exiting.", "error")
            exit(1)
        writelog("Ollama server is up and running.", "info")
    
    atexit.register(cleanup_ollama)
    main()