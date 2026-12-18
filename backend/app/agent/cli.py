"""Chat with an agent in the terminal: `python -m app.agent.cli --agent <id>` (list ids with `--list`).

Needs Redis and OPENROUTER_API_KEY. Bookings go through the appointments API, so start the backend too if you want
the tool to work."""

import argparse
import asyncio
import uuid

from app.agent.runner import TextDelta, ToolCalled, ToolFinished
from app.agents.service import AgentNotFound
from app.container import build_container
from app.settings import get_settings


async def main(agent_id: str | None, list_only: bool) -> None:
    container = build_container(get_settings())
    try:
        if list_only or agent_id is None:
            for summary in await container.agents.list():
                print(f"{summary.id}  {summary.name}  ({summary.contact_name})")
            return
        try:
            agent = await container.agents.get(agent_id)
        except AgentNotFound:
            print(f"No agent with id {agent_id}. Use --list to see them.")
            return
        session_id = uuid.uuid4().hex
        print(f"Chatting with {agent.name}. Empty line to quit.")
        while text := (await asyncio.to_thread(input, "you> ")).strip():
            print("agent> ", end="", flush=True)
            async for event in container.runner.stream_reply(session_id, agent, text):
                if isinstance(event, TextDelta):
                    print(event.text, end="", flush=True)
                elif isinstance(event, ToolCalled):
                    print(f"\n  [calling {event.name} {event.args}]", flush=True)
                elif isinstance(event, ToolFinished):
                    print(f"  [{event.name}: {event.result}]\nagent> ", end="", flush=True)
            print()
    finally:
        await container.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", help="the agent's id")
    parser.add_argument("--list", action="store_true", help="list agents and exit")
    arguments = parser.parse_args()
    asyncio.run(main(arguments.agent, arguments.list))
