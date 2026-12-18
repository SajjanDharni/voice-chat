"""A real WebRTC call between two aiortc peers in one process: a 'browser' peer sends a spoken question, and the
backend hears it, has the (scripted) agent reply and speaks back, reporting it all on the data channel."""

import asyncio
import json
from fractions import Fraction
from typing import Any

import av
import numpy as np
from aiortc import MediaStreamTrack, RTCPeerConnection, RTCSessionDescription
from langchain_core.messages import AIMessage

from tests.audio_fixtures import silence, tone
from tests.conftest import Harness

RATE = 48_000
FRAME_SAMPLES = 960  # 20 ms


class SpokenQuestion(MediaStreamTrack):  # type: ignore[misc]
    """A microphone that is quiet for a moment, says something (a tone), then stays quiet."""

    kind = "audio"

    def __init__(self) -> None:
        super().__init__()
        self._audio = silence(600, RATE) + tone(800, rate=RATE) + silence(60_000, RATE)
        self._sent = 0

    async def recv(self) -> av.AudioFrame:
        await asyncio.sleep(0.02)
        start = self._sent * 2
        chunk = self._audio[start : start + FRAME_SAMPLES * 2].ljust(FRAME_SAMPLES * 2, b"\x00")
        frame = av.AudioFrame.from_ndarray(
            np.frombuffer(chunk, dtype="<i2").reshape(1, -1), format="s16", layout="mono"
        )
        frame.sample_rate, frame.pts, frame.time_base = RATE, self._sent, Fraction(1, RATE)
        self._sent += FRAME_SAMPLES
        return frame


async def test_a_call_greets_hears_and_answers() -> None:
    harness = Harness([AIMessage(content="Hi Priya, this is Maya."), AIMessage(content="You are on the Premium plan.")])
    harness.transcriber.texts = ["What plan am I on?"]
    agent = await harness.create_agent()
    browser = RTCPeerConnection()
    events: list[dict[str, Any]] = []
    answered = asyncio.Event()
    channel = browser.createDataChannel("events")

    @channel.on("message")  # type: ignore[untyped-decorator]
    def on_message(message: str) -> None:
        event = json.loads(message)
        events.append(event)
        if event["type"] == "transcript" and event["text"] == "You are on the Premium plan.":
            answered.set()

    browser.addTrack(SpokenQuestion())
    await browser.setLocalDescription(await browser.createOffer())
    response = await harness.client.post(
        "/api/voice/offer",
        json={"sdp": browser.localDescription.sdp, "type": "offer", "agent_id": agent["id"]},
    )
    assert response.status_code == 200, response.text
    await browser.setRemoteDescription(RTCSessionDescription(**{k: response.json()[k] for k in ("sdp", "type")}))

    try:
        await asyncio.wait_for(answered.wait(), 20)
    finally:
        await browser.close()
        await harness.container.calls.close_all()
        await harness.client.aclose()

    transcripts = [(event["sender"], event["text"]) for event in events if event["type"] == "transcript"]
    assert transcripts == [
        ("agent", "Hi Priya, this is Maya."),
        ("contact", "What plan am I on?"),
        ("agent", "You are on the Premium plan."),
    ]
    assert harness.speaker.spoken == ["Hi Priya, this is Maya.", "You are on the Premium plan."]


async def test_an_offer_for_an_unknown_agent_is_404(harness: Harness) -> None:
    response = await harness.client.post("/api/voice/offer", json={"sdp": "v=0", "type": "offer", "agent_id": "agt_x"})

    assert response.status_code == 404
