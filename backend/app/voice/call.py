import asyncio
import logging
from dataclasses import dataclass

from aiortc import MediaStreamTrack
from aiortc.mediastreams import MediaStreamError

from app.agent.errors import describe_model_error
from app.agent.runner import AgentRunner
from app.agents.models import AgentDefinition
from app.speech.errors import SpeechError
from app.speech.stt import Transcriber
from app.speech.tts import Speaker
from app.voice.audio import BYTES_PER_SAMPLE, RECOGNITION_RATE, MicDownsampler
from app.voice.draft_transcript import Draft, DraftTranscriber
from app.voice.events import CallState, Emit, ErrorEvent, InterruptedEvent, StateEvent, TranscriptEvent
from app.voice.outbound_track import AgentVoiceTrack
from app.voice.reply_writer import ReplyWriter
from app.voice.speech_pipeline import SpeechPipeline
from app.voice.turn_clock import TurnClock
from app.voice.turn_detector import LoudnessTurnDetector, Noise, Pause, SpeechStarted, Turn, TurnEvent

logger = logging.getLogger("voice_chat.voice")

# Stands in for the person's first words, so the agent speaks first when the call connects.
GREETING_CUE = "[The call has just connected. Greet the person by name in one short sentence.]"


@dataclass(frozen=True)
class CallSettings:
    speech_threshold: int
    end_of_speech_ms: int


class VoiceCall:
    """One live call with an agent: listens to the person's audio, and each time they finish a turn, transcribes it,
    has the agent reply, and speaks the reply sentence by sentence as it is written. Speaking over the agent stops it.

    Everything that happens is reported through `emit` as typed events (see `app.voice.events`).
    """

    def __init__(
        self,
        session_id: str,
        agent: AgentDefinition,
        runner: AgentRunner,
        transcriber: Transcriber,
        speaker: Speaker,
        outbound: AgentVoiceTrack,
        emit: Emit,
        settings: CallSettings,
    ) -> None:
        self.session_id = session_id
        self._agent = agent
        self._runner = runner
        self._transcriber = transcriber
        self._speaker = speaker
        self._outbound = outbound
        self._emit = emit
        self._settings = settings
        self._drafts = DraftTranscriber(transcriber)
        self._reply: asyncio.Task[None] | None = None
        self._state: CallState | None = None

    async def listen(self, track: MediaStreamTrack) -> None:
        """Runs until the person's audio track ends."""
        converter = MicDownsampler()
        detector = LoudnessTurnDetector(self._settings.speech_threshold, self._settings.end_of_speech_ms)
        if self._reply is None:
            self._set_state(CallState.LISTENING)
        logger.info("Call listening: session=%s agent=%s", self.session_id, self._agent.id)
        try:
            while True:
                frame = await track.recv()
                for event in detector.feed(converter.convert(frame)):
                    await self.handle(event)
        except MediaStreamError:
            pass
        finally:
            await self.close()
            logger.info("Call ended: session=%s", self.session_id)

    def greet(self) -> None:
        """Has the agent speak first, without waiting for the person."""
        logger.info("Call greeting: session=%s", self.session_id)
        self._set_state(CallState.THINKING)
        self._reply = asyncio.create_task(self._reply_and_speak(GREETING_CUE, TurnClock(), show_prompt=False))

    async def handle(self, event: TurnEvent) -> None:
        """Reacts to what the turn detector heard in the person's audio."""
        if isinstance(event, SpeechStarted):
            self._drafts.drop()
            await self._interrupt()
            self._set_state(CallState.HEARING)
        elif isinstance(event, Pause):
            self._drafts.start(event.pcm)
        elif isinstance(event, Turn):
            self._set_state(CallState.THINKING)
            self._reply = asyncio.create_task(self._respond(event.pcm, self._drafts.take()))
        elif isinstance(event, Noise):
            self._set_state(CallState.LISTENING)

    async def close(self) -> None:
        """Ends the call's work: drops any draft and stops the reply in progress."""
        self._drafts.drop()
        await self._stop_reply()

    async def _respond(self, pcm: bytes, draft: Draft | None) -> None:
        timings = TurnClock()
        heard = await self._hear(pcm, draft, timings)
        timings.mark("heard")
        if not heard:
            logger.info("Call turn heard nothing: session=%s", self.session_id)
            self._set_state(CallState.LISTENING)
            return
        await self._reply_and_speak(heard, timings, show_prompt=True)

    async def _reply_and_speak(self, prompt: str, timings: TurnClock, show_prompt: bool) -> None:
        if show_prompt:
            self._emit(TranscriptEvent(sender="contact", text=prompt))
        writer = ReplyWriter(self._runner, self._agent, self.session_id, self._emit, timings)
        await self._speak_reply(writer, prompt, timings)
        if writer.text:
            self._emit(TranscriptEvent(sender="agent", text=writer.text))
        logger.info("Call turn: session=%s %s", self.session_id, timings.summary())
        self._set_state(CallState.LISTENING)

    async def _speak_reply(self, writer: ReplyWriter, prompt: str, timings: TurnClock) -> None:
        """Writes the reply and speaks it as it comes, reporting a failure on the call instead of raising."""
        sentences: asyncio.Queue[str | None] = asyncio.Queue()
        pipeline = SpeechPipeline(self._speaker, self._outbound, lambda: self._on_first_audio(timings))
        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(writer.write(prompt, sentences))
                pipeline.start(group, sentences)
            await self._outbound.drained()
        except* SpeechError as errors:
            logger.warning("Call speech failed: session=%s error=%s", self.session_id, errors.exceptions[0])
            self._emit(ErrorEvent(message=str(errors.exceptions[0])))
        except* Exception as errors:
            self._report_reply_failure(errors.exceptions[0])

    def _on_first_audio(self, timings: TurnClock) -> None:
        timings.mark("first_audio")
        self._set_state(CallState.SPEAKING)

    def _report_reply_failure(self, error: Exception) -> None:
        described = describe_model_error(error)
        if described is None:
            logger.error("Call turn failed", exc_info=error)
        self._emit(ErrorEvent(message=described or "The reply failed."))

    async def _hear(self, pcm: bytes, draft: Draft | None, timings: TurnClock) -> str:
        """The words in the person's turn: from the draft if nothing new was said since, else a fresh transcript."""
        if draft is not None and draft.covers(pcm, self._max_draft_tail_bytes()):
            text = await draft.text()
            if text:
                timings.draft_used = True
                return text
        try:
            return (await self._transcriber.transcribe(pcm)).strip()
        except SpeechError as error:
            logger.warning("Call transcription failed: session=%s error=%s", self.session_id, error)
            self._emit(ErrorEvent(message=str(error)))
            return ""

    def _max_draft_tail_bytes(self) -> int:
        return self._settings.end_of_speech_ms * RECOGNITION_RATE * BYTES_PER_SAMPLE // 1000

    async def _interrupt(self) -> None:
        if (self._reply is None or self._reply.done()) and not self._outbound.speaking:
            return
        await self._stop_reply()
        logger.info("Call reply interrupted: session=%s", self.session_id)
        self._emit(InterruptedEvent())

    async def _stop_reply(self) -> None:
        reply, self._reply = self._reply, None
        if reply is not None and not reply.done():
            reply.cancel()
            await asyncio.gather(reply, return_exceptions=True)
        self._outbound.clear()

    def _set_state(self, state: CallState) -> None:
        if state != self._state:
            self._state = state
            self._emit(StateEvent(state=state))
