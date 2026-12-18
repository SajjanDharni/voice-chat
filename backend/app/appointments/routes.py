from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.appointments.models import Appointment, CreateAppointmentRequest
from app.appointments.service import AppointmentService, UnknownAgent
from app.container import get_appointment_service

router = APIRouter(prefix="/api/appointments", tags=["appointments"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_appointment(
    request: CreateAppointmentRequest, service: AppointmentService = Depends(get_appointment_service)
) -> Appointment:
    """Save an appointment. The agent's tool calls this; nothing real is booked."""
    try:
        return await service.create(request)
    except UnknownAgent as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No agent has that id.") from error


@router.get("")
async def list_appointments(
    agent_id: str = Query(min_length=1), service: AppointmentService = Depends(get_appointment_service)
) -> list[Appointment]:
    """An agent's appointments, soonest first."""
    return await service.list_for_agent(agent_id)
