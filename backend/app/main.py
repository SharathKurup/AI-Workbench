from constants import config
from providers import get_provider, ToolCall
from log_config import writelog
from fastapi import FastAPI, HTTPException
import uvicorn
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from prompts.prompt import getPrompts
from parser import parse_calls, has_text_tool_call, extract_unsaved_page, claims_unsaved_file, FILE_REQUEST
from response_parser import parse_model_response, split_answer
from request_status import RequestStatus, get_request_status, DECIDING, PREPARING
import re
from tool_executor import execute_calls
from tools.registry import get_tool_schemas, TOOL_REGISTRY
from tools.date_time import time_question_args, time_reply
from titles import write_title
from spoken import write_spoken
from map_files import router as map_router
from route_check import asks_for_scenic, guesses_route, ROUTE_CORRECTION, ROUTE_WARNING
from session_manager import SessionManager, SessionNotFoundError
from fastapi.responses import JSONResponse, StreamingResponse
import asyncio
import json
from tts import speak_raw, extract_tts,speak
import base64
from pathlib import Path
from fastapi.responses import Response
from contextlib import asynccontextmanager
from tools.file_io import save_artifact, list_artifacts, read_artifact, delete_artifact

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    # Validate required environment variables before startup.
    config.validate_required_env_vars()

    provider.start()
    if not config.OSRM_BASE_URL:
        writelog("The route tool is off, because OSRM_BASE_URL is not set in .env.", "info")
    app.state.is_tool = provider.supports_tools()
    app.state.tool_schemas = get_tool_schemas() if app.state.is_tool else None
    global system_instruction
    system_instruction = getPrompts("system", is_tool=app.state.is_tool)
    writelog(f"System instruction loaded. Tool mode: {app.state.is_tool}", "info")

    yield  # app runs here

    # Shutdown
    provider.stop()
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

app.include_router(map_router)

MODEL_NAME = config.MODEL_NAME
provider = get_provider()
system_instruction = None
# Session manager for persistent sessions
manager = SessionManager(Path(config.WORKSPACE_DIR) / "sessions")

def build_tool_messages(results, combined_response, user_input) -> list:
    if app.state.is_tool:
        # Native tool calling: one message per call, linked by ID
        return [
            {
                "role": "tool",
                "tool_call_id": result["id"],
                "tool_name": result["tool"],
                "content": result["formatted"]
            }
            for result in results
        ]
    else:
        # XML mode — use system role with instruction
        if len(results) > 1:
            instruction = f"Combine the information into a clear, structured response for: {user_input}"
        else:
            instruction = results[0]["instruction"]
        return [{
            "role": "system",
            "content": f"OUTPUT:\n{combined_response}\n\nINSTRUCTION:\n{instruction}"
        }]

