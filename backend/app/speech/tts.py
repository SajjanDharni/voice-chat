import re
from collections.abc import AsyncGenerator
from typing import Protocol

import aiohttp
from livekit.agents import APIError, inference
from livekit.agents.types import NOT_GIVEN

from app.settings import Settings
from app.speech.errors import SpeechError
from app.speech.stt import _describe, require_keys

OUTPUT_SAMPLE_RATE = 24_000
# Text in [square] or <angle> brackets is read as a tag (a pause, an emotion), not as words.
TAG = re.compile(r"\[[^\]]*\]|<[^>]*>")


def is_speakable(text: str) -> bool:
    """Whether there is anything to say: a letter or digit outside any tag. Text with none is skipped, because the
    speech service fails on it and one such piece must not stop the rest of a reply."""
    return any(character.isalnum() for character in TAG.sub(" ", text))


class Speaker(Protocol):
    sample_rate: int

    def stream(self, text: str) -> AsyncGenerator[bytes]:
        """The text spoken, as mono signed 16-bit PCM at `sample_rate`, in chunks as they are made."""
        ...


class LiveKitSpeaker:
    """Text-to-speech through LiveKit Inference (a hosted voice such as Cartesia Sonic 3)."""

    sample_rate = OUTPUT_SAMPLE_RATE

    def __init__(self, settings: Settings, session: aiohttp.ClientSession) -> None:
        self._settings = settings
        self._session = session
        self._engine: inference.TTS | None = None

    async def stream(self, text: str) -> AsyncGenerator[bytes]:
        if not is_speakable(text):
            return
        synthesis = self._get_engine().synthesize(text)
        try:
            async for chunk in synthesis:
                yield bytes(chunk.frame.data)
        except APIError as error:
            raise SpeechError(_describe(error, "Speech synthesis")) from error
        finally:
            await synthesis.aclose()

    def _get_engine(self) -> inference.TTS:
        """Made on first use, so the app starts (and chat works) without LiveKit keys."""
        if self._engine is None:
            require_keys(self._settings)
            self._engine = inference.TTS(
                model=self._settings.livekit_tts_model,
                voice=self._settings.livekit_tts_voice or NOT_GIVEN,
                encoding="pcm_s16le",
                sample_rate=OUTPUT_SAMPLE_RATE,
                api_key=self._settings.livekit_api_key,
                api_secret=self._settings.livekit_api_secret,
                http_session=self._session,
            )
        return self._engine
