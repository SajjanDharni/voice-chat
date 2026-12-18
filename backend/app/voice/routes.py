from fastapi import APIRouter, Depends, HTTPException, status

from app.agents.service import AgentNotFound
from app.container import Container, get_container
from app.voice.models import CallAnswer, CallOffer

router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.post("/offer")
async def start_call(offer: CallOffer, container: Container = Depends(get_container)) -> CallAnswer:
    """Start a voice call with an agent. The browser sends its WebRTC offer and gets the answer back (no trickle ICE).
    Audio then flows both ways, and the call's events arrive on the data channel the browser opened."""
    try:
        agent = await container.agents.get(offer.agent_id)
    except AgentNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No agent has that id.") from error
    return await container.calls.accept(agent, offer)
