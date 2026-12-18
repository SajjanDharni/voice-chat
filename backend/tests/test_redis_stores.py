"""The stores against a real Redis. Runs when REDIS_TEST_URL is set; the database is flushed."""

import os
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from app.agents.models import AgentDefinition, CreateAgentRequest
from app.agents.store import RedisAgentStore
from app.appointments.models import Appointment, CreateAppointmentRequest
from app.appointments.store import RedisAppointmentStore
from tests.conftest import agent_body

REDIS_TEST_URL = os.environ.get("REDIS_TEST_URL")
pytestmark = pytest.mark.skipif(not REDIS_TEST_URL, reason="REDIS_TEST_URL is not set")


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(REDIS_TEST_URL or "")
    await client.flushdb()
    yield client
    await client.flushdb()
    await client.aclose()


async def test_agents_round_trip_and_delete(redis: Redis) -> None:
    store = RedisAgentStore(redis)
    agent = AgentDefinition.create(CreateAgentRequest.model_validate(agent_body()))

    await store.save(agent)

    assert await store.get(agent.id) == agent
    assert [listed.id for listed in await store.list()] == [agent.id]
    assert await store.delete(agent.id) is True
    assert await store.list() == []


async def test_appointments_list_soonest_first_and_delete_with_agent(redis: Redis) -> None:
    store = RedisAppointmentStore(redis)
    body = {"agent_id": "agt_1", "contact_name": "Priya", "reason": "Cleaning"}
    later = Appointment.create(CreateAppointmentRequest.model_validate({**body, "date": "2027-01-02", "time": "09:00"}))
    sooner = Appointment.create(
        CreateAppointmentRequest.model_validate({**body, "date": "2026-12-22", "time": "16:00"})
    )

    await store.save(later)
    await store.save(sooner)

    assert [item.id for item in await store.list_for_agent("agt_1")] == [sooner.id, later.id]
    assert await store.delete_for_agent("agt_1") == 2
    assert await store.list_for_agent("agt_1") == []
