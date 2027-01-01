import atexit
from constants import config
from ollama_chat import chat_with_model
from log_config import writelog
from fastapi import FastAPI, HTTPException
import uvicorn
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from ollama_config import is_ollama_running, start_ollama_server, cleanup_ollama, check_model_capability, get_ollama_status
from prompts.prompt import getPrompts
from parser import parse_calls, has_text_tool_call, extract_unsaved_page, claims_unsaved_file, FILE_REQUEST
from response_parser import parse_model_response, split_answer
from request_status import RequestStatus, get_request_status, DECIDING, PREPARING
import re
from tool_executor import execute_calls
from tools.registry import get_ollama_tools
from tools.date_time import time_question_args, time_reply
from session_manager import SessionManager, SessionNotFoundError
from fastapi.responses import JSONResponse, StreamingResponse
import asyncio
import json
from tts import speak_raw, extract_tts,speak
import base64
from pathlib import Path
from fastapi.responses import Response
from contextlib import asynccontextmanager
from tools.file_io import save_artifact, list_artifacts, read_artifact

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    # Validate required environment variables before startup.
    config.validate_required_env_vars()

    if not is_ollama_running():
        writelog("Ollama server is not running. Attempting to start it...", "warning")
        if not start_ollama_server():
            writelog("Failed to start Ollama server. Exiting.", "error")
            raise RuntimeError("Failed to start Ollama server")
        writelog("Ollama server is up and running.", "info")
    else:
        writelog("Ollama server is already running.", "info")

    app.state.is_tool = check_model_capability(MODEL_NAME)
    app.state.ollama_tools = get_ollama_tools() if app.state.is_tool else None
    global system_instruction
    system_instruction = getPrompts("system", is_tool=app.state.is_tool, is_tts_formatting=config.IS_TTS_FORMATTING)
    writelog(f"System instruction loaded. Tool mode: {app.state.is_tool}", "info")

    yield  # app runs here

    # Shutdown
    cleanup_ollama()
    writelog("Application shutdown complete.", "info")

app = FastAPI(lifespan=lifespan)

# Browsers block calls from any other address (CORS).
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Session-Id"]
)

MODEL_NAME = config.MODEL_NAME
system_instruction = None
ollama_tools = None
# Session manager for persistent sessions
manager = SessionManager(Path(config.WORKSPACE_DIR) / "sessions")

def process_native_tool_calls(response):
    """Extract tool calls from native Ollama response"""
    tool_calls = getattr(response, "tool_calls", None)  # response is message dict
    if not tool_calls:
        tool_calls = response.get("tool_calls") if isinstance(response, dict) else None
    return tool_calls or None

def build_tool_message(results, combined_response, user_input):
    if app.state.is_tool:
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


def ensure_news_links(content: str, results: list) -> str:
    """Append missing news URLs to the final content as a deterministic fallback."""
    if not results or not isinstance(content, str):
        return content

    missing = []
    seen_urls = set()
    for result in results:
        if result.get("tool") != "get_news":
            continue
        raw = result.get("raw")
        if not isinstance(raw, list):
            continue
        for article in raw:
            if not isinstance(article, dict):
                continue
            url = article.get("url")
            title = article.get("title") or "No title"
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            if url not in content:
                missing.append((title, url))

    if not missing:
        return content

    sources_block = "\n\nSources:\n" + "\n".join(
        f"- {title}: {url}" for title, url in missing
    )
    return content + sources_block


MAX_ITERATIONS_FALLBACK = "I used the maximum number of tool calls without finishing this request. Please try again or simplify it."

EMPTY_REPLY_CORRECTION = (
    "Your last reply was empty. Continue with the original request: call the next tool you need, "
    "or write the final answer."
)

EMPTY_REPLY_FALLBACK = "The model returned an empty reply, so this request was not completed. Please try again."

MAX_TEXT_CALL_RETRIES = 2

TEXT_CALL_CORRECTION = (
    "Your last reply wrote a tool call as plain text, so nothing was executed and no file was saved. "
    "Make the call again using the tool-calling interface. Do not write the call in your reply."
)

UNSAVED_FILE_CORRECTION = (
    "You said the file was saved, but you did not call file_io, so no file exists. "
    "Call file_io now with the full content."
)

TEXT_CALL_FALLBACK = (
    "I tried to use a tool, but the call was not made correctly, so nothing was executed or saved. "
    "Please try again."
)


