import asyncio
import uuid

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError

from app.agents.service import AgentNotFound
from app.chat.protocol import ErrorMessage, SessionStarted, client_message
from app.chat.session import ChatSession
from app.container import Container, get_socket_container

router = APIRouter()


@router.websocket("/ws/chat")
async def chat(
    websocket: WebSocket,
    agent_id: str = Query(min_length=1),
    container: Container = Depends(get_socket_container),
) -> None:
    """Chat with an agent. The first message is `session`; then each `user_message` is answered with streamed
    `assistant_delta`s, any `tool_call` / `tool_result`, and `assistant_done`."""
    await websocket.accept()
    try:
        agent = await container.agents.get(agent_id)
    except (AgentNotFound, RedisError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unknown agent.")
        return

    send_lock = asyncio.Lock()

    async def send(message: BaseModel) -> None:
        async with send_lock:
            await websocket.send_text(message.model_dump_json())

    session = ChatSession(uuid.uuid4().hex, agent, container.runner, send)

    async def close_for(reason: str) -> None:
        await session.close()
        await send(ErrorMessage(message=reason))
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=reason)

    unregister = container.sessions.register(agent.id, close_for)
    await send(SessionStarted(session_id=session.session_id, agent_id=agent.id))
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = client_message.validate_json(raw)
            except ValidationError:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid message.")
                return
            await session.handle(message)
    except (WebSocketDisconnect, RuntimeError):
        pass  # the browser went away, or the socket was closed because the agent was deleted
    finally:
        unregister()
        await session.close()
