from typing import Protocol

from redis.asyncio import Redis

from app.agents.models import AgentDefinition

AGENT_KEY = "vc:agent:{id}"
AGENT_INDEX_KEY = "vc:agents"


class AgentStore(Protocol):
    async def save(self, agent: AgentDefinition) -> None: ...

    async def get(self, agent_id: str) -> AgentDefinition | None: ...

    async def list(self) -> list[AgentDefinition]: ...

    async def delete(self, agent_id: str) -> bool: ...


class RedisAgentStore:
    """Agents in Redis: each one as a JSON string under `vc:agent:{id}`, and their ids in the sorted set `vc:agents`
    scored by creation time, so they list newest first."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def save(self, agent: AgentDefinition) -> None:
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.set(AGENT_KEY.format(id=agent.id), agent.model_dump_json())
            pipe.zadd(AGENT_INDEX_KEY, {agent.id: agent.created_at.timestamp()})
            await pipe.execute()

    async def get(self, agent_id: str) -> AgentDefinition | None:
        raw = await self._redis.get(AGENT_KEY.format(id=agent_id))
        return AgentDefinition.model_validate_json(raw) if raw is not None else None

    async def list(self) -> list[AgentDefinition]:
        ids = await self._redis.zrevrange(AGENT_INDEX_KEY, 0, -1)
        if not ids:
            return []
        values = await self._redis.mget([AGENT_KEY.format(id=_text(agent_id)) for agent_id in ids])
        return [AgentDefinition.model_validate_json(value) for value in values if value is not None]

    async def delete(self, agent_id: str) -> bool:
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.delete(AGENT_KEY.format(id=agent_id))
            pipe.zrem(AGENT_INDEX_KEY, agent_id)
            deleted, _ = await pipe.execute()
        return bool(deleted)


def _text(value: object) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)
