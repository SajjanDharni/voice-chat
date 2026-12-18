from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, tool
from pydantic import ValidationError

from app.agents.models import AgentDefinition, contact_name
from app.appointments.models import AppointmentDetails

Clock = Callable[[], datetime]

SCHEDULE_DESCRIPTION = (
    "Book an appointment for the person you are talking to. Call it only after they have confirmed the date, time "
    "and reason. date is YYYY-MM-DD, time is 24-hour HH:MM, reason is a few words."
)


def agent_from_config(config: RunnableConfig) -> AgentDefinition:
    agent = (config.get("configurable") or {}).get("agent")
    if not isinstance(agent, AgentDefinition):
        raise RuntimeError("The run config carries no agent.")
    return agent


def build_schedule_tool(client: httpx.AsyncClient, clock: Clock) -> BaseTool:
    """The agent's one tool. The model supplies only date, time and reason; the agent and contact come from the run
    config, so it can book only for the agent it is. The booking is made through the backend's own appointments API,
    the same one the UI reads."""

    @tool("schedule_appointment", description=SCHEDULE_DESCRIPTION)
    async def schedule_appointment(date: str, time: str, reason: str, config: RunnableConfig) -> dict[str, Any]:
        try:
            details = AppointmentDetails.model_validate({"date": date, "time": time, "reason": reason})
        except ValidationError as error:
            return _error(_first_problem(error))
        if details.starts_at() <= clock().replace(tzinfo=None):
            return _error("That date and time is in the past. Ask for a time in the future.")
        agent = agent_from_config(config)
        payload = {**details.model_dump(mode="json"), "agent_id": agent.id, "contact_name": contact_name(agent.contact)}
        try:
            response = await client.post("/api/appointments", json=payload)
        except httpx.HTTPError:
            return _error("The booking system could not be reached. Apologise and suggest trying again shortly.")
        if response.status_code != 201:
            return _error(f"The booking system refused it (status {response.status_code}).")
        booked = response.json()
        return {"status": "booked", **{key: booked[key] for key in ("id", "date", "time", "reason")}}

    return schedule_appointment


def _error(message: str) -> dict[str, Any]:
    return {"status": "error", "message": message}


def _first_problem(error: ValidationError) -> str:
    problem = error.errors()[0]
    field = ".".join(str(part) for part in problem["loc"])
    return f"Invalid {field}: {problem['msg']}."
