import logging
from typing import Protocol

import aiohttp
from livekit import rtc
from livekit.agents import APIConnectionError, APIError, APIStatusError, inference, stt

from app.settings import Settings
from app.speech.errors import SpeechError

logger = logging.getLogger("voice_chat.speech")

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2
FRAME_SAMPLES = SAMPLE_RATE // 10  # 100 ms frames


class Transcriber(Protocol):
    async def transcribe(self, pcm: bytes) -> str:
        """What was said in 16 kHz mono signed 16-bit PCM."""
        ...


class LiveKitTranscriber:
    """Speech-to-text through LiveKit Inference (a hosted model such as Deepgram Nova 3). The audio of one
    turn is streamed in and the final transcripts are joined."""

    def __init__(self, settings: Settings, session: aiohttp.ClientSession) -> None:
        self._settings = settings
        self._session = session

    async def transcribe(self, pcm: bytes) -> str:
        if not pcm:
            return ""
        require_keys(self._settings)
        engine = inference.STT(
            model=self._settings.livekit_stt_model,
            sample_rate=SAMPLE_RATE,
            api_key=self._settings.livekit_api_key,
            api_secret=self._settings.livekit_api_secret,
            http_session=self._session,
        )
        stream = engine.stream()
        try:
            for frame in _frames(pcm):
                stream.push_frame(frame)
            stream.end_input()
            texts = [
                event.alternatives[0].text.strip()
                async for event in stream
                if event.type == stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives
            ]
        except APIError as error:
            raise SpeechError(_describe(error, "Speech recognition")) from error
        finally:
            await stream.aclose()
            await engine.aclose()
        return " ".join(text for text in texts if text)


def _frames(pcm: bytes) -> list[rtc.AudioFrame]:
    step = FRAME_SAMPLES * BYTES_PER_SAMPLE
    chunks = [pcm[start : start + step] for start in range(0, len(pcm), step)]
    return [rtc.AudioFrame(chunk, SAMPLE_RATE, 1, len(chunk) // BYTES_PER_SAMPLE) for chunk in chunks]


def _describe(error: APIError, what: str) -> str:
    logger.error("%s failed: %s", what, error)
    if isinstance(error, APIStatusError) and error.status_code in (401, 403):
        return f"{what} rejected the LiveKit keys. Check LIVEKIT_API_KEY and LIVEKIT_API_SECRET."
    if isinstance(error, APIConnectionError):
        return f"{what} is unreachable."
    return f"{what} failed."


def require_keys(settings: Settings) -> None:
    if not (settings.livekit_api_key and settings.livekit_api_secret):
        raise SpeechError("Voice needs LiveKit keys: set LIVEKIT_API_KEY and LIVEKIT_API_SECRET in .env.")
