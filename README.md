# voice-chat

Create an AI agent from a system prompt and a contact's JSON, then **chat with it over a WebSocket** or **call it
over WebRTC** from the browser. The agent can book appointments with its one tool. Speech and the LLM are hosted
services, so it runs on any machine.

<!-- Add a short GIF here: create an agent, chat and book an appointment, then call and interrupt the agent. -->

## What's in the code

- **A LangGraph agent built by hand**: `StateGraph` with an agent node, a tool node and `tools_condition`; one
  compiled graph serves every agent, with the agent's prompt and contact passed in the run config.
- **One tool that acts through the public API**: `schedule_appointment` validates its arguments and calls the
  backend's own `POST /api/appointments`, which saves to Redis.
- **A typed WebSocket protocol** shared by the backend (Pydantic) and the front end (TypeScript), with streamed
  tokens, tool events, cancel, heartbeat and reconnect.
- **WebRTC without a media server**: the backend is the browser's peer (aiortc). Loudness-based turn detection,
  early transcription during pauses, barge-in, and replies spoken sentence by sentence while the model is still
  writing.
- **Tests for voice without a microphone**: a real aiortc-to-aiortc call in a unit test, plus fakes for the LLM,
  speech-to-text and text-to-speech.

Architecture, diagrams and the call state machine: [docs/architecture.md](docs/architecture.md). Design decisions:
[docs/decisions](docs/decisions). The original plan and milestones: [docs/PLAN.md](docs/PLAN.md).

## Run it

### What you need

- Python 3.12, Node.js 22 (with `corepack`, which provides pnpm) and Docker (for Redis and the TURN relay).
- An [OpenRouter](https://openrouter.ai/keys) API key for the model. Free models work.
- A [LiveKit Cloud](https://cloud.livekit.io) project's API key and secret for speech. Chat works without them;
  calls need them.

### 1. Keys

The backend and the front end each have their own `.env`. Copy each example and fill in your keys:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
# Windows PowerShell:
#   Copy-Item backend\.env.example backend\.env
#   Copy-Item frontend\.env.example frontend\.env
```

| File | Key | What it is |
|---|---|---|
| `backend/.env` | `OPENROUTER_API_KEY` | required for chat and calls |
| `backend/.env` | `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | required for calls (speech to text and text to speech) |
| `backend/.env` | `OPENROUTER_MODEL`, `OPENROUTER_FALLBACK_MODELS` | the model, and fallbacks tried in order |
| `frontend/.env` | `VITE_API_URL` | the backend's URL (default `http://localhost:8000`) |
| `frontend/.env` | `VITE_WEBRTC_TURN_URL` | `turn:localhost:3478` when the backend runs in Docker; empty when it runs in your venv |
| `frontend/.env` | `VITE_WEBRTC_TURN_USERNAME`, `VITE_WEBRTC_TURN_PASSWORD` | must match the relay in `docker-compose.yml` (`voice` / `voice-chat-dev` unless you set `TURN_USERNAME` / `TURN_PASSWORD` in your shell) |

Everything else has a working default. `GET http://localhost:8000/api/health` lists any missing keys.

### 2a. Run with a venv (backend on your machine)

Start Redis in Docker (or use any Redis 7 on `localhost:6379`):

```bash
docker compose up -d redis
```

Create the backend venv and start the API on http://localhost:8000:

```bash
cd backend
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Windows cmd:
.venv\Scripts\activate.bat

pip install -r requirements.txt
uvicorn app.main:create_app --factory --reload --port 8000
```

In a second terminal, start the front end on http://localhost:5173:

```bash
cd frontend
corepack enable             # once, to get pnpm
pnpm install
pnpm dev
```

In this setup the browser reaches the backend directly, so set `VITE_WEBRTC_TURN_URL=` (empty) in
`frontend/.env` and restart `pnpm dev`.

### 2b. Or run everything in Docker

```bash
docker compose up
```

This starts Redis, the backend (auto-reload), the front end (hot reload) and a TURN relay for calls. Keep
`VITE_WEBRTC_TURN_URL=turn:localhost:3478`.

### 3. Use it

Open http://localhost:5173. With no agents yet, the page opens on the New agent form, filled in with a sample
receptionist and contact; press **Create**, then chat, or press **Call** and allow the microphone. Ask the agent
to book an appointment; it appears in the list under the chat.

### Voice calls

Call audio is WebRTC between the browser and the backend, which is the browser's peer (no media server).

- **Backend in a venv**: the browser and the backend are on the same machine and connect directly, with the public
  STUN server. Leave `VITE_WEBRTC_TURN_URL` empty.
- **Backend in Docker**: the backend sits on Docker's internal network, which the browser cannot reach directly, so
  `docker compose up` also starts a small TURN relay (coturn) on port 3478. The browser sends its call audio through
  it, and the backend reaches the relay inside Docker. The dev credentials are in `frontend/.env.example` and match the
  defaults in `docker-compose.yml`.
- Use Chrome, Edge or Firefox on `localhost` (the microphone needs a secure origin; `localhost` counts). Headphones
  help: the turn detector is loudness based, so the agent's voice from speakers can count as you talking over it.

### Free model limits

The default model is a free OpenRouter model (`OPENROUTER_MODEL`, with `OPENROUTER_FALLBACK_MODELS` tried in
order). Free models allow 20 requests a minute and 50 a day until the account has bought $10 of credits; a booking
takes two requests. Free models are also less reliable at calling tools. Any OpenRouter model id works, e.g.
`openai/gpt-4o-mini`.

### wss://

Locally the app uses `ws://localhost`, which browsers treat as secure. To serve it elsewhere, put the backend behind
a TLS proxy (for example Caddy) and set `VITE_API_URL=https://…`; the front end then uses `wss://` automatically.

## Develop

```bash
# backend (inside the activated venv, from backend/)
pytest                        # add REDIS_TEST_URL=redis://localhost:6379/15 to also test against a real Redis
ruff check . && ruff format --check . && mypy

# chat with an agent in the terminal (needs Redis and OPENROUTER_API_KEY)
python -m app.agent.cli --list
python -m app.agent.cli --agent <id>

# front end (from frontend/)
pnpm install
pnpm test && pnpm typecheck && pnpm lint
```

### API

| | |
|---|---|
| `GET /api/agents`, `POST /api/agents`, `GET/DELETE /api/agents/{id}` | agents: name, system prompt, contact JSON |
| `POST /api/agents/preview` | the final system prompt, without saving |
| `GET /api/appointments?agent_id=…`, `POST /api/appointments` | appointments (the agent's tool uses POST) |
| `GET /ws/chat?agent_id=…` | chat WebSocket |
| `POST /api/voice/offer` | start a call: WebRTC offer in, answer out |
| `GET /api/health` | Redis status and missing keys |

## Limitations and next steps

- The TURN relay is for local Docker use; calls from other networks need a public TURN server.
- Conversation history is in memory and resets when the backend restarts (`langgraph-checkpoint-redis` next).
- Loudness-based turn detection suits a quiet room; a model-based detector (e.g. Silero VAD) would be better.
- No authentication.

## License

MIT
