import asyncio
from collections.abc import AsyncGenerator
from typing import Any

from app.agent.runner import AgentRunner, ReplyEvent, TextDelta, ToolFinished
from app.agents.models import AgentDefinition, CreateAgentRequest
from app.speech.errors import SpeechError
from app.voice.call import GREETING_CUE, CallSettings, VoiceCall
from app.voice.outbound_track import AgentVoiceTrack
from app.voice.turn_detector import Pause, SpeechStarted, Turn
from tests.conftest import agent_body
from tests.fakes import FakeSpeaker, FakeTranscriber


class InstantTrack(AgentVoiceTrack):
    """The agent's voice track, without waiting for real-time playback."""

    async def drained(self) -> None:
        return None


class StubRunner(AgentRunner):
    def __init__(self, replies: list[list[ReplyEvent]], hang: bool = False) -> None:
        self.replies, self.prompts, self.hang = replies, [], hang

    async def stream_reply(self, session_id: str, agent: AgentDefinition, text: str) -> AsyncGenerator[ReplyEvent]:
        self.prompts.append(text)
        for event in self.replies.pop(0) if self.replies else []:
            yield event
            await asyncio.sleep(0)
        if self.hang:
            await asyncio.Event().wait()


class Call:
    def __init__(self, replies: list[list[ReplyEvent]], heard: list[str], hang: bool = False) -> None:
        self.events: list[dict[str, Any]] = []
        self.runner = StubRunner(replies, hang)
        self.transcriber = FakeTranscriber(heard)
        self.speaker = FakeSpeaker()
        self.track = InstantTrack()
        agent = AgentDefinition.create(CreateAgentRequest.model_validate(agent_body()))
        self.call = VoiceCall(
            "s1",
            agent,
            self.runner,
            self.transcriber,
            self.speaker,
            self.track,
            lambda event: self.events.append(event.model_dump(mode="json")),
            CallSettings(speech_threshold=500, end_of_speech_ms=700),
        )

    async def finish_reply(self) -> None:
        reply = self.call._reply
        assert reply is not None
        await asyncio.wait_for(reply, 2)

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [event for event in self.events if event["type"] == kind]


def words(text: str) -> list[ReplyEvent]:
    return [TextDelta(part) for part in text.split("|")]


async def test_a_turn_is_heard_answered_and_spoken_sentence_by_sentence() -> None:
    call = Call([words("Sure, I can book that.| What day suits you?")], heard=["Book me a cleaning"])

    await call.call.handle(SpeechStarted())
    await call.call.handle(Turn(b"\x01\x00" * 16_000))
    await call.finish_reply()

    assert call.runner.prompts == ["Book me a cleaning"]
    assert call.speaker.spoken == ["Sure, I can book that.", "What day suits you?"]
    assert [(event["sender"], event["text"]) for event in call.of("transcript")] == [
        ("contact", "Book me a cleaning"),
        ("agent", "Sure, I can book that. What day suits you?"),
    ]
    assert [event["state"] for event in call.of("state")] == ["hearing", "thinking", "speaking", "listening"]
    assert call.track.speaking  # the audio was queued on the agent's voice track


async def test_a_booking_on_a_call_is_reported_for_the_ui() -> None:
    booked = {"status": "booked", "id": "apt_1", "date": "2026-12-22", "time": "14:00:00", "reason": "Cleaning"}
    call = Call([[ToolFinished("schedule_appointment", booked), *words("Booked for the 22nd at 2pm.")]], heard=["Yes"])

    await call.call.handle(Turn(b"\x01\x00" * 16_000))
    await call.finish_reply()

    assert call.of("tool_result") == [{"type": "tool_result", "name": "schedule_appointment", "result": booked}]


async def test_speaking_over_the_agent_interrupts_it() -> None:
    call = Call([words("This is a long answer that goes on.")], heard=["Hi"], hang=True)

    await call.call.handle(Turn(b"\x01\x00" * 16_000))
    for _ in range(50):
        if call.speaker.spoken:
            break
        await asyncio.sleep(0)
    await call.call.handle(SpeechStarted())

    assert call.of("interrupted") == [{"type": "interrupted"}]
    assert not call.track.speaking
    assert call.call._reply is None


async def test_a_draft_from_the_pause_is_used_when_nothing_new_was_said() -> None:
    call = Call([words("Hello Priya.")], heard=["Hello"])
    speech = b"\x01\x00" * 8_000

    await call.call.handle(Pause(speech))
    await call.call.handle(Turn(speech + b"\x00\x00" * 1_000))
    await call.finish_reply()

    assert call.transcriber.heard == [speech]  # transcribed once, from the draft
    assert call.runner.prompts == ["Hello"]


async def test_nothing_heard_goes_back_to_listening_without_a_reply() -> None:
    call = Call([], heard=[""])

    await call.call.handle(Turn(b"\x01\x00" * 16_000))
    await call.finish_reply()

    assert call.runner.prompts == []
    assert call.of("state")[-1]["state"] == "listening"


async def test_the_agent_greets_first() -> None:
    call = Call([words("Hi Priya, this is Maya.")], heard=[])

    call.call.greet()
    await call.finish_reply()

    assert call.runner.prompts == [GREETING_CUE]
    assert [event["sender"] for event in call.of("transcript")] == ["agent"]


async def test_a_speech_failure_is_reported_on_the_call() -> None:
    call = Call([words("Hello there friend.")], heard=["Hi"])

    async def broken(text: str) -> AsyncGenerator[bytes]:
        raise SpeechError("Speech synthesis is unreachable.")
        yield b""

    call.speaker.stream = broken  # type: ignore[method-assign]
    await call.call.handle(Turn(b"\x01\x00" * 16_000))
    await call.finish_reply()

    assert call.of("error") == [{"type": "error", "message": "Speech synthesis is unreachable."}]
    assert call.of("state")[-1]["state"] == "listening"
