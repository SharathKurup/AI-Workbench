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
from session import create_session, get_session, get_or_create_session,list_sessions as get_all_sessions
from fastapi.responses import StreamingResponse
import asyncio
import json
from tts import speak_raw, extract_tts,speak
import base64
from fastapi.responses import Response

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
    expose_headers=["X-Session-Id"]
)

MODEL_NAME = config.MODEL_NAME
is_tool = check_model_capability(MODEL_NAME)
system_instruction = getPrompts("system", is_tool=is_tool, is_tts_formatting=config.IS_TTS_FORMATTING)
ollama_tools = get_ollama_tools() if is_tool else None
print(f"System Instruction: {system_instruction}")  # Debug: Print the system instruction at startup

def process_native_tool_calls(response):
    """Extract tool calls from native Ollama response"""
    tool_calls = getattr(response, "tool_calls", None)  # response is message dict
    if not tool_calls:
        tool_calls = response.get("tool_calls") if isinstance(response, dict) else None
    return tool_calls or None

def build_tool_message(results, combined_response, user_input):
    if is_tool:
        # Native tool calling — Ollama expects role: tool with tool_name
        if len(results) > 1:
            # Multiple tools — send separate tool messages
            return [
                {
                    "role": "tool",
                    "tool_name": result["tool"],
                    "content": result["formatted"]
                }
                for result in results
            ]
        else:
            return {
                "role": "tool",
                "tool_name": results[0]["tool"],
                "content": results[0]["formatted"]
            }
    else:
        # XML mode — use system role with instruction
        if len(results) > 1:
            instruction = f"Combine the information into a clear, structured response for: {user_input}"
        else:
            instruction = results[0]["instruction"]
        return {
            "role": "system",
            "content": f"OUTPUT:\n{combined_response}\n\nINSTRUCTION:\n{instruction}"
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
    messages_list.append({"role": "user", "content": user_input})

    max_iterations = 5
    iteration = 0
    
    while True:
        if iteration >= max_iterations:
            writelog(f"Max tool iterations ({max_iterations}) reached, forcing stop", "warning")
            return content

        writelog("Calling Ollama API", "info")
        response = chat_with_model(MODEL_NAME, messages_list, tools=ollama_tools)
        content = response.get("content", "")

        # Append full response object to preserve tool_calls for native mode
        if is_tool:
            messages_list.append(response)  # full message with tool_calls intact
        else:
            messages_list.append({"role": "assistant", "content": content})

        writelog(f"Model response: {str(content)}...", "info")

        calls = process_native_tool_calls(response) if is_tool else process_tool_calls(content)

        if calls:
            results, combined_response = execute_calls(calls, user_input, native=is_tool)
            tool_message = build_tool_message(results, combined_response, user_input)
            if isinstance(tool_message, list):
                messages_list.extend(tool_message)
            else:
                messages_list.append(tool_message)
            writelog(f"Tool(s) executed, iteration {iteration + 1}", "info")
            iteration += 1
            continue

        writelog("No tool calls detected, returning response", "info")
        return content

async def send_to_tts_async(tts_text: str) -> bytes | None:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, speak_raw, tts_text)

async def stream_response(content: str):
    tts_task = None

    if config.IS_TTS_FORMATTING:
        display_content, tts_content = extract_tts(content)
        if not display_content:
            display_content = content
        # Hard fallback strip
        display_content = re.sub(r'\n*<tts>.*?</tts>', '', display_content, flags=re.DOTALL).strip()
        display_content = re.sub(r'\n\*{3,}\s*$', '', display_content).strip()

        if tts_content:
            writelog(f"Firing TTS async: {tts_content[:80]}...", "info")
            tts_task = asyncio.create_task(send_to_tts_async(tts_content))
    else:
        display_content = content

    # Stream display content
    words = display_content.split(" ")
    for i, word in enumerate(words):
        chunk = word if i == len(words) - 1 else word + " "
        data = json.dumps({"token": chunk, "done": False})
        yield f"data: {data}\n\n"
        await asyncio.sleep(0.05)

    # Wait for TTS and embed audio in done event
    audio_b64 = None
    if tts_task:
        audio_bytes = await tts_task
        if audio_bytes:
            audio_b64 = base64.b64encode(audio_bytes).decode()
            writelog("Audio embedded in done event", "info")

    yield f"data: {json.dumps({'token': '', 'done': True, 'audio': audio_b64})}\n\n"

