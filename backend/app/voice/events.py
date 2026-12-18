"""What a call tells the browser over the data channel, one JSON object each. `frontend/src/types` mirrors these."""

import uuid
from collections.abc import Callable
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class CallState(StrEnum):
    LISTENING = "listening"
    HEARING = "hearing"
    THINKING = "thinking"
    SPEAKING = "speaking"


class StateEvent(BaseModel):
    type: Literal["state"] = "state"
    state: CallState


class TranscriptEvent(BaseModel):
    type: Literal["transcript"] = "transcript"
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    sender: Literal["contact", "agent"]
    text: str


class ToolResultEvent(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    name: str
    result: dict[str, Any]


class InterruptedEvent(BaseModel):
    type: Literal["interrupted"] = "interrupted"


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    message: str


CallEvent = StateEvent | TranscriptEvent | ToolResultEvent | InterruptedEvent | ErrorEvent
Emit = Callable[[CallEvent], None]
