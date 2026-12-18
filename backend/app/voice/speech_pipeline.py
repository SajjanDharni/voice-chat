import asyncio
import logging
from collections.abc import Callable
from contextlib import aclosing

from app.speech.tts import Speaker
from app.voice.audio import resample
from app.voice.outbound_track import AgentVoiceTrack

logger = logging.getLogger("voice_chat.voice")

# Sentences turned into speech at the same time. Later ones are made while an earlier one plays, so there is no gap
# between sentences; they are still played in order.
MAX_PARALLEL_SPEECH = 3


class SpeechPipeline:
    """Turns the sentences of one reply into speech and plays them on the agent's voice track, in order.

    Both stages run as tasks in the caller's `TaskGroup`, so a failure here stops the rest of the turn too.
    """

    def __init__(self, speaker: Speaker, outbound: AgentVoiceTrack, on_first_audio: Callable[[], None]) -> None:
        self._speaker = speaker
        self._outbound = outbound
        self._on_first_audio = on_first_audio
        # Each entry is one sentence's audio, filled by its own task; the bound limits how far ahead speech is made.
        self._speech: asyncio.Queue[asyncio.Queue[bytes | None] | None] = asyncio.Queue(maxsize=MAX_PARALLEL_SPEECH)
        self._started_playing = False

    def start(self, group: asyncio.TaskGroup, sentences: "asyncio.Queue[str | None]") -> None:
        """Begins speaking sentences as they arrive; `None` on the queue marks the end of the reply."""
        group.create_task(self._synthesize_ahead(group, sentences))
        group.create_task(self._play())

    async def _synthesize_ahead(self, group: asyncio.TaskGroup, sentences: "asyncio.Queue[str | None]") -> None:
        while (sentence := await sentences.get()) is not None:
            logger.debug("Synthesizing sentence of %d characters", len(sentence))
            audio: asyncio.Queue[bytes | None] = asyncio.Queue()
            group.create_task(self._synthesize(sentence, audio))
            await self._speech.put(audio)
        await self._speech.put(None)

    async def _synthesize(self, sentence: str, audio: "asyncio.Queue[bytes | None]") -> None:
        try:
            async with aclosing(self._speaker.stream(sentence)) as chunks:
                async for pcm in chunks:
                    audio.put_nowait(pcm)
        finally:
            audio.put_nowait(None)

    async def _play(self) -> None:
        while (audio := await self._speech.get()) is not None:
            while (pcm := await audio.get()) is not None:
                self._note_first_audio()
                self._outbound.say(resample(pcm, self._speaker.sample_rate))

    def _note_first_audio(self) -> None:
        if not self._started_playing:
            self._started_playing = True
            self._on_first_audio()
