from collections.abc import AsyncGenerator, AsyncIterator, Iterator, Sequence
from typing import Any

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult


class ScriptedChatModel(BaseChatModel):
    """A chat model that answers with the given messages in turn, so a test decides exactly when the agent calls a
    tool. Text replies stream word by word, like a real model. Every prompt it was sent is kept in `prompts`."""

    script: list[AIMessage]
    prompts: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _next(self, messages: list[BaseMessage]) -> AIMessage:
        self.prompts.append(messages)
        if not self.script:
            raise AssertionError("The scripted model was called more times than scripted.")
        return self.script.pop(0)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        raise NotImplementedError

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        message = self._next(messages)
        if message.tool_calls:
            chunk = AIMessageChunk(
                content=message.content,
                tool_call_chunks=[
                    {"name": call["name"], "args": _json(call["args"]), "id": call["id"], "index": index}
                    for index, call in enumerate(message.tool_calls)
                ],
            )
            yield ChatGenerationChunk(message=chunk)
            return
        words = str(message.content).split(" ")
        for index, word in enumerate(words):
            text = word if index == 0 else f" {word}"
            generation = ChatGenerationChunk(message=AIMessageChunk(content=text))
            if run_manager:
                await run_manager.on_llm_new_token(text, chunk=generation)
            yield generation


def tool_call(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}])


def _json(value: dict[str, Any]) -> str:
    import json

    return json.dumps(value)


class FakeTranscriber:
    """Hears whatever is queued in `texts`, one per call (empty when none are left)."""

    def __init__(self, texts: list[str] | None = None) -> None:
        self.texts = texts or []
        self.heard: list[bytes] = []

    async def transcribe(self, pcm: bytes) -> str:
        self.heard.append(pcm)
        return self.texts.pop(0) if self.texts else ""


class FakeSpeaker:
    """Speaks each sentence as a short burst of 24 kHz audio, and remembers what it said."""

    sample_rate = 24_000

    def __init__(self) -> None:
        self.spoken: list[str] = []

    async def stream(self, text: str) -> AsyncGenerator[bytes]:
        self.spoken.append(text)
        yield b"\x10\x00" * 480
