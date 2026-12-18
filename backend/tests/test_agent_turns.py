from collections.abc import Callable
from typing import Any

import httpx
import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from app.agent.runner import TextDelta, ToolCalled, ToolFinished
from app.agent.tools import build_schedule_tool
from app.agents.models import AgentDefinition, CreateAgentRequest
from tests.conftest import SAMPLE_CONTACT, Harness, agent_body, fixed_clock
from tests.fakes import tool_call

Events = list[TextDelta | ToolCalled | ToolFinished]


async def run_turn(harness: Harness, agent_id: str, text: str, session_id: str = "s1") -> Events:
    agent = await harness.container.agents.get(agent_id)
    return [event async for event in harness.container.runner.stream_reply(session_id, agent, text)]


def text_of(events: Events) -> str:
    return "".join(event.text for event in events if isinstance(event, TextDelta))


async def test_a_plain_question_streams_text_with_no_tool_call(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness([AIMessage(content="You are on the Premium plan.")])
    agent = await harness.create_agent()

    events = await run_turn(harness, agent["id"], "What plan am I on?")

    assert text_of(events) == "You are on the Premium plan."
    assert len([event for event in events if isinstance(event, TextDelta)]) > 1  # streamed, not all at once
    assert not any(isinstance(event, ToolCalled) for event in events)


async def test_the_system_prompt_carries_the_agents_prompt_and_contact(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness([AIMessage(content="Hi.")])
    agent = await harness.create_agent(system_prompt="Talk like a pirate.")

    await run_turn(harness, agent["id"], "Hello")

    system = str(harness.model.prompts[0][0].content)
    assert system.startswith("Talk like a pirate.")
    assert '"plan": "Premium"' in system


async def test_booking_saves_the_appointment_through_the_api(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness(
        [
            tool_call("schedule_appointment", {"date": "2026-12-22", "time": "14:00", "reason": "Cleaning"}),
            AIMessage(content="Booked for Tuesday the 22nd at 2pm."),
        ]
    )
    agent = await harness.create_agent()

    events = await run_turn(harness, agent["id"], "Yes, book it.")

    finished = [event for event in events if isinstance(event, ToolFinished)]
    assert [event.name for event in events if isinstance(event, ToolCalled)] == ["schedule_appointment"]
    assert finished[0].result["status"] == "booked"
    saved = (await harness.client.get(f"/api/appointments?agent_id={agent['id']}")).json()
    assert [(item["date"], item["time"], item["reason"], item["contact_name"]) for item in saved] == [
        ("2026-12-22", "14:00:00", "Cleaning", "Priya Shah")
    ]
    assert text_of(events) == "Booked for Tuesday the 22nd at 2pm."


async def test_a_past_date_is_refused_and_nothing_is_saved(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness(
        [
            tool_call("schedule_appointment", {"date": "2026-12-01", "time": "14:00", "reason": "Cleaning"}),
            AIMessage(content="That date has passed. Which day works?"),
        ]
    )
    agent = await harness.create_agent()

    events = await run_turn(harness, agent["id"], "Book the 1st.")

    finished = next(event for event in events if isinstance(event, ToolFinished))
    assert finished.result["status"] == "error"
    assert (await harness.client.get(f"/api/appointments?agent_id={agent['id']}")).json() == []


async def test_a_second_turn_remembers_the_first(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness([AIMessage(content="Hello Priya."), AIMessage(content="You said hi.")])
    agent = await harness.create_agent()

    await run_turn(harness, agent["id"], "Hi")
    await run_turn(harness, agent["id"], "What did I say?")

    second_prompt = [str(message.content) for message in harness.model.prompts[1]]
    assert "Hi" in second_prompt and "Hello Priya." in second_prompt


async def test_sessions_do_not_share_history(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness([AIMessage(content="One."), AIMessage(content="Two.")])
    agent = await harness.create_agent()

    await run_turn(harness, agent["id"], "First session", session_id="a")
    await run_turn(harness, agent["id"], "Second session", session_id="b")

    assert "First session" not in [str(message.content) for message in harness.model.prompts[1]]


def stored_agent() -> AgentDefinition:
    return AgentDefinition.create(CreateAgentRequest.model_validate(agent_body(contact=SAMPLE_CONTACT)))


@pytest.mark.parametrize(
    ("args", "problem"),
    [
        ({"date": "tomorrow", "time": "10:00", "reason": "Check-up"}, "date"),
        ({"date": "2026-12-22", "time": "25:00", "reason": "Check-up"}, "time"),
        ({"date": "2026-12-22", "time": "10:00", "reason": " "}, "reason"),
        ({"date": "2026-12-18", "time": "09:00", "reason": "Check-up"}, "past"),
    ],
)
async def test_the_tool_explains_bad_arguments_without_calling_the_api(args: dict[str, Any], problem: str) -> None:
    calls: list[httpx.Request] = []
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(201)),
        base_url="http://test",
    )
    tool = build_schedule_tool(client, fixed_clock)
    config: RunnableConfig = {"configurable": {"agent": stored_agent()}}

    result = await tool.ainvoke(args, config)

    assert result["status"] == "error" and problem in result["message"]
    assert calls == []


@pytest.mark.parametrize(
    ("respond", "expected"),
    [
        (
            lambda request: httpx.Response(
                201, json={"id": "apt_1", "date": "2026-12-22", "time": "10:00:00", "reason": "Check-up"}
            ),
            "booked",
        ),
        (lambda request: httpx.Response(404, json={"detail": "No agent"}), "error"),
        (lambda request: httpx.Response(503), "error"),
    ],
)
async def test_the_tool_reports_what_the_api_said(
    respond: Callable[[httpx.Request], httpx.Response], expected: str
) -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        sent.append(json.loads(request.content))
        return respond(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://test")
    agent = stored_agent()
    tool = build_schedule_tool(client, fixed_clock)

    result = await tool.ainvoke(
        {"date": "2026-12-22", "time": "10:00", "reason": "Check-up"}, {"configurable": {"agent": agent}}
    )

    assert result["status"] == expected
    assert sent[0]["agent_id"] == agent.id and sent[0]["contact_name"] == "Priya Shah"


async def test_the_tool_reports_an_unreachable_api() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = httpx.AsyncClient(transport=httpx.MockTransport(refuse), base_url="http://test")
    tool = build_schedule_tool(client, fixed_clock)

    result = await tool.ainvoke(
        {"date": "2026-12-22", "time": "10:00", "reason": "Check-up"}, {"configurable": {"agent": stored_agent()}}
    )

    assert result == {
        "status": "error",
        "message": "The booking system could not be reached. Apologise and suggest trying again shortly.",
    }
