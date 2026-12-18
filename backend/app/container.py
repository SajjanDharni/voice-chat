from dataclasses import dataclass
from datetime import datetime

import aiohttp
import httpx
from fastapi import Request, WebSocket
from langgraph.checkpoint.memory import MemorySaver
from redis.asyncio import Redis

from app.agent.graph import build_graph
from app.agent.llm import build_chat_model
from app.agent.runner import AgentRunner
from app.agent.tools import Clock, build_schedule_tool
from app.agents.service import AgentService
from app.agents.store import RedisAgentStore
from app.appointments.service import AppointmentService
from app.appointments.store import RedisAppointmentStore
from app.sessions import SessionRegistry
from app.settings import Settings
from app.speech.stt import LiveKitTranscriber, Transcriber
from app.speech.tts import LiveKitSpeaker, Speaker
from app.voice.call import CallSettings
from app.voice.webrtc import WebRtcCalls


def local_now() -> datetime:
    return datetime.now().astimezone()


@dataclass
class Container:
    """Everything the routes use, built once per app in its lifespan (and by tests with fakes)."""

    settings: Settings
    redis: Redis
    api_client: httpx.AsyncClient
    sessions: SessionRegistry
    agents: AgentService
    appointments: AppointmentService
    runner: AgentRunner
    calls: WebRtcCalls
    http_session: aiohttp.ClientSession | None = None

    async def aclose(self) -> None:
        await self.calls.close_all()
        await self.api_client.aclose()
        await self.redis.aclose()
        if self.http_session is not None:
            await self.http_session.close()


def build_container(
    settings: Settings,
    redis: Redis | None = None,
    api_client: httpx.AsyncClient | None = None,
    runner: AgentRunner | None = None,
    clock: Clock = local_now,
    transcriber: Transcriber | None = None,
    speaker: Speaker | None = None,
) -> Container:
    """Wires the app. Must run inside the event loop (the app's lifespan), because the speech clients' HTTP session
    belongs to it. Tests pass fakes for any part."""
    redis = redis if redis is not None else Redis.from_url(settings.redis_url)
    api_client = api_client or httpx.AsyncClient(base_url=settings.appointments_api_url, timeout=10.0)
    agent_store, appointment_store = RedisAgentStore(redis), RedisAppointmentStore(redis)
    sessions = SessionRegistry()
    if runner is None:
        tools = [build_schedule_tool(api_client, clock)]
        runner = AgentRunner(build_graph(build_chat_model(settings), tools, MemorySaver(), clock))
    http_session: aiohttp.ClientSession | None = None
    if transcriber is None or speaker is None:
        http_session = aiohttp.ClientSession()
        transcriber = transcriber or LiveKitTranscriber(settings, http_session)
        speaker = speaker or LiveKitSpeaker(settings, http_session)
    calls = WebRtcCalls(
        runner,
        transcriber,
        speaker,
        sessions,
        CallSettings(settings.webrtc_speech_threshold, settings.webrtc_end_of_speech_ms),
        settings.webrtc_stun_url,
    )
    return Container(
        settings=settings,
        redis=redis,
        api_client=api_client,
        sessions=sessions,
        agents=AgentService(agent_store, appointment_store, sessions, clock),
        appointments=AppointmentService(appointment_store, agent_store),
        runner=runner,
        calls=calls,
        http_session=http_session,
    )


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


def get_socket_container(websocket: WebSocket) -> Container:
    container: Container = websocket.app.state.container
    return container


def get_agent_service(request: Request) -> AgentService:
    return get_container(request).agents


def get_appointment_service(request: Request) -> AppointmentService:
    return get_container(request).appointments
