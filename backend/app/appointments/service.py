from app.agents.store import AgentStore
from app.appointments.models import Appointment, CreateAppointmentRequest
from app.appointments.store import AppointmentStore


class UnknownAgent(Exception):
    """The appointment names an agent that does not exist."""


class AppointmentService:
    """Saving and listing appointments. Nothing real is booked: an appointment is a record in Redis."""

    def __init__(self, appointments: AppointmentStore, agents: AgentStore) -> None:
        self._appointments = appointments
        self._agents = agents

    async def create(self, request: CreateAppointmentRequest) -> Appointment:
        if await self._agents.get(request.agent_id) is None:
            raise UnknownAgent(request.agent_id)
        appointment = Appointment.create(request)
        await self._appointments.save(appointment)
        return appointment

    async def list_for_agent(self, agent_id: str) -> list[Appointment]:
        return await self._appointments.list_for_agent(agent_id)
