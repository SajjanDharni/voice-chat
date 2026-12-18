import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable

Closer = Callable[[str], Awaitable[None]]


class SessionRegistry:
    """The chats and calls open right now, by agent, so deleting an agent can end them. Each one registers a closer
    that is told why it is being closed."""

    def __init__(self) -> None:
        self._open: dict[str, dict[int, Closer]] = defaultdict(dict)
        self._next = 0

    def register(self, agent_id: str, closer: Closer) -> Callable[[], None]:
        self._next += 1
        key = self._next
        self._open[agent_id][key] = closer

        def unregister() -> None:
            self._open.get(agent_id, {}).pop(key, None)

        return unregister

    async def close_agent(self, agent_id: str, reason: str) -> None:
        closers = list(self._open.pop(agent_id, {}).values())
        await asyncio.gather(*(closer(reason) for closer in closers), return_exceptions=True)

    def count(self, agent_id: str) -> int:
        return len(self._open.get(agent_id, {}))