def chat_loop(user_input, messages_list, session_id: str | None = None, progress: RequestStatus | None = None):
    progress = progress or RequestStatus(user_input)

    def save_reply(text, tts=None):
        messages_list.append({"role": "assistant", "content": text})
        if session_id:
            manager.append_message(session_id, "assistant", text, tts=tts, stats=progress.stats())

    # persist user message first
    messages_list.append({"role": "user", "content": user_input})
    if session_id:
        manager.append_message(session_id, "user", user_input)

    # The tool already has the exact answer to a plain time question, so reply
    # without the model.
    time_args = time_question_args(user_input)
    if time_args is not None:
        call = {"function": {"name": "get_datetime", "arguments": time_args}}
        progress.tools_started(["get_datetime"])
        results, _ = execute_calls([call], user_input, native=True)
        display, spoken = time_reply(user_input, time_args, results[0]["raw"])
        save_reply(display, tts=spoken)
        return f"<tts>{spoken}</tts>\n\n{display}" if config.IS_TTS_FORMATTING else display

    max_iterations = 5
    iteration = 0
    seen_calls = set()
    last_tool_results = []
    search_retry_count = 0
    text_call_retries = 0
    empty_reply_retried = False
    file_saved = False
    
    while True:
        if iteration > max_iterations:
            writelog(f"Max tool iterations ({max_iterations}) reached, forcing stop", "warning")
            save_reply(MAX_ITERATIONS_FALLBACK)
            return MAX_ITERATIONS_FALLBACK

        # Validate messages_list before sending to the model
        for m in messages_list:
            c = m.get("content")
            if not isinstance(c, str):
                raise ValueError(f"Message content must be string. Got {type(c)} in message: {m}")

        writelog("Calling Ollama API", "info")
        # After the last allowed round, withhold the tools so the model has to answer.
        tools = app.state.ollama_tools if iteration < max_iterations else None
        if iteration == 0:
            label = DECIDING
        elif FILE_REQUEST.search(user_input) and not file_saved:
            label = "Writing your file"  # no live token count: it is a tool call
        else:
            label = PREPARING
        progress.model_started(MODEL_NAME, label)
        response = chat_with_model(MODEL_NAME, messages_list, tools=tools, progress=progress)
        content = response.get("content", "")

        # We must detect tool calls first. If this response contains tool
        # call markers (or native tool_call objects), treat it as an
        # intermediate / planning message and DO NOT extract any <tts>
        # content yet. Extracting <tts> too early causes progress
        # acknowledgements to become the spoken output.
        writelog(f"Model response: {str(content)}...", "info")

        calls = process_native_tool_calls(response) if app.state.is_tool else process_tool_calls(content)

        # If there are tool calls, append the raw assistant content as an
        # intermediate message and loop to execute tools. Do NOT parse
        # or store any <tts> at this stage.
        if calls:
            assistant_message = {"role": "assistant", "content": content}
            if app.state.is_tool:
                # Show the model its own calls. Without them it cannot tell what
                # the tool results answer, and it repeats the same call.
                assistant_message["tool_calls"] = [
                    {"function": {"name": c["function"]["name"], "arguments": dict(c["function"]["arguments"] or {})}}
                    for c in calls
                ]
            # Kept in memory for this request only. The session stores just the
            # user's message and the final answer.
            messages_list.append(assistant_message)

            progress.tools_started([c["function"]["name"] if app.state.is_tool else c["tool"] for c in calls])
            results, combined_response = execute_calls(calls, user_input, native=app.state.is_tool, seen_calls=seen_calls)
            last_tool_results = results
            file_saved = file_saved or any(
                r["tool"] == "file_io" and isinstance(r["raw"], dict) and r["raw"].get("success")
                for r in results
            )

            search_tool_results = [r for r in results if r.get("tool") == "get_websearch"]
            if search_tool_results:
                raw_texts = [str(r.get("raw", "")).lower() for r in search_tool_results]
                empty_search = any(
                    "no results found" in text or
                    "search timed out" in text or
                    "search service unavailable" in text or
                    "no usable content found" in text or
                    "failed to fetch web search results" in text
                    for text in raw_texts
                )
                if empty_search:
                    search_retry_count += 1
                    writelog(f"Web search returned empty/failure results; retry count={search_retry_count}", "warning")
                    if search_retry_count >= 2:
                        fallback = (
                            "I searched the web twice but found nothing that matches your request. "
                            "Try different words, or ask me to answer from what I already know, which may be out of date."
                        )
                        save_reply(fallback)
                        writelog("Stopping repeated web-search loop after empty results", "warning")
                        return fallback
                else:
                    search_retry_count = 0

            tool_message = build_tool_message(results, combined_response, user_input)
            if isinstance(tool_message, list):
                messages_list.extend(tool_message)
            else:
                messages_list.append(tool_message)
            writelog(f"Tool(s) executed, iteration {iteration + 1}", "info")
            iteration += 1
            continue

        # Native mode only: the model sometimes writes the finished page in its
        # reply and claims it was saved. Save it here, because asking again would
        # mean generating the whole page a second time.
        page = extract_unsaved_page(content) if app.state.is_tool and not file_saved else None
        if page:
            saved = save_artifact(kind="export", filename=page["filename"], content=page["html"])
            if saved.get("success"):
                writelog(f"Model wrote a page without calling file_io; saved it as {saved['filename']}", "warning")
                content = f"{page['reply']}\n\nFile saved: `{saved['folder']}/{saved['filename']}`"
                file_saved = True

        # Native mode only: the model sometimes writes a call as text, or says it
        # saved a file without calling file_io. Ask it to make a real call. These
        # messages are not saved to the session.
        correction = None
        if app.state.is_tool:
            if has_text_tool_call(content):
                correction = TEXT_CALL_CORRECTION
            elif not file_saved and claims_unsaved_file(user_input, content):
                correction = UNSAVED_FILE_CORRECTION
        if correction:
            if text_call_retries >= MAX_TEXT_CALL_RETRIES:
                writelog("Model kept claiming tool calls it did not make; giving up", "warning")
                save_reply(TEXT_CALL_FALLBACK)
                return TEXT_CALL_FALLBACK
            text_call_retries += 1
            writelog(f"No real tool call was made; asking for one ({text_call_retries}/{MAX_TEXT_CALL_RETRIES})", "warning")
            messages_list.append({"role": "assistant", "content": content})
            messages_list.append({"role": "user", "content": correction})
            continue

        # No tool calls detected — this is the final model response. Now
        # parse out any <tts> section and store/display appropriately.
        parsed = parse_model_response(content)
        display = parsed.display.strip() if parsed.display else ""
        tts_text = parsed.tts

        if not display and tts_text:
            # Only the spoken part was written, so show that text as well.
            display = tts_text
            content = f"<tts>{tts_text}</tts>\n\n{tts_text}"

        if not display:
            if not empty_reply_retried:
                empty_reply_retried = True
                writelog("Model returned an empty reply; asking once more", "warning")
                messages_list.append({"role": "user", "content": EMPTY_REPLY_CORRECTION})
                continue
            writelog("Model returned an empty reply again; giving up", "warning")
            display = content = EMPTY_REPLY_FALLBACK

        save_reply(display, tts=tts_text)

        writelog("No tool calls detected, returning response", "info")
        content = ensure_news_links(content, last_tool_results)
        writelog(f"Final response prepared: {content[:80]}...", "info")
        return content

