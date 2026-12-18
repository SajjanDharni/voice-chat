"""The chat WebSocket's messages, one JSON object each. `frontend/src/types/protocol.ts` mirrors these."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter

MAX_MESSAGE_CHARACTERS = 4_000


class UserMessage(BaseModel):
    type: Literal["user_message"]
    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARACTERS)


class Cancel(BaseModel):
    type: Literal["cancel"]


class Ping(BaseModel):
    type: Literal["ping"]


ClientMessage = Annotated[UserMessage | Cancel | Ping, Field(discriminator="type")]
client_message = TypeAdapter[UserMessage | Cancel | Ping](ClientMessage)


class SessionStarted(BaseModel):
    type: Literal["session"] = "session"
    session_id: str
    agent_id: str


class AssistantDelta(BaseModel):
    type: Literal["assistant_delta"] = "assistant_delta"
    reply_to: str
    text: str


class ToolCallStarted(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    reply_to: str
    name: str
    args: dict[str, Any]


class ToolCallResult(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    reply_to: str
    name: str
    result: dict[str, Any]


class Status(BaseModel):
    """What the agent is doing for this reply: `thinking` (waiting on the model), `using_tool` (`tool` names it) or
    `writing` (the reply's text is streaming). Cleared by `assistant_done`."""

    type: Literal["status"] = "status"
    reply_to: str
    state: Literal["thinking", "using_tool", "writing"]
    tool: str | None = None


class AssistantDone(BaseModel):
    type: Literal["assistant_done"] = "assistant_done"
    reply_to: str
    cancelled: bool = False


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    message: str
    reply_to: str | None = None


class Pong(BaseModel):
    type: Literal["pong"] = "pong"


ServerMessage = (
    SessionStarted | Status | AssistantDelta | ToolCallStarted | ToolCallResult | AssistantDone | ErrorMessage | Pong
)
