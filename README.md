# voice-chat

Create an AI agent from a system prompt and a contact's details, then chat with it or call it from the browser. The
agent can book appointments.

- **Chat** over a WebSocket, with streamed replies.
- **Calls** over WebRTC: speak to the agent and interrupt it any time.
- **Backend**: Python, FastAPI, LangGraph, Redis. **Front end**: React, TypeScript, Vite.

## What you need

- Python 3.12, Node.js 22 (with `corepack`) and Docker
- An [OpenRouter](https://openrouter.ai/keys) API key (free models work)
- A [LiveKit Cloud](https://cloud.livekit.io) API key and secret, for speech (needed for calls only)

## Run it

**1. Add your keys**

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Fill in `OPENROUTER_API_KEY` in `backend/.env`, and `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` for calls. Leave
`VITE_WEBRTC_TURN_URL` empty in `frontend/.env`.

**2. Start Redis**

```bash
docker compose up -d
```

**3. Start the backend** (http://localhost:8000)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

**4. Start the front end** (http://localhost:5173)

```bash
cd frontend
corepack enable
pnpm install
pnpm dev
```

Open http://localhost:5173, create an agent, then chat or press **Call**. Ask it to book an appointment.

## Test

```bash
cd backend && pytest && ruff check . && mypy
cd frontend && pnpm test && pnpm typecheck && pnpm lint
```

## Notes

- Use Chrome, Edge or Firefox on `localhost`, and headphones for calls. The agent's voice from speakers can sound
  like you interrupting it.
- Free OpenRouter models are rate limited and less reliable at calling tools. Set `OPENROUTER_MODEL` to use another.
- No authentication, and conversation history resets when the backend restarts.

## License

MIT