def process_tool_calls(content):
    """Read the tool calls a model without tool support writes in its reply."""
    xml_match = re.findall(r'<call:[^>]+/>', content)
    if xml_match:
        xml_string = "".join(xml_match)
        writelog(f"Found {len(xml_match)} tool call(s): {xml_string}", "info")
        return [ToolCall(name=call["tool"], arguments=call["args"]) for call in parse_calls(xml_string)]
    return []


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
            manager.append_message(session_id, "assistant", text, tts=tts, stats=progress.stats(),
                                   routes=progress.routes)

    # persist user message first
    messages_list.append({"role": "user", "content": user_input})
    if session_id:
        manager.append_message(session_id, "user", user_input)

    # The tool already has the exact answer to a plain time question, so reply
    # without the model.
    time_args = time_question_args(user_input)
    if time_args is not None:
        call = ToolCall("get_datetime", time_args)
        progress.tools_started(["get_datetime"])
        results, _ = execute_calls([call], user_input)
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
    route_found = False
    route_retried = False
    earlier_messages = list(messages_list)  # up to and including this question
    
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

        # After the last allowed round, withhold the tools so the model has to answer.
        tools = app.state.tool_schemas if iteration < max_iterations else None
        if iteration == 0:
            label = DECIDING
        elif FILE_REQUEST.search(user_input) and not file_saved:
            label = "Writing your file"  # no live token count: it is a tool call
        else:
            label = PREPARING
        progress.model_started(MODEL_NAME, label)
        reply = provider.chat(messages_list, tools=tools, progress=progress)
        content = reply.content

        writelog(f"Model response: {str(content)}...", "info")

        calls = reply.tool_calls if app.state.is_tool else process_tool_calls(content)

        # If there are tool calls, append the raw assistant content as an
        # intermediate message and loop to execute tools.
        if calls:
            for call in calls:
                if call.name == "get_route" and call.arguments.get("scenic") and not asks_for_scenic(messages_list):
                    writelog("The model chose a scenic route that the user did not ask for; using the normal one", "info")
                    call.arguments.pop("scenic")
            assistant_message = {"role": "assistant", "content": content}
            if app.state.is_tool:
                # Show the model its own calls. Without them it cannot tell what
                # the tool results answer, and it repeats the same call.
                assistant_message["tool_calls"] = calls
            # Kept in memory for this request only. The session stores just the
            # user's message and the final answer.
            messages_list.append(assistant_message)

            progress.tools_started([call.name for call in calls])
            results, combined_response = execute_calls(calls, user_input, seen_calls=seen_calls)
            last_tool_results = results
            file_saved = file_saved or any(
                r["tool"] == "file_io" and isinstance(r["raw"], dict) and r["raw"].get("success")
                for r in results
            )

            for result in results:
                if result["tool"] == "get_route" and isinstance(result["raw"], dict):
                    route_found = True
                    progress.route_ready(result["raw"]["map"])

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

            messages_list.extend(build_tool_messages(results, combined_response, user_input))
            writelog(f"Tool(s) executed, iteration {iteration + 1}", "info")
            iteration += 1
            continue

        # Native mode only: the model sometimes writes the finished page in its
        # reply and claims it was saved. Save it here, because asking again would
        # mean generating the whole page a second time.
        page = extract_unsaved_page(content) if app.state.is_tool and not file_saved else None
        if page:
            saved = save_artifact(kind="dashboard", filename=page["filename"], content=page["html"])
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

        # No tool calls detected — this is the final model response. Take out a
        # <tts> section if the model wrote one without being asked.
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

        # The model sometimes makes up distances or directions instead of using
        # the route tool. Ask once for a real call, then warn the reader.
        if "get_route" in TOOL_REGISTRY and not route_found:
            tool_results = [m for m in messages_list[len(earlier_messages):] if m["role"] in ("tool", "system")]
            if guesses_route(earlier_messages, tool_results, display):
                if not route_retried:
                    route_retried = True
                    writelog("The reply has route details that no tool gave; asking for get_route", "warning")
                    messages_list.append({"role": "assistant", "content": display})
                    messages_list.append({"role": "user", "content": ROUTE_CORRECTION})
                    continue
                writelog("The reply still has route details that no tool gave; adding a warning", "warning")
                display = content = f"{display}\n\n{ROUTE_WARNING}"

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

async def stream_events(task: asyncio.Future, queue: asyncio.Queue, progress: RequestStatus,
                        messages_list: list, audio: bool):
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
    if progress.routes:
        yield sse({"type": "routes", "routes": progress.routes})
    yield sse({"type": "summary", "stats": progress.stats()})

    audio_b64 = None
    if audio and config.IS_TTS_FORMATTING:
        yield sse({"type": "step", "label": "Preparing the audio"})
        # Plain time questions bring their own spoken text.
        spoken = answer.tts or await asyncio.get_running_loop().run_in_executor(
            None, write_spoken, provider, messages_list, app.state.tool_schemas)
        audio_bytes = await send_to_tts_async(spoken) if spoken else None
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

class RenameSessionRequest(BaseModel):
    title: str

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

@app.delete("/artifacts/{artifact_id}")
def delete_artifact_endpoint(artifact_id: str):
    try:
        deleted = delete_artifact(artifact_id)
    except (KeyError, ValueError, OSError) as e:
        writelog(f"Artifact delete failed | id={artifact_id} | error={e}", "error")
        raise HTTPException(status_code=500, detail="The file could not be deleted")
    if not deleted:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return {"success": True, "artifact_id": artifact_id}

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
        stream_events(task, queue, progress, messages_list, message.audio),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Session-Id": session_id,
            "Connection": "keep-alive"
        }
    )

@app.get("/status")
def status():
    """The provider's state, the request being answered and the last few requests."""
    return {
        "model": MODEL_NAME,
        "provider": provider.status(),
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

@app.patch("/sessions/{session_id}")
def rename_session_endpoint(session_id: str, req: RenameSessionRequest):
    title = " ".join(req.title.split())[:80]
    if not title:
        raise HTTPException(status_code=400, detail="The title cannot be empty")
    manager.rename_session(session_id, title)
    return {"session_id": session_id, "title": title}

@app.post("/sessions/{session_id}/title")
def write_title_endpoint(session_id: str):
    """Replace a first-message title with a better one, if TITLE_MODEL is set.

    The browser calls this after a reply, so the answer never waits for it.
    """
    question = manager.question_for_title(session_id) if config.TITLE_MODEL else None
    if question is None:
        return {"changed": False}
    try:
        title = write_title(question)
    except Exception as e:
        # A missing title is not worth an error message. The next reply tries again.
        writelog(f"Could not write a chat title with '{config.TITLE_MODEL}': {e}", "warning")
        return {"changed": False}
    return {"changed": manager.set_written_title(session_id, title)}

if __name__ == "__main__":
    uvicorn.run(app, host=config.BACKEND_HOST, port=config.BACKEND_PORT)
    # main()