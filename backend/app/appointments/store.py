from typing import Protocol

from redis.asyncio import Redis

from app.appointments.models import Appointment

APPOINTMENT_KEY = "vc:appointment:{id}"
AGENT_APPOINTMENTS_KEY = "vc:agent:{agent_id}:appointments"


class AppointmentStore(Protocol):
    async def save(self, appointment: Appointment) -> None: ...

    async def list_for_agent(self, agent_id: str) -> list[Appointment]: ...

    async def delete_for_agent(self, agent_id: str) -> int: ...


class RedisAppointmentStore:
    """Appointments in Redis: each one as a JSON string under `vc:appointment:{id}`, and each agent's ids in the
    sorted set `vc:agent:{agent_id}:appointments` scored by when the appointment is, so they list soonest first."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def save(self, appointment: Appointment) -> None:
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.set(APPOINTMENT_KEY.format(id=appointment.id), appointment.model_dump_json())
            pipe.zadd(
                AGENT_APPOINTMENTS_KEY.format(agent_id=appointment.agent_id),
                {appointment.id: appointment.starts_at().timestamp()},
            )
            await pipe.execute()

    async def list_for_agent(self, agent_id: str) -> list[Appointment]:
        ids = await self._appointment_ids(agent_id)
        if not ids:
            return []
        values = await self._redis.mget([APPOINTMENT_KEY.format(id=appointment_id) for appointment_id in ids])
        return [Appointment.model_validate_json(value) for value in values if value is not None]

    async def delete_for_agent(self, agent_id: str) -> int:
        ids = await self._appointment_ids(agent_id)
        async with self._redis.pipeline(transaction=True) as pipe:
            for appointment_id in ids:
                pipe.delete(APPOINTMENT_KEY.format(id=appointment_id))
            pipe.delete(AGENT_APPOINTMENTS_KEY.format(agent_id=agent_id))
            await pipe.execute()
        return len(ids)

    async def _appointment_ids(self, agent_id: str) -> list[str]:
        ids = await self._redis.zrange(AGENT_APPOINTMENTS_KEY.format(agent_id=agent_id), 0, -1)
        return [value.decode() if isinstance(value, bytes) else str(value) for value in ids]
