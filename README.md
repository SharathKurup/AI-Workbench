# AI Workbench

A self-hosted AI chat application that runs on local [Ollama](https://ollama.com) models. The assistant can call tools (weather, news, web search and more), save the files it creates, and optionally speak its answers.

- **Frontend:** Next.js 16, React 19, TypeScript
- **Backend:** Python, FastAPI
- **Model provider:** Ollama
- **Storage:** local files (no database needed)

## How it fits together

| Part | Port | Required? | Purpose |
|---|---|---|---|
| Frontend | 3000 | Yes | Chat interface |
| Backend | 8000 | Yes | API, tool execution, sessions |
| Ollama | 11434 | Yes | Runs the language model |
| SearXNG | 8080 | Optional | Web search tool |
| Kitten TTS Server | 8005 | Optional | Spoken answers |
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

# Weather
TOMORROW_API_KEY=
TOMORROW_BASE_URL=

# News
NEWS_API_KEY=
NEWS_API_BASE_URL=

# Web search
SEARXNG_BASE_URL=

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
| `MODEL_NAME` | Yes, with a value | Name of the Ollama model you pulled, including its tag, such as `gemma4:e4b` |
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
| `BACKEND_HOST` | No | Address the backend listens on (default `127.0.0.1`, this computer only) |
| `BACKEND_PORT` | No | Port the backend listens on (default `8000`) |
| `FRONTEND_ORIGINS` | No | Addresses the interface is opened from, separated by commas (default `http://localhost:3000,http://127.0.0.1:3000`) |
| `WORKSPACE_DIR` | No | Folder for sessions and saved files (default `workspace`, inside `backend/`) |
| `OLLAMA_HOST` | No | Address of the Ollama server, if it is not on this computer |

- **Not using a service?** Keep its property in the file and leave the value blank. The backend refuses to start if one of the "Yes" properties is missing altogether. A tool with blank settings simply fails when it is used.

> **Never commit `.env`.** It holds your API keys. The repository's `.gitignore` already excludes it.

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

## Available tools

| Tool | What it does | Needs |
|---|---|---|
| `get_datetime` | Current date and time for a location | Internet access |
| `get_location` | Latitude and longitude of a place | Internet access |
| `get_weather` | Weather forecast for a city | Tomorrow.io |
| `get_news` | Latest headlines on a topic | NewsAPI, then SearXNG news if it finds nothing |
| `get_websearch` | Searches the web and reads the top results | SearXNG |
| `file_io` | Saves notes, dashboards and exports | - |

The **Research** workflow in the interface is a placeholder and does not perform research yet.

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/chat` | Send a message and get the full reply |
| POST | `/chat/stream` | Send a message and stream the reply. Set `audio` to `false` to skip speech |
| GET | `/status` | Ollama's state, the request in progress and the last 10 requests |
| POST | `/research` | Research workflow (placeholder) |
| GET | `/sessions` | List saved sessions |
| POST | `/sessions/delete` | Delete a session |
| GET | `/history?session_id=...` | Messages in a session |
| GET | `/artifacts` | List saved files |
| GET | `/artifacts/{artifact_id}` | Read one saved file with its content |
| POST | `/artifacts/save` | Save a file |
| POST | `/tts` | Convert text to speech |

## Project structure

```
AI-Workbench/
├── backend/
│   ├── app/
│   │   ├── main.py             # API entry point and chat loop
│   │   ├── constants.py        # Reads settings from .env
│   │   ├── ollama_config.py    # Starts Ollama and checks model support
│   │   ├── session_manager.py  # Saves chat sessions
│   │   ├── tts.py              # Text-to-speech
│   │   ├── prompts/            # System prompts
│   │   └── tools/              # Tools and their registry
│   ├── requirements.txt
│   ├── .env                    # You create this
│   └── workspace/              # Created at runtime: sessions and saved files
└── frontend/
    ├── src/app/                # Main page, layout and styles
    ├── src/components/         # Sidebar and artifacts panel
    └── package.json
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `Missing required environment variables` | Add the listed properties to `backend/.env`. Values for unused services may be blank. |
| `No module named ...` | Activate the virtual environment and run `pip install -r requirements.txt` again. |
| `invalid literal for int()` at startup | `OLLAMA_NUM_CTX` is blank or not a number. |
| `Failed to start Ollama server` | Check that `ollama --version` works, or run `ollama serve` yourself first. |
| Model not found | Compare `MODEL_NAME` with the output of `ollama list`. |
| "Cannot connect to backend server" in the interface | Check that the backend is running on port 8000. The frontend uses this address directly. |
| Requests blocked by CORS | Open the frontend on port 3000 through `localhost` or `127.0.0.1`. Other origins must be added to `origins` in `backend/app/main.py`. |
| Web search returns a 403 error | Enable the `json` format in SearXNG's `settings.yml`. |
| Old sessions are missing | Start the backend from `backend/`. The `workspace/` folder is created in the directory you start it from. |

## License

This project is released under the [MIT License](LICENSE). Copyright (c) 2026 Sharath S Kurup.

Ollama, the language models, SearXNG and Kitten TTS Server are separate projects with their own licenses.
