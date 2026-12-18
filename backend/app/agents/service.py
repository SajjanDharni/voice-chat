from app.agent.prompt import build_system_prompt
from app.agent.tools import Clock
from app.agents.models import AgentDefinition, AgentSummary, CreateAgentRequest, PromptPreview
from app.agents.store import AgentStore
from app.appointments.store import AppointmentStore
from app.sessions import SessionRegistry


class AgentNotFound(Exception):
    """No agent has that id."""


class AgentService:
    """Creating, finding and deleting agents. Deleting one also ends its open chats and calls and removes its
    appointments."""

    def __init__(
        self, agents: AgentStore, appointments: AppointmentStore, sessions: SessionRegistry, clock: Clock
    ) -> None:
        self._agents = agents
        self._appointments = appointments
        self._sessions = sessions
        self._clock = clock

    async def create(self, request: CreateAgentRequest) -> AgentDefinition:
        agent = AgentDefinition.create(request)
        await self._agents.save(agent)
        return agent

    async def list(self) -> list[AgentSummary]:
        return [agent.summary() for agent in await self._agents.list()]

    async def get(self, agent_id: str) -> AgentDefinition:
        agent = await self._agents.get(agent_id)
        if agent is None:
            raise AgentNotFound(agent_id)
        return agent

    async def delete(self, agent_id: str) -> None:
        if not await self._agents.delete(agent_id):
            raise AgentNotFound(agent_id)
        await self._appointments.delete_for_agent(agent_id)
        await self._sessions.close_agent(agent_id, "This agent was deleted.")

    def preview(self, request: CreateAgentRequest) -> PromptPreview:
        return PromptPreview(system_prompt=build_system_prompt(request, self._clock()))
