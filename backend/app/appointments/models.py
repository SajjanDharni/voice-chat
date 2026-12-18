import datetime as dt
import uuid

from pydantic import BaseModel, Field, field_validator


def new_appointment_id() -> str:
    return f"apt_{uuid.uuid4().hex[:10]}"


class AppointmentDetails(BaseModel):
    """What the agent's tool fills in: when, and what for. Validated the same way by the tool and the API."""

    date: dt.date
    time: dt.time
    reason: str = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("time")
    @classmethod
    def whole_minutes(cls, value: dt.time) -> dt.time:
        return value.replace(second=0, microsecond=0)

    def starts_at(self) -> dt.datetime:
        return dt.datetime.combine(self.date, self.time)


class CreateAppointmentRequest(AppointmentDetails):
    agent_id: str = Field(min_length=1, max_length=64)
    contact_name: str = Field(min_length=1, max_length=120)


class Appointment(CreateAppointmentRequest):
    id: str
    created_at: dt.datetime

    @classmethod
    def create(cls, request: CreateAppointmentRequest) -> "Appointment":
        return cls(id=new_appointment_id(), created_at=dt.datetime.now(dt.UTC), **request.model_dump())
