from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from tests.conftest import SAMPLE_CONTACT, Harness, agent_body


async def test_create_then_get_round_trips_the_contact_json(harness: Harness) -> None:
    created = await harness.create_agent()

    fetched = (await harness.client.get(f"/api/agents/{created['id']}")).json()

    assert fetched["contact"] == SAMPLE_CONTACT
    assert fetched["system_prompt"] == agent_body()["system_prompt"]
    assert created["id"].startswith("agt_")


async def test_list_is_newest_first_with_contact_names(harness: Harness) -> None:
    first = await harness.create_agent(name="First")
    second = await harness.create_agent(name="Second", contact={"name": "Ana"})

    listed = (await harness.client.get("/api/agents")).json()

    assert [agent["id"] for agent in listed] == [second["id"], first["id"]]
    assert listed[0]["contact_name"] == "Ana"


async def test_an_empty_store_lists_nothing(harness: Harness) -> None:
    assert (await harness.client.get("/api/agents")).json() == []


async def test_a_contact_without_a_name_is_listed_as_unknown(harness: Harness) -> None:
    await harness.create_agent(contact={"plan": "Basic"})

    assert (await harness.client.get("/api/agents")).json()[0]["contact_name"] == "Unknown contact"


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"name": ""}, "name"),
        ({"name": "   "}, "name"),
        ({"system_prompt": ""}, "system_prompt"),
        ({"system_prompt": "x" * 8_001}, "system_prompt"),
        ({"contact": ["not", "an", "object"]}, "contact"),
        ({"contact": "not json"}, "contact"),
        ({"contact": {"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}}}, "contact"),
        ({"contact": {"notes": "x" * 33_000}}, "contact"),
    ],
)
async def test_bad_bodies_are_rejected_with_the_field(harness: Harness, overrides: dict[str, Any], field: str) -> None:
    response = await harness.client.post("/api/agents", json=agent_body(**overrides))

    assert response.status_code == 422
    assert field in {str(part) for problem in response.json()["detail"] for part in problem["loc"]}


async def test_unknown_agent_is_404(harness: Harness) -> None:
    assert (await harness.client.get("/api/agents/agt_missing")).status_code == 404
    assert (await harness.client.delete("/api/agents/agt_missing")).status_code == 404


async def test_delete_removes_the_agent_its_appointments_and_closes_its_sessions(harness: Harness) -> None:
    agent = await harness.create_agent()
    await harness.client.post(
        "/api/appointments",
        json={
            "agent_id": agent["id"],
            "contact_name": "Priya",
            "date": "2026-12-22",
            "time": "10:00",
            "reason": "Cleaning",
        },
    )
    closed: list[str] = []

    async def closer(reason: str) -> None:
        closed.append(reason)

    harness.container.sessions.register(agent["id"], closer)

    assert (await harness.client.delete(f"/api/agents/{agent['id']}")).status_code == 204

    assert (await harness.client.get(f"/api/agents/{agent['id']}")).status_code == 404
    assert (await harness.client.get(f"/api/appointments?agent_id={agent['id']}")).json() == []
    assert closed == ["This agent was deleted."]


async def test_preview_embeds_the_contact_json_and_saves_nothing(harness: Harness) -> None:
    response = await harness.client.post("/api/agents/preview", json=agent_body())

    prompt = response.json()["system_prompt"]
    assert prompt.startswith("You are the friendly front desk")
    assert '"name": "Priya Shah"' in prompt
    assert "Today is 2026-12-18 (Friday)" in prompt
    assert (await harness.client.get("/api/agents")).json() == []


async def test_redis_down_is_503(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    async def refuse(*args: Any, **kwargs: Any) -> None:
        raise RedisConnectionError("refused")

    monkeypatch.setattr(harness.redis, "zrevrange", refuse)

    response = await harness.client.get("/api/agents")

    assert response.status_code == 503
