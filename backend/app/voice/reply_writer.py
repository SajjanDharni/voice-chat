import asyncio
from contextlib import aclosing

from app.agent.runner import AgentRunner, TextDelta, ToolFinished
from app.agents.models import AgentDefinition
from app.speech.sentences import SentenceSplitter
from app.voice.events import Emit, ToolResultEvent
from app.voice.turn_clock import TurnClock


class ReplyWriter:
    """Has the agent write one reply and hands it on a sentence at a time, so speech can start before it is finished.
    Tool results are reported as they come; the full text is kept in `text`."""

    def __init__(
        self,
        runner: AgentRunner,
        agent: AgentDefinition,
        session_id: str,
        emit: Emit,
        timings: TurnClock,
    ) -> None:
        self._runner = runner
        self._agent = agent
        self._session_id = session_id
        self._emit = emit
        self._timings = timings
        self._parts: list[str] = []

    @property
    def text(self) -> str:
        return "".join(self._parts).strip()

    async def write(self, prompt: str, sentences: "asyncio.Queue[str | None]") -> None:
        """Puts each finished sentence on the queue, then `None` to say the reply is over (even if it failed)."""
        splitter = SentenceSplitter()
        try:
            async with aclosing(self._runner.stream_reply(self._session_id, self._agent, prompt)) as events:
                async for event in events:
                    if isinstance(event, TextDelta):
                        self._on_text(event.text, splitter, sentences)
                    elif isinstance(event, ToolFinished):
                        self._emit(ToolResultEvent(name=event.name, result=event.result))
            for sentence in splitter.flush():
                sentences.put_nowait(sentence)
        finally:
            sentences.put_nowait(None)

    def _on_text(self, text: str, splitter: SentenceSplitter, sentences: "asyncio.Queue[str | None]") -> None:
        self._timings.mark("first_token")
        self._parts.append(text)
        for sentence in splitter.feed(text):
            sentences.put_nowait(sentence)
