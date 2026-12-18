from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from starlette.websockets import WebSocketDisconnect

from tests.conftest import Harness, agent_body
from tests.fakes import tool_call


def connect(script: list[AIMessage]) -> tuple[Harness, TestClient, str]:
    harness = Harness(script)
    client = TestClient(harness.app)
    agent_id = client.post("/api/agents", json=agent_body()).json()["id"]
    return harness, client, agent_id


def receive_turn(socket: Any) -> list[dict[str, Any]]:
    messages = []
    while True:
        message = socket.receive_json()
        messages.append(message)
        if message["type"] == "assistant_done":
            return messages


def test_a_message_streams_deltas_then_done() -> None:
    _, client, agent_id = connect([AIMessage(content="Hello there, Priya.")])

    with client.websocket_connect(f"/ws/chat?agent_id={agent_id}") as socket:
        session = socket.receive_json()
        socket.send_json({"type": "user_message", "id": "m1", "text": "Hi"})
        turn = receive_turn(socket)

    assert session["type"] == "session" and session["agent_id"] == agent_id
    deltas = [message for message in turn if message["type"] == "assistant_delta"]
    assert len(deltas) > 1 and "".join(delta["text"] for delta in deltas) == "Hello there, Priya."
    assert all(message["reply_to"] == "m1" for message in turn)


def test_a_booking_sends_tool_call_and_result() -> None:
    _, client, agent_id = connect(
        [
            tool_call("schedule_appointment", {"date": "2026-12-22", "time": "14:00", "reason": "Cleaning"}),
            AIMessage(content="Booked."),
        ]
    )

    with client.websocket_connect(f"/ws/chat?agent_id={agent_id}") as socket:
        socket.receive_json()
        socket.send_json({"type": "user_message", "id": "m1", "text": "Book it"})
        turn = receive_turn(socket)

    types = [message["type"] for message in turn]
    assert types.index("tool_call") < types.index("tool_result") < types.index("assistant_done")
    result = next(message for message in turn if message["type"] == "tool_result")
    assert result["result"]["status"] == "booked"
    assert len(client.get(f"/api/appointments?agent_id={agent_id}").json()) == 1


def test_ping_is_answered() -> None:
    _, client, agent_id = connect([])

    with client.websocket_connect(f"/ws/chat?agent_id={agent_id}") as socket:
        socket.receive_json()
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}


def test_an_unknown_agent_is_refused() -> None:
    _, client, _ = connect([])

    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect("/ws/chat?agent_id=agt_missing") as socket,
    ):
        socket.receive_json()

    assert closed.value.code == 1008


@pytest.mark.parametrize("bad", ['{"type": "user_message", "id": "m1", "text": ""}', '{"type": "dance"}', "not json"])
def test_an_invalid_message_closes_the_socket(bad: str) -> None:
    _, client, agent_id = connect([])

    with client.websocket_connect(f"/ws/chat?agent_id={agent_id}") as socket:
        socket.receive_json()
        socket.send_text(bad)
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()

    assert closed.value.code == 1008


def test_deleting_the_agent_ends_its_chat() -> None:
    _, client, agent_id = connect([])

    with client.websocket_connect(f"/ws/chat?agent_id={agent_id}") as socket:
        socket.receive_json()
        assert client.delete(f"/api/agents/{agent_id}").status_code == 204
        error = socket.receive_json()
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()

    assert error == {"type": "error", "message": "This agent was deleted.", "reply_to": None}
