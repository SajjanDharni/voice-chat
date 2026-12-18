import json
from datetime import datetime

from app.agents.models import CreateAgentRequest

RULES = """## How to reply
- Today is {today} ({weekday}); the time zone is {timezone}. Work out dates such as "next Tuesday" from this.
- Keep replies short and natural, one to three sentences. They may be spoken aloud on a call, so use no markdown, lists, emoji or links.
- Answer questions about the person only from the contact data above. If something is not there, say you don't have that information; never make it up.

## Scheduling appointments
- You can book an appointment with the `schedule_appointment` tool.
- Before calling it, make sure you know the date, the time and the reason, and confirm all three with the person in one short question.
- Call the tool only after they agree. Then tell them it is booked, repeating the date and time.
- If the tool returns an error, explain it simply and ask for what is needed. Never say something is booked unless the tool said so."""


def build_system_prompt(agent: CreateAgentRequest, now: datetime) -> str:
    """The prompt the model sees: the agent's own instructions, the contact JSON it talks about, and the rules every
    agent follows so the tool and voice work whatever the user wrote."""
    contact = json.dumps(agent.contact, indent=2, ensure_ascii=False)
    rules = RULES.format(
        today=now.date().isoformat(),
        weekday=now.strftime("%A"),
        timezone=now.tzname() or "UTC",
    )
    return f"{agent.system_prompt.strip()}\n\n## The person you are talking to\n```json\n{contact}\n```\n\n{rules}\n"
