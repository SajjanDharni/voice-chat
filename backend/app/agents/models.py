import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

MAX_CONTACT_BYTES = 32_000
MAX_CONTACT_DEPTH = 5


def new_agent_id() -> str:
    return f"agt_{uuid.uuid4().hex[:12]}"


def _depth(value: Any) -> int:
    if isinstance(value, dict):
        return 1 + max((_depth(item) for item in value.values()), default=0)
    if isinstance(value, list):
        return 1 + max((_depth(item) for item in value), default=0)
    return 0


def contact_name(contact: dict[str, Any]) -> str:
    """The contact's name when the JSON has one, for lists and appointments."""
    name = contact.get("name")
    return name.strip() if isinstance(name, str) and name.strip() else "Unknown contact"


class CreateAgentRequest(BaseModel):
    """What the New agent form sends: a name, the agent's own system prompt and the contact it talks to."""

    name: str = Field(min_length=1, max_length=60)
    system_prompt: str = Field(min_length=1, max_length=8_000)
    contact: dict[str, Any]

    @field_validator("name", "system_prompt")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("contact")
    @classmethod
    def contact_within_limits(cls, contact: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(contact).encode()) > MAX_CONTACT_BYTES:
            raise ValueError(f"must be at most {MAX_CONTACT_BYTES // 1000} KB of JSON")
        if _depth(contact) > MAX_CONTACT_DEPTH:
            raise ValueError(f"must be nested at most {MAX_CONTACT_DEPTH} levels deep")
        return contact


class AgentDefinition(CreateAgentRequest):
    """An agent as stored: the request plus its id and creation time."""

    id: str
    created_at: datetime

    @classmethod
    def create(cls, request: CreateAgentRequest) -> "AgentDefinition":
        return cls(id=new_agent_id(), created_at=datetime.now(UTC), **request.model_dump())

    def summary(self) -> "AgentSummary":
        return AgentSummary(
            id=self.id, name=self.name, contact_name=contact_name(self.contact), created_at=self.created_at
        )


class AgentSummary(BaseModel):
    """An agent as listed in the dropdown."""

    id: str
    name: str
    contact_name: str
    created_at: datetime


class PromptPreview(BaseModel):
    system_prompt: str
