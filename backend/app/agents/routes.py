from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.agents.models import AgentDefinition, AgentSummary, CreateAgentRequest, PromptPreview
from app.agents.service import AgentNotFound, AgentService
from app.container import get_agent_service

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("")
async def list_agents(service: AgentService = Depends(get_agent_service)) -> list[AgentSummary]:
    """Every agent, newest first."""
    return await service.list()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_agent(
    request: CreateAgentRequest, service: AgentService = Depends(get_agent_service)
) -> AgentDefinition:
    """Create an agent from a name, a system prompt and the contact JSON it talks about."""
    return await service.create(request)


@router.post("/preview")
async def preview_prompt(
    request: CreateAgentRequest, service: AgentService = Depends(get_agent_service)
) -> PromptPreview:
    """The system prompt an agent with this body would get, with the contact JSON embedded. Nothing is saved."""
    return service.preview(request)


@router.get("/{agent_id}")
async def get_agent(agent_id: str, service: AgentService = Depends(get_agent_service)) -> AgentDefinition:
    try:
        return await service.get(agent_id)
    except AgentNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No agent has that id.") from error


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: str, service: AgentService = Depends(get_agent_service)) -> Response:
    """Delete an agent, its appointments, and end any chat or call open with it."""
    try:
        await service.delete(agent_id)
    except AgentNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No agent has that id.") from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
