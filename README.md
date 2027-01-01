# AI Workbench

A self-hosted AI chat application that runs on local [Ollama](https://ollama.com) models, or on any OpenAI-compatible service. The assistant can call tools, save the files it creates, and optionally speak its answers.

It is also a learning project. The chat loop, tool calling and streaming are written in plain Python, without an agent framework, so you can read how a generative AI application works. Start with [How it works](#how-it-works).

## Features

- **Chat** with saved conversations, which get a short title and can be renamed. Answers appear as they are written.
- **Tools** for weather, news, web search, time, places and saving files. The model decides when to use them.
- **Saved files** such as HTML pages and notes, with a safe preview beside the chat.
- **Live status:** the current step, time taken, tokens and speed, for each answer and in a status panel.
- **Route map** that works offline, with the route drawn on it.
- **Spoken answers**, which you can switch off.
- **Your choice of model:** local by default, with other services set up in one file.

**Built with:** Next.js 16, React 19 and TypeScript; Python and FastAPI. Everything is stored in local files, so no database is needed.

**Contents:** [Setup](#setup) · [Run](#run-the-application) · [Optional services](#optional-services) · [How it works](#how-it-works) · [Extending it](#extending-it) · [API](#api-endpoints) · [Limits](#known-limits) · [Troubleshooting](#troubleshooting)

## What runs where

| Part | Port | Required? | Purpose |
|---|---|---|---|
| Frontend | 3000 | Yes | Chat interface |
| Backend | 8000 | Yes | API, tool execution, sessions |
| Ollama | 11434 | Yes, unless you use another model service | Runs the language model |
| SearXNG | 8080 | Optional | Web search tool |
| Kitten TTS Server | 8005 | Optional | Spoken answers |
| OSRM | 5000 | Optional | Route tool |
| Tomorrow.io | - | Optional | Weather tool (needs an API key) |
| NewsAPI | - | Optional | News tool (needs an API key) |

## Prerequisites

- [Git](https://git-scm.com/)
- [Python](https://www.python.org/downloads/) 3.11 or newer
- [Node.js](https://nodejs.org/) 20.9 or newer
- [Ollama](https://ollama.com/download), available on your `PATH`
- [Docker](https://www.docker.com/), only if you want to run SearXNG or the TTS server in containers

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/SharathKurup/AI-Workbench.git
cd AI-Workbench
```

### 2. Download a model

This project uses `gemma4:e4b` (about a 6.6 GB download):

```bash
ollama pull gemma4:e4b
```

You can use any other model from the [Ollama library](https://ollama.com/search?c=tools). One that supports **tools** is recommended, but others also work: the backend detects this at startup and falls back to text-based tool calls.

### 3. Install the backend

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

```powershell
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

On Linux, audio support may also need the PortAudio system library (for example, `sudo apt install libportaudio2`).

### 4. Configure the environment

Create a file named `.env` inside `backend/`, then fill in your own values:

```dotenv
# Model
MODEL_NAME=gemma4:e4b
# OLLAMA_NUM_CTX=
# OLLAMA_THINK=
# TITLE_MODEL=llama3.2:1b

# Another model service instead of Ollama (optional)
# LLM_PROVIDER=openai_compatible
# LLM_BASE_URL=
# LLM_API_KEY=
# LLM_SUPPORTS_TOOLS=
# LLM_EXTRA_BODY=

# Weather
TOMORROW_API_KEY=
TOMORROW_BASE_URL=

# News
NEWS_API_KEY=
NEWS_API_BASE_URL=

# Web search
SEARXNG_BASE_URL=

# Routes (optional)
# OSRM_BASE_URL=http://127.0.0.1:5000
# OSRM_BIKE_URL=http://127.0.0.1:5001
# OSRM_SCENIC_URL=http://127.0.0.1:5002
# MAP_FILE=../maps/data/india.pmtiles
# BIKE_SPEED_KMH=
# CAR_SPEED_KMH=

# Text-to-speech
TTS_URL=
TTS_VOICE=
IS_TTS_FORMATTING=

# Deployment (optional)
# BACKEND_HOST=
# BACKEND_PORT=
# FRONTEND_ORIGINS=
# WORKSPACE_DIR=
# OLLAMA_HOST=
```

| Property | Must be present? | Description |
|---|---|---|
| `MODEL_NAME` | Yes, with a value | Name of the model. For Ollama, include the tag, such as `gemma4:e4b` |
| `TOMORROW_API_KEY` | Yes, may be blank | API key from [Tomorrow.io](https://www.tomorrow.io/weather-api/) |
| `TOMORROW_BASE_URL` | Yes, may be blank | Full URL of the Tomorrow.io v4 weather forecast endpoint |
| `NEWS_API_KEY` | Yes, may be blank | API key from [NewsAPI](https://newsapi.org/) |
| `NEWS_API_BASE_URL` | Yes, may be blank | Full URL of the NewsAPI v2 "everything" endpoint |
| `SEARXNG_BASE_URL` | Yes, may be blank | URL of your SearXNG server, including the port |
| `TTS_URL` | Yes, may be blank | Full URL of the TTS server's `/tts` endpoint, including the port |
| `TTS_VOICE` | Yes, may be blank | Name of a voice offered by the TTS server |
| `IS_TTS_FORMATTING` | No | `true` to have chat answers spoken, otherwise `false` (default) |
| `OLLAMA_NUM_CTX` | No | Context window size, a whole number (default `8192`) |
| `OLLAMA_THINK` | No | `true` to enable thinking on models that support it (default `false`) |
| `TITLE_MODEL` | No | A small Ollama model that writes chat titles, such as `llama3.2:1b`. If blank, the first message is the title |
| `LLM_PROVIDER` | No | `ollama` (default) or `openai_compatible` |
| `LLM_BASE_URL` | For `openai_compatible` | Address of the service, usually ending in `/v1` |
| `LLM_API_KEY` | No | API key of the service. Leave blank for a local server without one |
| `LLM_SUPPORTS_TOOLS` | No | `false` if the model cannot call tools (default `true`) |
| `LLM_EXTRA_BODY` | No | Extra request fields for the service, as a JSON object on one line |
| `OSRM_BASE_URL` | No | Address of your OSRM route server. Turns on the route tool |
| `OSRM_BIKE_URL` | No | Address of a route server with motorcycle rules. Without it, motorcycles use the car rules and avoid motorways |
| `OSRM_SCENIC_URL` | No | Address of a route server that prefers scenic roads for motorcycles |
| `MAP_FILE` | No | Map file for the route map, relative to `backend/` (default `../maps/data/india.pmtiles`) |
| `BIKE_SPEED_KMH` | No | Highest average speed for motorcycle times (default `55`) |
| `CAR_SPEED_KMH` | No | Highest average speed for car times (default `65`) |
| `BACKEND_HOST` | No | Address the backend listens on (default `127.0.0.1`, this computer only) |
| `BACKEND_PORT` | No | Port the backend listens on (default `8000`) |
| `FRONTEND_ORIGINS` | No | Addresses the interface is opened from, separated by commas (default `http://localhost:3000,http://127.0.0.1:3000`) |
| `WORKSPACE_DIR` | No | Folder for sessions and saved files (default `workspace`, inside `backend/`) |
| `OLLAMA_HOST` | No | Address of the Ollama server, if it is not on this computer |

- **Not using a service?** Keep its property in the file and leave the value blank. The backend refuses to start if one of the "Yes" properties is missing altogether. A tool with blank settings simply fails when it is used.

> **Never commit `.env`.** It holds your API keys. The repository's `.gitignore` already excludes it.

#### Chat titles

By default a chat is named after your first message. To get short titles instead, download a small model and set `TITLE_MODEL`:

```bash
ollama pull llama3.2:1b
```

After the first answer, this model writes a title in the background. It runs on the processor, so the main model keeps the graphics card, and it unloads after a minute. A greeting such as "hi" is skipped until you ask something. You can rename any chat from its **⋯** menu, and a title you chose is never replaced.

It needs Ollama to be running, even if your main model is on another service.

#### Using another model service

By default everything runs on your computer with Ollama. You can instead use any service with an OpenAI-compatible "chat completions" API, such as OpenAI, DeepSeek, OpenRouter, LM Studio or vLLM:

```dotenv
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=
MODEL_NAME=
```

- **Privacy:** with an online service, your messages, the conversation so far and all tool results are sent to that company, and it may charge you for them.
- **Ollama is not needed** in this mode, unless you set `TITLE_MODEL`. The `OLLAMA_*` properties have no effect.
- **DeepSeek:** turn thinking off with `LLM_EXTRA_BODY={"thinking": {"type": "disabled"}}`. With thinking on, its API expects earlier thinking to be sent back, which this app does not store.
- **Models served by Ollama** work best with `LLM_PROVIDER=ollama`, which can also set the context size.

### 5. Install the frontend

In a second terminal, from the repository root:

```bash
cd frontend
npm install
```

The frontend calls the backend at `http://127.0.0.1:8000`. To use another address, create `frontend/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=https://your-backend-address
```

Restart `npm run dev` after changing it. For a production build, set it before `npm run build`, because the value is copied into the built files. It is visible to anyone who opens the page, so never put a secret in it.

## Run the application

**Terminal 1: backend.** Run this from `backend/` with the virtual environment active:

```bash
python app/main.py
```

If Ollama is not already running, the backend starts it for you.

**Terminal 2: frontend.** Run this from `frontend/`:

```bash
npm run dev
```

Open <http://localhost:3000> and send a message.

To check the backend on its own, open <http://127.0.0.1:8000/health>, which should return `{"status": "ok"}`. Interactive API documentation is at <http://127.0.0.1:8000/docs>.

> By default only this computer can reach the backend. It has no login, so before setting `BACKEND_HOST=0.0.0.0` or putting it online, place it behind something that checks who is calling.

`BACKEND_HOST` and `BACKEND_PORT` apply to `python app/main.py`. With `fastapi dev`, use its `--host` and `--port` options instead.

## Optional services

### Web search (SearXNG)

1. Start SearXNG from a folder outside this repository:

   ```bash
   docker run -d --name searxng -p 8080:8080 -v "${PWD}/searxng:/etc/searxng" searxng/searxng
   ```

2. In the generated `searxng/settings.yml`, enable JSON output, which the backend relies on:

   ```yaml
   search:
     formats:
       - html
       - json
   ```

3. Restart it with `docker restart searxng`, then set `SEARXNG_BASE_URL`.

### Spoken answers (Kitten TTS Server)

1. Clone and start the server from a folder outside this repository:

   ```bash
   git clone https://github.com/devnen/Kitten-TTS-Server.git
   cd Kitten-TTS-Server
   docker compose -f docker-compose-cpu.yml up -d --build
   ```

   With an NVIDIA GPU, use `docker compose up -d --build` instead. See the [project's README](https://github.com/devnen/Kitten-TTS-Server) for installing without Docker.

2. Open <http://localhost:8005> to see the available voices.
3. Set `TTS_URL` and `TTS_VOICE`, and set `IS_TTS_FORMATTING` to `true`.

Restart the backend after any change to `.env`.

### Route data (OSRM)

Gives road distances, travel times and routes for a motorcycle or car, without the internet or an API key. It needs a map that you download and prepare once. Follow [Setting up route data](docs/route-data.md). An optional step adds proper motorcycle routes and scenic routes.

### Route map

Shows the route on a map beside the chat, also without the internet. You create the map file once with Docker. Follow [Setting up the route map](docs/map-view.md).

## Available tools

| Tool | What it does | Needs |
|---|---|---|
| `get_datetime` | Current date and time for a location | Internet access |
| `get_location` | Latitude and longitude of a place | Internet access |
| `get_weather` | Weather forecast for a city | Tomorrow.io |
| `get_news` | Latest headlines on a topic | NewsAPI, then SearXNG news if it finds nothing |
| `get_websearch` | Searches the web and reads the top results | SearXNG |
| `get_route` | Road distance, time and main roads between places, with directions if you ask, and scenic routes for motorcycles | OSRM and a place list. Hidden until `OSRM_BASE_URL` is set |
| `file_io` | Saves notes, dashboards and exports | - |

The **Research** workflow in the interface is a placeholder and does not perform research yet.

## How it works

```mermaid
flowchart LR
    Browser["Browser<br/>Next.js"] -- "message" --> API["Backend<br/>FastAPI"]
    API -- "live events" --> Browser
    API --> Loop["Chat loop"]
    Loop <--> Provider["Provider<br/>Ollama or OpenAI-compatible"]
    Loop <--> Tools["Tools<br/>search, news, weather, files"]
    Loop --> Files[("workspace/<br/>chats and saved files")]
    API <--> TTS["TTS server<br/>optional"]
```

### What happens when you send a message

1. The browser sends your message to `/chat/stream`.
2. The backend loads the conversation from disk and adds your message.
3. `chat_loop` in `main.py` sends the conversation and a description of each tool to the model.
4. If the model asks for a tool, the backend runs it, adds the result to the conversation and asks the model again. This repeats for up to 5 rounds.
5. When the model answers without asking for a tool, that is the final answer. It is checked, saved and shown.
6. If speech is on, the model is asked once more, for a short spoken version of its answer. This is turned into audio and sent last.

A model only ever produces text. It cannot search or save anything itself: it *asks* for a tool, and ordinary code does the work. This loop is what people usually call an "agent".

### Tool calling

- **Native:** models that support tools receive the tool descriptions separately and return structured calls.
- **Text:** for other models, the tools are described in the system prompt and the model writes `<call:name argument="value"/>`, which the backend reads.

The backend picks the mode at startup.

### Model providers

The chat loop does not know which service it is using. It works with two small classes, `Reply` and `ToolCall`, and a provider translates them to and from one API. `providers/ollama.py` uses Ollama's own API, which allows setting the context size and checking what a model supports. `providers/openai_compatible.py` covers every service with the OpenAI format.

### Streaming

The chat loop runs in its own thread and reports each step to a `RequestStatus` object. The reports reach the browser as server-sent events:

| Event | Meaning |
|---|---|
| `step` | The current step has changed, such as "Searching the web" |
| `tokens` | How much the model has written so far |
| `text` | The next piece of the answer |
| `replace` | New text for the whole answer, after a check changed it |
| `routes` | Routes to show on the map |
| `summary` | Time, tokens, speed and tools used |
| `error` | The request failed |
| `done` | Finished, with the audio if there is any |

The status panel uses the same object, but asks `/status` at intervals instead.

### Working around small models

Local models make mistakes that larger ones rarely do. A prompt makes good behavior more likely, but only code can guarantee it, so some things are handled in code:

| Problem | What the app does |
|---|---|
| Says a file was saved without saving it | Detects the claim and asks for a real tool call |
| Writes a tool call as plain text | Hides it and asks for a real one |
| Invents the current time | Answers simple time questions without the model |
| Invents distances or directions | Asks for a real call to the route tool, then adds a warning |
| Announces a tool instead of using it | Keeps the rules for spoken answers out of the main prompt |
| Searches for the same thing repeatedly | Returns the earlier result |
| Receives unrelated search results | Drops results that share too few words with the search, then tries news |
| Returns an empty answer | Asks once more, then says so |

### Where data is stored

Everything is inside `backend/workspace/`, which Git ignores:

- `sessions/`: one JSON file per conversation, plus `metadata.json` for the list
- `dashboards/` (HTML pages), `notes/` (`.md` and `.txt`), `exports/` (`.json` and `.xml`): files the assistant saved. The app chooses the folder from the file type
- `artifacts.json`: the list of saved files
- `places.db`: place names for the route tool, if you created it

Deleting a conversation or a file in the interface removes it from this folder.

### Safety

- Generated pages are previewed in a sandboxed frame that cannot reach the app or make network requests.
- Session and file IDs are checked, so a request cannot read or delete files outside the workspace.
- The model can save files only in its own folders. It cannot change saved chats or the list of files.
- The backend accepts connections only from your own computer by default.

### What leaves your computer

With Ollama, the conversation stays on your computer, but tools need the internet. Search words go to the engines enabled in SearXNG, news topics to NewsAPI, and place names for weather and time to Tomorrow.io and OpenStreetMap. The route tool sends nothing. With an online model service, whole conversations are sent to that service.

## Extending it

**Add a tool**

1. Create `backend/app/tools/<name>.py` with an `async` function that takes a dict of arguments, and a `Tool` object that describes it.
2. Add both to `TOOL_REGISTRY` in `tools/registry.py`.

The description matters most: it is what the model reads to decide when to use the tool.

**Add a model provider**

A service with the OpenAI format needs only settings in `.env`. For another format, write a class with the methods in `providers/base.py` and add it to `PROVIDERS` in `providers/__init__.py`.

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/chat` | Send a message and get the full reply |
| POST | `/chat/stream` | Send a message and stream the reply. Set `audio` to `false` to skip speech |
| GET | `/status` | The model service's state, the request in progress and the last 10 requests |
| POST | `/research` | Research workflow (placeholder) |
| GET | `/sessions` | List saved sessions |
| PATCH | `/sessions/{session_id}` | Rename a session |
| POST | `/sessions/{session_id}/title` | Write a short title, if `TITLE_MODEL` is set |
| POST | `/sessions/delete` | Delete a session |
| GET | `/history?session_id=...` | Messages in a session |
| GET | `/artifacts` | List saved files |
| GET | `/artifacts/{artifact_id}` | Read one saved file with its content |
| DELETE | `/artifacts/{artifact_id}` | Delete one saved file |
| POST | `/artifacts/save` | Save a file |
| GET | `/map/tiles` | The map file, sent in small parts |
| GET | `/map/fonts/{font}/{characters}.pbf` | Letters for the map |
| POST | `/tts` | Convert text to speech |

## Project structure

```
AI-Workbench/
├── backend/
│   ├── app/
│   │   ├── main.py             # API endpoints and the chat loop
│   │   ├── constants.py        # Reads settings from .env
│   │   ├── providers/          # Ollama and OpenAI-compatible services
│   │   ├── request_status.py   # Live status of each request
│   │   ├── tool_executor.py    # Runs tool calls
│   │   ├── parser.py           # Finds tool calls and false claims in text
│   │   ├── route_check.py      # Notices distances the model made up
│   │   ├── session_manager.py  # Saves chat sessions
│   │   ├── places.py           # Finds places by name, offline
│   │   ├── import_places.py    # Creates the place list from a map
│   │   ├── map_files.py        # Sends the map to the browser
│   │   ├── titles.py           # Writes short chat titles
│   │   ├── spoken.py           # Gets a short spoken version of an answer
│   │   ├── tts.py              # Text-to-speech
│   │   ├── prompts/            # System prompts
│   │   └── tools/              # Tools and their registry
│   ├── requirements.txt
│   ├── .env                    # You create this
│   └── workspace/              # Created at runtime: sessions and saved files
├── routing/                    # Motorcycle rules for the route server, and the script that uses them
└── frontend/
    ├── src/app/                # Main page, layout and styles
    ├── src/components/         # Sidebar, file preview, route map and status panel
    ├── src/mapStyle.ts         # Colors of the map
    ├── src/config.ts           # Backend address and endpoint paths
    └── package.json
```

## Known limits

- **No login.** Anyone who can reach the backend can read and delete every chat.
- **Long conversations** are sent in full each time. Once they pass the model's context size, it loses track of earlier messages.
- **No live token count while a file is written** with Ollama, which sends a tool call only when it is complete.
- **Facts can be wrong.** Small models make mistakes even with search results, so check anything important.
- **The Research workflow** is a placeholder.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Missing required environment variables` | Add the listed properties to `backend/.env`. Values for unused services may be blank. |
| `No module named ...` | Activate the virtual environment and run `pip install -r requirements.txt` again. |
| `invalid literal for int()` at startup | `OLLAMA_NUM_CTX` or `BACKEND_PORT` is not a number. |
| `Ollama was not found` or `Ollama did not start` | Check that `ollama --version` works, or run `ollama serve` yourself first. |
| Chat titles stay as the first message | Check that `TITLE_MODEL` is set and appears in `ollama list`, then restart the backend. Chats created earlier keep their titles. |
| Model not found | Compare `MODEL_NAME` with the output of `ollama list`. |
| "Cannot connect to backend server" in the interface | Check that the backend is running, and that `NEXT_PUBLIC_API_URL` matches its address if you changed it. |
| Requests blocked by CORS | Add the address you open the interface from to `FRONTEND_ORIGINS`. |
| Web search finds nothing | Search engines may be blocking SearXNG. Update it, or enable other engines in its `settings.yml`. |
| Web search returns a 403 error | Enable the `json` format in SearXNG's `settings.yml`. |
| Old sessions are missing | Start the backend from `backend/`. The `workspace/` folder is created in the directory you start it from. |

## License

This project is released under the [MIT License](LICENSE). Copyright (c) 2026 Sharath S Kurup.

Ollama, the language models, SearXNG and Kitten TTS Server are separate projects with their own licenses.
