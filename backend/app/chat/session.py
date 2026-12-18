import asyncio
import logging
from collections.abc import Awaitable, Callable

from pydantic import BaseModel

from app.agent.errors import describe_model_error
from app.agent.runner import AgentRunner, TextDelta, ToolCalled, ToolFinished
from app.agents.models import AgentDefinition
from app.chat.protocol import (
    AssistantDelta,
    AssistantDone,
    Cancel,
    ErrorMessage,
    Ping,
    Pong,
    Status,
    ToolCallResult,
    ToolCallStarted,
    UserMessage,
)

logger = logging.getLogger("voice_chat.chat")

Send = Callable[[BaseModel], Awaitable[None]]


class ChatSession:
    """One chat on one socket: runs a turn per user message, one at a time, streaming the reply back. A message sent
    while a reply is being written is refused; `cancel` stops the reply in progress."""

    def __init__(self, session_id: str, agent: AgentDefinition, runner: AgentRunner, send: Send) -> None:
        self.session_id = session_id
        self._agent = agent
        self._runner = runner
        self._send = send
        self._turn: asyncio.Task[None] | None = None
        self._turn_id: str | None = None

    async def handle(self, message: UserMessage | Cancel | Ping) -> None:
        if isinstance(message, Ping):
            await self._send(Pong())
        elif isinstance(message, Cancel):
            await self.cancel()
        elif self.busy:
            await self._send(ErrorMessage(message="Still replying. Wait, or cancel first.", reply_to=message.id))
        else:
            self._turn_id = message.id
            logger.info("Chat turn started: session=%s message=%s", self.session_id, message.id)
            self._turn = asyncio.create_task(self._run_turn(message))

    @property
    def busy(self) -> bool:
        return self._turn is not None and not self._turn.done()

    async def cancel(self) -> None:
        turn, turn_id = self._turn, self._turn_id
        if turn is None or turn.done() or turn_id is None:
            return
        turn.cancel()
        await asyncio.gather(turn, return_exceptions=True)
        logger.info("Chat turn cancelled: session=%s message=%s", self.session_id, turn_id)
        await self._send(AssistantDone(reply_to=turn_id, cancelled=True))

    async def close(self) -> None:
        if self._turn is not None and not self._turn.done():
            self._turn.cancel()
            await asyncio.gather(self._turn, return_exceptions=True)

    async def _run_turn(self, message: UserMessage) -> None:
        writing = False
        try:
            await self._send(Status(reply_to=message.id, state="thinking"))
            async for event in self._runner.stream_reply(self.session_id, self._agent, message.text):
                if isinstance(event, TextDelta):
                    if not writing:
                        writing = True
                        await self._send(Status(reply_to=message.id, state="writing"))
                    await self._send(AssistantDelta(reply_to=message.id, text=event.text))
                elif isinstance(event, ToolCalled):
                    writing = False
                    await self._send(Status(reply_to=message.id, state="using_tool", tool=event.name))
                    await self._send(ToolCallStarted(reply_to=message.id, name=event.name, args=event.args))
                elif isinstance(event, ToolFinished):
                    await self._send(ToolCallResult(reply_to=message.id, name=event.name, result=event.result))
                    await self._send(Status(reply_to=message.id, state="thinking"))
        except Exception as error:
            described = describe_model_error(error)
            if described is None:
                logger.exception("Chat turn failed")
            else:
                logger.warning("Chat turn failed: %s", error)
            await self._send(ErrorMessage(message=described or "The reply failed.", reply_to=message.id))
        logger.info("Chat turn finished: session=%s message=%s", self.session_id, message.id)
        await self._send(AssistantDone(reply_to=message.id))
