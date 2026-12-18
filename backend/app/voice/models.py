from typing import Literal

from pydantic import BaseModel, Field

# A browser's offer is a few kilobytes; this only stops a request from being used to send something large.
MAX_SDP_CHARACTERS = 64_000


class CallOffer(BaseModel):
    """A browser's offer to start a call with an agent (an SDP from `RTCPeerConnection.createOffer`). Passing the chat's
    `session_id` continues that conversation on the call."""

    sdp: str = Field(min_length=1, max_length=MAX_SDP_CHARACTERS)
    type: Literal["offer"]
    agent_id: str = Field(min_length=1, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)


class CallAnswer(BaseModel):
    """The backend's answer, for `RTCPeerConnection.setRemoteDescription`."""

    sdp: str
    type: str
    session_id: str
