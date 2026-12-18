import asyncio
import logging
from dataclasses import dataclass

from app.speech.errors import SpeechError
from app.speech.stt import Transcriber

logger = logging.getLogger("voice_chat.voice")


@dataclass
class Draft:
    """A transcript started during the person's pause, from their speech up to the pause."""

    pcm: bytes
    transcript: "asyncio.Task[str]"

    def covers(self, pcm: bytes, max_tail_bytes: int) -> bool:
        """Whether the finished turn is this draft plus only the rest of the pause (no new words)."""
        return pcm.startswith(self.pcm) and len(pcm) - len(self.pcm) <= max_tail_bytes

    async def text(self) -> str:
        """The draft's words, or an empty string if it failed or was cancelled."""
        try:
            return (await self.transcript).strip()
        except (SpeechError, asyncio.CancelledError):
            return ""


class DraftTranscriber:
    """Transcribes what was said so far while a pause runs out. If the person is done, the text is ready (or nearly)
    when they are; if they carry on, the draft is dropped."""

    def __init__(self, transcriber: Transcriber) -> None:
        self._transcriber = transcriber
        self._draft: Draft | None = None

    def start(self, pcm: bytes) -> None:
        """Replaces any earlier draft with a transcript of `pcm`."""
        self.drop()
        logger.debug("Draft transcript started: %d bytes", len(pcm))
        transcript = asyncio.create_task(self._transcriber.transcribe(pcm))
        transcript.add_done_callback(_ignore_outcome)
        self._draft = Draft(pcm, transcript)

    def take(self) -> Draft | None:
        """Hands over the current draft, leaving none behind."""
        draft, self._draft = self._draft, None
        return draft

    def drop(self) -> None:
        """Forgets the current draft and stops its transcription."""
        draft = self.take()
        if draft is not None and not draft.transcript.done():
            logger.debug("Draft transcript dropped")
            draft.transcript.cancel()


def _ignore_outcome(task: "asyncio.Task[str]") -> None:
    """Marks a draft's failure as seen, so a draft nobody used does not log as an unretrieved exception."""
    if not task.cancelled():
        task.exception()
