import atexit
from constants import config
from ollama_chat import chat_with_model
from log_config import writelog
from fastapi import FastAPI
import uvicorn
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from ollama_config import (
    is_ollama_running,
    start_ollama_server,
    cleanup_ollama,
    check_model_capability,
    warm_up_model_with_retries,
)
from app_state import readiness, ReadyState
from prompts.prompt import getPrompts
from parser import parse_calls
from response_parser import parse_model_response
import re
from tool_executor import execute_calls
from tools.registry import get_ollama_tools
from session_manager import SessionManager
from fastapi.responses import StreamingResponse
import asyncio
import json
from tts import speak_raw, extract_tts, speak
import base64
from fastapi.responses import Response
from contextlib import asynccontextmanager

MODEL_NAME = config.MODEL_NAME


async def initialize_backend():
    """Runs once at startup, in the background."""
    global is_tool, system_instruction, ollama_tools

    try:
        # 1. Ollama daemon
        writelog("Step 1: Starting Ollama server...", "info")
        if not is_ollama_running():
            writelog("Ollama server is not running. Attempting to start it...", "warning")
            if not start_ollama_server():
                raise RuntimeError("Failed to start Ollama server.")
            writelog("Ollama server is up and running.", "info")
        else:
            writelog("Ollama server is already running.", "info")
        readiness.ollama_running = True
        readiness.state = ReadyState.WARMING_UP

        # 2. Model warm-up
        # writelog(f"Step 2: Warming up model '{MODEL_NAME}'...", "info")
        # warmup_success = await warm_up_model_with_retries(
        #     MODEL_NAME,
        #     retries=3,
        #     delay_seconds=3
        # )
        #
        # if warmup_success:
        #     writelog("Model warmup completed successfully.", "info")
        #     readiness.model_loaded = True
        #     readiness.state = ReadyState.READY
        # else:
        #     # Model failed to warm up, but we can still run in degraded mode
        #     # The model might still work on first user request (lazy loading)
        #     writelog("Model warmup failed. Running in degraded mode - first request may be slow.", "warning")
        #     readiness.model_loaded = False
        #     readiness.state = ReadyState.DEGRADED
        #     readiness.error = "Model warmup failed but server is running in degraded mode"

        # 3. Resolve capability + build system prompt + tool list
        writelog("Step 3: Configuring model capabilities...", "info")
        is_tool = check_model_capability(MODEL_NAME)
        system_instruction = getPrompts("system", is_tool=is_tool, is_tts_formatting=config.IS_TTS_FORMATTING)
        ollama_tools = get_ollama_tools() if is_tool else None

        if readiness.state == ReadyState.READY:
            writelog("Backend fully ready.", "info")
        else:
            writelog("Backend running in degraded mode.", "warning")

    except Exception as e:
        readiness.error = str(e)
        readiness.state = ReadyState.FAILED
        writelog(f"Backend initialization failed: {e}", "error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(initialize_backend())
    yield
    cleanup_ollama()
    writelog("Application shutdown complete.", "info")


app = FastAPI(lifespan=lifespan)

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

# Placeholders until initialize_backend() completes
is_tool = False
system_instruction = ""
ollama_tools = None
manager = SessionManager()

def process_native_tool_calls(response):
    """Extract tool calls from native Ollama response"""
    tool_calls = getattr(response, "tool_calls", None)
    if not tool_calls:
        tool_calls = response.get("tool_calls") if isinstance(response, dict) else None
    return tool_calls or None

def build_tool_message(results, combined_response, user_input):
    if is_tool:
        if len(results) > 1:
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

def chat_loop(user_input, messages_list, session_id: str | None = None):
    messages_list.append({"role": "user", "content": user_input})
    if session_id:
        manager.append_message(session_id, "user", user_input)

    max_iterations = 5
    iteration = 0
    content = ""

    while True:
        if iteration >= max_iterations:
            writelog(f"Max tool iterations ({max_iterations}) reached, forcing stop", "warning")
            return content

        for m in messages_list:
            c = m.get("content")
            if not isinstance(c, str):
                raise ValueError(f"Message content must be string. Got {type(c)} in message: {m}")

        writelog("Calling Ollama API", "info")
        response = chat_with_model(MODEL_NAME, messages_list, tools=ollama_tools)
        content = response.get("content", "")

        parsed = parse_model_response(content)
        display = parsed.display.strip() if parsed.display else ""
        tts_text = parsed.tts

        messages_list.append({"role": "assistant", "content": display})
        if session_id:
            manager.append_message(session_id, "assistant", display, tts=tts_text)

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
        display_content = re.sub(r'\n*<tts>.*?</tts>', '', display_content, flags=re.DOTALL).strip()
        display_content = re.sub(r'\n\*{3,}\s*$', '', display_content).strip()

        if tts_content:
            writelog(f"Firing TTS async: {tts_content[:80]}...", "info")
            tts_task = asyncio.create_task(send_to_tts_async(tts_content))
    else:
        display_content = content

    words = display_content.split(" ")
    for i, word in enumerate(words):
        chunk = word if i == len(words) - 1 else word + " "
        data = json.dumps({"token": chunk, "done": False})
        yield f"data: {data}\n\n"
        await asyncio.sleep(0.05)

    audio_b64 = None
    if tts_task:
        audio_bytes = await tts_task
        if audio_bytes:
            audio_b64 = base64.b64encode(audio_bytes).decode()
            writelog("Audio embedded in done event", "info")

    yield f"data: {json.dumps({'token': '', 'done': True, 'audio': audio_b64})}\n\n"

def main():
    """Console-based chat interface"""
    print("Welcome to the AI Workbench!")
    print("Type 'exit' or 'quit' to end the conversation.\n")

    session_id = manager.create_session(system_instruction)
    console_messages = manager.get_llm_messages(session_id)
    writelog(f"Console session started: {session_id}", "info")

    while True:
        user_input = input("\nYou: ").strip()
        if user_input.lower() in ['exit', 'quit']:
            print("Goodbye!")
            break

        if not user_input:
            continue

        try:
            response = chat_loop(user_input, console_messages, session_id)
            print(f"\nAssistant: {response}")
        except Exception as e:
            writelog(f"Error in chat loop: {str(e)}", "error")
            print(f"Error: {str(e)}")

# FastAPI endpoints
@app.get("/health")
def health():
    """Lightweight liveness check — confirms the FastAPI process itself
    is up and responding. Does NOT confirm Ollama/model readiness; use
    /ready for that.
    """
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness check with detailed state."""
    state_dict = readiness.to_dict()
    # Add a user-friendly message
    if state_dict["state"] == ReadyState.STARTING:
        state_dict["message"] = "Backend is starting up..."
    elif state_dict["state"] == ReadyState.WARMING_UP:
        state_dict["message"] = f"Warming up model '{MODEL_NAME}'..."
    elif state_dict["state"] == ReadyState.READY:
        state_dict["message"] = "Backend is fully ready"
    elif state_dict["state"] == ReadyState.DEGRADED:
        state_dict["message"] = "Backend running in degraded mode - model may load on first request"
    elif state_dict["state"] == ReadyState.FAILED:
        state_dict["message"] = f"Backend failed: {state_dict.get('error', 'Unknown error')}"
    
    return state_dict


class Message(BaseModel):
    content: str
    session_id: str | None = None

@app.post("/chat")
def chat_endpoint(message: Message):
    """Chat endpoint for API calls"""
    user_input = message.content
    writelog(f"Chat endpoint called with: {user_input}", "info")

    session_id = message.session_id or manager.create_session(system_instruction)
    writelog(f"Using session ID: {session_id}", "info")
    messages_list = manager.get_llm_messages(session_id)

    try:
        response = chat_loop(user_input, messages_list, session_id)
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

    session_id = message.session_id or manager.create_session(system_instruction)
    messages_list = manager.get_llm_messages(session_id)
    print("Start of messages_list:")
    for i, msg in enumerate(messages_list):
        writelog(f"Message {i}: {msg}", "info")
    print("End of messages_list")
    writelog(f"Using session ID: {session_id}", "info")

    loop = asyncio.get_event_loop()

    try:
        content = await loop.run_in_executor(None, chat_loop, user_input, messages_list, session_id)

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
    try:
        session = manager.load_session(session_id)
    except Exception:
        return {"error": "Session not found"}
    return {"history": session.get("messages", []), "session_id": session_id}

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
    return {"sessions": manager.list_sessions()}

if __name__ == "__main__":
    atexit.register(cleanup_ollama)
    # uvicorn.run(app, host="0.0.0.0", port=8000)
    main()