from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import fakeredis
import httpx
import pytest
from fastapi import FastAPI
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agent.graph import build_graph
from app.agent.runner import AgentRunner
from app.agent.tools import build_schedule_tool
from app.container import Container, build_container
from app.main import create_app
from app.settings import Settings
from tests.fakes import FakeSpeaker, FakeTranscriber, ScriptedChatModel

FIXED_NOW = datetime(2026, 12, 18, 10, 0, tzinfo=ZoneInfo("Europe/London"))

SAMPLE_CONTACT: dict[str, Any] = {
    "name": "Priya Shah",
    "plan": "Premium",
    "preferred_channel": "sms",
    "appointments": [{"date": "2026-12-22", "time": "10:30", "type": "Dental check-up"}],
}


def fixed_clock() -> datetime:
    return FIXED_NOW


def agent_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Front desk",
        "system_prompt": "You are the friendly front desk of a dental clinic.",
        "contact": SAMPLE_CONTACT,
    }
    return {**body, **overrides}


class Harness:
    """The app wired to fakeredis and a scripted model. The agent's tool reaches the real appointments API
    in-process."""

    def __init__(self, script: list[AIMessage]) -> None:
        self.redis = fakeredis.FakeAsyncRedis()
        self.model = ScriptedChatModel(script=script, prompts=[])
        self.transcriber = FakeTranscriber()
        self.speaker = FakeSpeaker()
        self.app: FastAPI = create_app(Settings(_env_file=None), container_factory=self._build)
        transport = httpx.ASGITransport(app=self.app)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://test")
        self.container = self._build(Settings(_env_file=None))
        self.app.state.container = self.container

    def _build(self, settings: Settings) -> Container:
        tool_client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")
        tools = [build_schedule_tool(tool_client, fixed_clock)]
        runner = AgentRunner(build_graph(self.model, tools, MemorySaver(), fixed_clock))
        return build_container(
            settings,
            redis=self.redis,
            api_client=tool_client,
            runner=runner,
            clock=fixed_clock,
            transcriber=self.transcriber,
            speaker=self.speaker,
        )

    async def create_agent(self, **overrides: Any) -> dict[str, Any]:
        response = await self.client.post("/api/agents", json=agent_body(**overrides))
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result


@pytest.fixture
async def make_harness() -> AsyncIterator[Callable[..., Harness]]:
    made: list[Harness] = []

    def make(script: list[AIMessage] | None = None) -> Harness:
        harness = Harness(script or [])
        made.append(harness)
        return harness

    yield make
    for harness in made:
        await harness.client.aclose()
        await harness.container.aclose()


@pytest.fixture
async def harness(make_harness: Callable[..., Harness]) -> Harness:
    return make_harness()
