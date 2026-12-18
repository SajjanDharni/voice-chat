import time
from dataclasses import dataclass, field


@dataclass
class TurnClock:
    """When each step of one turn finished, for the log line that says where the time went."""

    started: float = field(default_factory=time.monotonic)
    marks: dict[str, float] = field(default_factory=dict)
    draft_used: bool = False

    def mark(self, step: str) -> None:
        """Records the first time a step finishes; later calls for the same step are ignored."""
        self.marks.setdefault(step, time.monotonic())

    def summary(self) -> str:
        parts = [f"{step}_ms={int((at - self.started) * 1000)}" for step, at in self.marks.items()]
        return f"draft={'used' if self.draft_used else 'none'} " + " ".join(parts)