# async def stream_response(content:str):

#     if config.IS_TTS_FORMATTING:
#         display_content, tts_content  = extract_tts(content)
#     else:
#         display_content = content
#         tts_content = None

#     if not display_content:  # safety net if extraction fails
#         display_content = content

#     display_content = re.sub(r'\n*<tts>.*?</tts>', '', display_content, flags=re.DOTALL).strip()
#     display_content = re.sub(r'\n\*{3,}\s*$', '', display_content).strip()


#     words = display_content.split(" ")
#     for i, word in enumerate(words):
#         chunk = word if i == len(words) - 1 else word + " "
#         data = json.dumps({"token": chunk, "done": False})
#         yield f"data: {data}\n\n"
#         await asyncio.sleep(0.05)  # Simulate delay between tokens
#     yield f"data: {json.dumps({'token': '', 'done': True, 'tts': tts_content})}\n\n"

def main():
    """Console-based chat interface"""
    print("Welcome to the AI Workbench!")
    print("Type 'exit' or 'quit' to end the conversation.\n")
    
    # Create a separate message list for console session
    session_id = create_session(system_instruction)
    console_messages = get_or_create_session(session_id, system_instruction)
    writelog(f"Console session started: {session_id}", "info")
    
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
    session_id: str | None = None

@app.post("/chat")
def chat_endpoint(message: Message):
    """Chat endpoint for API calls"""
    user_input = message.content
    writelog(f"Chat endpoint called with: {user_input}", "info")

    session_id = message.session_id or create_session(system_instruction)
    writelog(f"Using session ID: {session_id}", "info")
    messages_list = get_or_create_session(session_id, system_instruction)
    
    try:
        response = chat_loop(user_input, messages_list)
        return {
            "role": "assistant",
            "content": response,
            "session_id": session_id
        }
    except Exception as e:
        writelog(f"Error in chat endpoint: {str(e)}", "error")
        return {
            "role": "assistant",
            "content": f"Error: {str(e)}",
            "session_id": session_id
        }

@app.post("/chat/stream")
async def chat_stream_endpoint(message: Message):
    user_input = message.content
    writelog(f"{message.session_id} :: Chat stream endpoint called with: {user_input}", "info")

    session_id = message.session_id or create_session(system_instruction)
    messages_list = get_or_create_session(session_id, system_instruction)
    writelog(f"Using session ID: {session_id}", "info")

    loop = asyncio.get_event_loop()

    try:
        content = await loop.run_in_executor(None, chat_loop, user_input, messages_list)

        return StreamingResponse(
            stream_response(content), 
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Session-Id": session_id,
                "Connection": "keep-alive"
            }
        )
    except Exception as e:
        writelog(f"Error in chat stream endpoint: {str(e)}", "error")
        error_data = json.dumps({"token": f"Error: {str(e)}", "done": True})
        return StreamingResponse(
            (f"data: {error_data}\n\n" for _ in range(1)), 
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Session-Id": session_id,
                "Connection": "keep-alive"
            }
        )

@app.get("/history")
def history(session_id: str):
    """Get conversation history"""
    messages_list = get_session(session_id)
    if not messages_list:
        return {"error": "Session not found"}
    return {"history": messages_list, "session_id": session_id}

@app.post("/tts")
def tts_endpoint(message: Message):
    """Text-to-Speech endpoint"""
    content = message.content
    writelog(f"TTS endpoint called with content length: {len(content)}", "info")
    audio_bytes = speak(content)
    if audio_bytes:
        return Response(content=audio_bytes, media_type="audio/wav")
    else:
        return Response(content="TTS generation failed", media_type="text/plain")

@app.get("/sessions")
def sessions_endpoint():
    return {"sessions": get_all_sessions()}

if __name__ == "__main__":
    if not is_ollama_running():
        writelog("Ollama server is not running. Attempting to start it...", "warning")
        if not start_ollama_server():
            writelog("Failed to start Ollama server. Exiting.", "error")
            exit(1)
        writelog("Ollama server is up and running.", "info")
    
    atexit.register(cleanup_ollama)
    main()