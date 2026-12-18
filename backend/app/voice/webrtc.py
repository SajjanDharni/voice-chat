import asyncio
import logging
import uuid
from collections.abc import Callable
from typing import Any

from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription

from app.agent.runner import AgentRunner
from app.agents.models import AgentDefinition
from app.sessions import SessionRegistry
from app.speech.stt import Transcriber
from app.speech.tts import Speaker
from app.voice.call import CallSettings, VoiceCall
from app.voice.events import CallEvent, ErrorEvent
from app.voice.models import CallAnswer, CallOffer
from app.voice.outbound_track import AgentVoiceTrack

logger = logging.getLogger("voice_chat.voice")


class DataChannelEvents:
    """Delivers call events as JSON over the browser's data channel. Anything sent before the channel opens is kept and
    flushed once it does (the greeting usually starts first)."""

    def __init__(self) -> None:
        self._channel: Any = None
        self._waiting: list[str] = []

    def attach(self, channel: Any) -> None:
        self._channel = channel
        channel.on("open", self._flush)
        if channel.readyState == "open":
            self._flush()

    def send(self, event: CallEvent) -> None:
        message = event.model_dump_json()
        if self._channel is not None and self._channel.readyState == "open":
            self._channel.send(message)
        else:
            self._waiting.append(message)

    def _flush(self) -> None:
        waiting, self._waiting = self._waiting, []
        for message in waiting:
            self._channel.send(message)


class WebRtcCalls:
    """Turns a browser's WebRTC offer into a live call. The backend is the other peer (there is no media server): the
    person's microphone track comes in here, and the agent's voice goes back on an outbound track."""

    def __init__(
        self,
        runner: AgentRunner,
        transcriber: Transcriber,
        speaker: Speaker,
        sessions: SessionRegistry,
        settings: CallSettings,
        stun_url: str,
        peer_factory: Callable[[RTCConfiguration], RTCPeerConnection] = RTCPeerConnection,
    ) -> None:
        self._runner = runner
        self._transcriber = transcriber
        self._speaker = speaker
        self._sessions = sessions
        self._settings = settings
        self._ice = RTCConfiguration(iceServers=[RTCIceServer(urls=stun_url)] if stun_url else [])
        self._peer_factory = peer_factory
        self._peers: set[RTCPeerConnection] = set()
        self._tasks: set[asyncio.Task[None]] = set()

    async def accept(self, agent: AgentDefinition, offer: CallOffer) -> CallAnswer:
        session_id = offer.session_id or uuid.uuid4().hex
        peer = self._peer_factory(self._ice)
        self._peers.add(peer)
        voice, events = AgentVoiceTrack(), DataChannelEvents()
        call = VoiceCall(
            session_id, agent, self._runner, self._transcriber, self._speaker, voice, events.send, self._settings
        )
        unregister = self._sessions.register(agent.id, lambda reason: self._end(peer, call, events, reason))
        self._follow(peer, call, events, unregister)
        await peer.setRemoteDescription(RTCSessionDescription(sdp=offer.sdp, type=offer.type))
        peer.addTrack(voice)
        await peer.setLocalDescription(await peer.createAnswer())
        return CallAnswer(sdp=peer.localDescription.sdp, type=peer.localDescription.type, session_id=session_id)

    @property
    def open_calls(self) -> int:
        return len(self._peers)

    async def close_all(self) -> None:
        """Ends every call, as the server shuts down."""
        await asyncio.gather(*(peer.close() for peer in list(self._peers)), return_exceptions=True)

    def _follow(
        self, peer: RTCPeerConnection, call: VoiceCall, events: DataChannelEvents, unregister: Callable[[], None]
    ) -> None:
        greeted = False

        @peer.on("datachannel")  # type: ignore[untyped-decorator]
        def on_data_channel(channel: Any) -> None:
            events.attach(channel)

        @peer.on("track")  # type: ignore[untyped-decorator]
        def on_track(track: Any) -> None:
            nonlocal greeted
            if track.kind != "audio":
                return
            if not greeted:
                greeted = True
                call.greet()
            self._run(call.listen(track))

        @peer.on("connectionstatechange")  # type: ignore[untyped-decorator]
        async def on_state_change() -> None:
            if peer.connectionState in ("failed", "closed"):
                unregister()
                await call.close()
                await peer.close()
                self._peers.discard(peer)

    async def _end(self, peer: RTCPeerConnection, call: VoiceCall, events: DataChannelEvents, reason: str) -> None:
        events.send(ErrorEvent(message=reason))
        await call.close()
        await peer.close()
        self._peers.discard(peer)

    def _run(self, work: Any) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
