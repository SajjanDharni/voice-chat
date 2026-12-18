import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from app.agent.graph import AGENT_NODE, TOOLS_NODE
from app.agents.models import AgentDefinition

# One user turn: the model may call a tool and answer, so a few graph steps are enough. Stops a model that loops.
RECURSION_LIMIT = 12


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCalled:
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class ToolFinished:
    name: str
    result: dict[str, Any]


ReplyEvent = TextDelta | ToolCalled | ToolFinished


class AgentRunner:
    """Runs one turn of a conversation and streams what happens: the reply's text as it is written, and each tool
    the agent calls with its result. Chat and voice both talk to the agent only through this."""

    def __init__(self, graph: CompiledStateGraph[Any]) -> None:
        self._graph = graph

    async def stream_reply(self, session_id: str, agent: AgentDefinition, text: str) -> AsyncGenerator[ReplyEvent]:
        config: RunnableConfig = {
            "configurable": {"thread_id": session_id, "agent": agent},
            "recursion_limit": RECURSION_LIMIT,
        }
        stream = self._graph.astream(
            {"messages": [HumanMessage(content=text)]}, config, stream_mode=["messages", "updates"]
        )
        async for mode, payload in stream:
            for event in _events(mode, payload):
                yield event

    async def reply(self, session_id: str, agent: AgentDefinition, text: str) -> str:
        """The whole reply as one string, for callers that do not stream."""
        parts = [
            event.text async for event in self.stream_reply(session_id, agent, text) if isinstance(event, TextDelta)
        ]
        return "".join(parts)


def _events(mode: str, payload: Any) -> list[ReplyEvent]:
    if mode == "messages":
        chunk, metadata = payload
        if metadata.get("langgraph_node") == AGENT_NODE and isinstance(chunk, AIMessageChunk) and chunk.text:
            return [TextDelta(chunk.text)]
        return []
    events: list[ReplyEvent] = []
    for node, update in (payload or {}).items():
        for message in (update or {}).get("messages", []):
            if node == AGENT_NODE and isinstance(message, AIMessage):
                events.extend(ToolCalled(call["name"], call["args"]) for call in message.tool_calls)
            elif node == TOOLS_NODE and isinstance(message, ToolMessage):
                events.append(ToolFinished(message.name or "tool", _tool_result(message)))
    return events


def _tool_result(message: ToolMessage) -> dict[str, Any]:
    content = message.content
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return {"status": "error" if message.status == "error" else "done", "message": content}
        if isinstance(parsed, dict):
            return parsed
    return {"status": "done", "message": str(content)}
