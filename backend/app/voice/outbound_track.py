import asyncio
import time
from fractions import Fraction

import av
import numpy as np
from aiortc import MediaStreamTrack
from aiortc.mediastreams import MediaStreamError

from app.voice.audio import BYTES_PER_SAMPLE, CALL_RATE

FRAME_MS = 20
FRAME_SAMPLES = CALL_RATE * FRAME_MS // 1000
FRAME_BYTES = FRAME_SAMPLES * BYTES_PER_SAMPLE


class AgentVoiceTrack(MediaStreamTrack):  # type: ignore[misc]
    """The agent's voice, as the audio track sent to the browser. Queued speech is sent in real time in 20 ms frames,
    and silence in between, so the call stays open. `clear` drops what has not been sent, which is how barge-in
    stops the agent mid-sentence."""

    kind = "audio"

    def __init__(self) -> None:
        super().__init__()
        self._queued = bytearray()
        self._started: float | None = None
        self._sent_samples = 0

    @property
    def speaking(self) -> bool:
        return bool(self._queued)

    def say(self, pcm: bytes) -> None:
        """Queue mono signed 16-bit PCM at 48 kHz."""
        self._queued += pcm

    def clear(self) -> None:
        self._queued.clear()

    async def drained(self) -> None:
        """Returns once everything queued has been sent, that is, heard."""
        while self._queued:  # noqa: ASYNC110 - the queue is drained by recv(), frame by frame
            await asyncio.sleep(FRAME_MS / 1000)

    async def recv(self) -> av.AudioFrame:
        if self.readyState != "live":
            raise MediaStreamError
        await self._wait_for_next_frame()
        chunk = bytes(self._queued[:FRAME_BYTES]).ljust(FRAME_BYTES, b"\x00")
        del self._queued[:FRAME_BYTES]
        frame = av.AudioFrame.from_ndarray(
            np.frombuffer(chunk, dtype="<i2").reshape(1, -1), format="s16", layout="mono"
        )
        frame.sample_rate = CALL_RATE
        frame.pts = self._sent_samples
        frame.time_base = Fraction(1, CALL_RATE)
        self._sent_samples += FRAME_SAMPLES
        return frame

    async def _wait_for_next_frame(self) -> None:
        if self._started is None:
            self._started = time.monotonic()
            return
        due = self._started + self._sent_samples / CALL_RATE
        await asyncio.sleep(max(0.0, due - time.monotonic()))