async def send_to_tts_async(tts_text: str) -> bytes | None:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, speak_raw, tts_text)

def run_chat(user_input, messages_list, session_id, progress: RequestStatus) -> str:
    """Run chat_loop while listing the request in GET /status."""
    with progress:
        return chat_loop(user_input, messages_list, session_id, progress)

def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"

async def stream_events(task: asyncio.Future, queue: asyncio.Queue, progress: RequestStatus, audio: bool):
    """Forward live events, then the finished answer, its stats and the audio.

    The answer keeps being written and saved if the browser disconnects, because
    chat_loop runs in its own thread.
    """
    while (event := await queue.get()) is not None:
        yield sse(event)

    try:
        content = await task
    except Exception as e:
        writelog(f"Error in chat stream endpoint: {str(e)}", "error")
        yield sse({"type": "error", "message": str(e)})
        return

    # The checks in chat_loop can change the answer after it was streamed.
    answer = split_answer(content, config.IS_TTS_FORMATTING)
    progress.show_final(answer.display)
    await asyncio.sleep(0)  # let the events above reach the queue
    while not queue.empty():
        yield sse(queue.get_nowait())
    yield sse({"type": "summary", "stats": progress.stats()})

    audio_b64 = None
    if answer.tts and audio:
        yield sse({"type": "step", "label": "Preparing the audio"})
        audio_bytes = await send_to_tts_async(answer.tts)
        if audio_bytes:
            audio_b64 = base64.b64encode(audio_bytes).decode()
    yield sse({"type": "done", "audio": audio_b64})

