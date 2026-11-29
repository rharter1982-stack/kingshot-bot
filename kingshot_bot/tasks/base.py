from __future__ import annotations


class TaskFailed(Exception):
    pass


class Task:
    """A chore that runs every `interval_minutes` (± jitter)."""

    def __init__(self, name: str, interval_minutes: float, jitter: float = 0.15, enabled: bool = True):
        self.name = name
        self.interval_minutes = interval_minutes
        self.jitter = jitter
        self.enabled = enabled

    def run(self, bot) -> None:  # pragma: no cover - overridden
        raise NotImplementedError
