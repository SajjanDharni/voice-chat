from typing import Any

import pytest

from tests.conftest import Harness


def appointment(owner: str, **overrides: Any) -> dict[str, Any]:
    body = {
        "agent_id": owner,
        "contact_name": "Priya Shah",
        "date": "2026-12-22",
        "time": "10:00",
        "reason": "Cleaning",
    }
    return {**body, **overrides}


async def test_appointments_list_soonest_first_per_agent(harness: Harness) -> None:
    agent, other = await harness.create_agent(), await harness.create_agent(name="Other")
    later = (await harness.client.post("/api/appointments", json=appointment(agent["id"], date="2027-01-05"))).json()
    sooner = (await harness.client.post("/api/appointments", json=appointment(agent["id"], time="09:15"))).json()
    await harness.client.post("/api/appointments", json=appointment(other["id"]))

    listed = (await harness.client.get(f"/api/appointments?agent_id={agent['id']}")).json()

    assert [item["id"] for item in listed] == [sooner["id"], later["id"]]
    assert listed[0]["time"] == "09:15:00"


async def test_an_unknown_agent_cannot_book(harness: Harness) -> None:
    response = await harness.client.post("/api/appointments", json=appointment("agt_missing"))

    assert response.status_code == 404


@pytest.mark.parametrize(
    "overrides",
    [{"date": "22/12/2026"}, {"time": "2pm"}, {"reason": ""}, {"reason": "x" * 201}, {"agent_id": ""}],
)
async def test_bad_appointments_are_422(harness: Harness, overrides: dict[str, Any]) -> None:
    agent = await harness.create_agent()

    response = await harness.client.post("/api/appointments", json=appointment(agent["id"], **overrides))

    assert response.status_code == 422


async def test_listing_needs_an_agent_id(harness: Harness) -> None:
    assert (await harness.client.get("/api/appointments")).status_code == 422
