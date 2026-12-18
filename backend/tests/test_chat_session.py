import asyncio
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import openai
from pydantic import BaseModel

from app.agent.runner import AgentRunner, ReplyEvent, TextDelta
from app.agents.models import AgentDefinition, CreateAgentRequest
from app.chat.protocol import Cancel, UserMessage
from app.chat.session import ChatSession
from tests.conftest import agent_body


class StubRunner(AgentRunner):
    def __init__(self, events: list[ReplyEvent] | None = None, error: Exception | None = None, hang: bool = False):
        self._events, self._error, self._hang = events or [], error, hang

    async def stream_reply(self, session_id: str, agent: AgentDefinition, text: str) -> AsyncGenerator[ReplyEvent]:
        for event in self._events:
            yield event
        if self._hang:
            await asyncio.Event().wait()
        if self._error:
            raise self._error


def make_session(runner: AgentRunner) -> tuple[ChatSession, list[dict[str, Any]]]:
    sent: list[dict[str, Any]] = []

    async def send(message: BaseModel) -> None:
        sent.append(message.model_dump())

    agent = AgentDefinition.create(CreateAgentRequest.model_validate(agent_body()))
    return ChatSession("s1", agent, runner, send), sent


def rate_limited() -> openai.RateLimitError:
    response = httpx.Response(429, request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"))
    return openai.RateLimitError("rate limited", response=response, body=None)


async def wait_until_idle(session: ChatSession) -> None:
    for _ in range(100):
        if not session.busy:
            return
        await asyncio.sleep(0)
    raise AssertionError("The turn did not finish.")


async def test_a_rate_limited_model_gives_a_clear_error_then_done() -> None:
    session, sent = make_session(StubRunner(error=rate_limited()))

    await session.handle(UserMessage(type="user_message", id="m1", text="Hi"))
    await wait_until_idle(session)

    assert sent[0] == {"type": "status", "reply_to": "m1", "state": "thinking", "tool": None}
    assert sent[1]["type"] == "error" and "busy" in sent[1]["message"]
    assert sent[-1] == {"type": "assistant_done", "reply_to": "m1", "cancelled": False}


async def test_a_reply_reports_thinking_then_writing() -> None:
    session, sent = make_session(StubRunner(events=[TextDelta("Hello "), TextDelta("there")]))

    await session.handle(UserMessage(type="user_message", id="m1", text="Hi"))
    await wait_until_idle(session)

    assert [(m["type"], m.get("state")) for m in sent] == [
        ("status", "thinking"),
        ("status", "writing"),
        ("assistant_delta", None),
        ("assistant_delta", None),
        ("assistant_done", None),
    ]


async def test_a_second_message_while_replying_is_refused_and_cancel_stops_the_reply() -> None:
    session, sent = make_session(StubRunner(events=[TextDelta("Thinking")], hang=True))

    await session.handle(UserMessage(type="user_message", id="m1", text="Hi"))
    await asyncio.sleep(0.01)
    await session.handle(UserMessage(type="user_message", id="m2", text="Again"))
    await session.handle(Cancel(type="cancel"))

    replies = [message for message in sent if message["type"] != "status"]
    assert [message["type"] for message in replies] == ["assistant_delta", "error", "assistant_done"]
    assert replies[1]["reply_to"] == "m2"
    assert replies[2] == {"type": "assistant_done", "reply_to": "m1", "cancelled": True}
    assert not session.busy