def main():
    """Console-based chat interface"""
    print("Welcome to the AI Workbench!")
    print("Type 'exit' or 'quit' to end the conversation.\n")
    
    # Create a separate message list for console session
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

@app.exception_handler(SessionNotFoundError)
def session_not_found_handler(request, exc):
    """Unknown and invalid session IDs get the same 404 from every endpoint."""
    return JSONResponse(status_code=404, content={"detail": "Session not found"})

# FastAPI endpoints
@app.get("/health")
def health():
    return {"status": "ok"}

class Message(BaseModel):
    content: str
    session_id: str | None = None
    audio: bool = True  # False skips generating speech

class DeleteSessionRequest(BaseModel):
    session_id: str

class ArtifactSaveRequest(BaseModel):
    kind: str | None = None
    filename: str
    content: str
    template: str | None = None

@app.post("/chat")
def chat_endpoint(message: Message):
    """Chat endpoint for API calls"""
    user_input = message.content
    writelog(f"Chat endpoint called with: {user_input}", "info")

    session_id = message.session_id or manager.create_session(system_instruction)
    writelog(f"Using session ID: {session_id}", "info")
    messages_list = manager.get_llm_messages(session_id)
    
    try:
        response = run_chat(user_input, messages_list, session_id, RequestStatus(user_input))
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

@app.post("/research")
def research_endpoint(message: Message):
    """Dummy research endpoint for workflow selection."""
    user_input = message.content
    writelog(f"Research endpoint called with: {user_input}", "info")
    session_id = message.session_id or manager.create_session(system_instruction)
    return {
        "role": "assistant",
        "content": "Research Endpoint invoked",
        "session_id": session_id,
    }

@app.get("/artifacts")
def list_artifacts_endpoint():
    return {"artifacts": list_artifacts()}

@app.get("/artifacts/{artifact_id}")
def read_artifact_endpoint(artifact_id: str):
    artifact = read_artifact(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return {"artifact": artifact}

@app.post("/artifacts/save")
def save_artifact_endpoint(payload: ArtifactSaveRequest):
    saved = save_artifact(
        kind=payload.kind,
        filename=payload.filename,
        content=payload.content,
        template=payload.template,
    )
    return {"artifact": saved}

@app.post("/chat/stream")
async def chat_stream_endpoint(message: Message):
    user_input = message.content
    writelog(f"{message.session_id} :: Chat stream endpoint called with: {user_input}", "info")

    session_id = message.session_id or manager.create_session(system_instruction)
    messages_list = manager.get_llm_messages(session_id)
    writelog("Start of messages_list", "debug")
    for i, msg in enumerate(messages_list):
        writelog(f"Message {i}: {msg}", "debug")
    writelog("End of messages_list", "debug")
    writelog(f"Using session ID: {session_id}", "info")

    loop = asyncio.get_running_loop()
    queue = asyncio.Queue()
    # chat_loop runs in a worker thread, and an asyncio queue may only be used
    # from the event loop's thread.
    progress = RequestStatus(user_input, on_event=lambda e: loop.call_soon_threadsafe(queue.put_nowait, e))
    task = loop.run_in_executor(None, run_chat, user_input, messages_list, session_id, progress)
    task.add_done_callback(lambda _: queue.put_nowait(None))

    return StreamingResponse(
        stream_events(task, queue, progress, message.audio),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Session-Id": session_id,
            "Connection": "keep-alive"
        }
    )

@app.get("/status")
def status():
    """Ollama's state, the request being answered and the last few requests."""
    return {
        "model": MODEL_NAME,
        "context_size": config.NUM_CTX,
        "ollama": get_ollama_status(MODEL_NAME),
        **get_request_status(),
    }

@app.get("/history")
def history(session_id: str):
    """Get conversation history"""
    session = manager.load_session(session_id)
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

@app.post("/sessions/delete")
def delete_session_endpoint(req: DeleteSessionRequest):
    if not manager.delete_session(req.session_id):
        raise SessionNotFoundError(req.session_id)
    return {"success": True, "session_id": req.session_id}

if __name__ == "__main__":
    if not is_ollama_running():
        writelog("Ollama server is not running. Attempting to start it...", "warning")
        if not start_ollama_server():
            writelog("Failed to start Ollama server. Exiting.", "error")
            exit(1)
        writelog("Ollama server is up and running.", "info")
    
    atexit.register(cleanup_ollama)
    uvicorn.run(app, host=config.BACKEND_HOST, port=config.BACKEND_PORT)
    # main()