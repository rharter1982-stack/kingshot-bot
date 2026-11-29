"""Runs due tasks, takes breaks, respects active hours, and waits when kicked off."""

from __future__ import annotations

import json
import logging
import random
import time
from datetime import datetime
from pathlib import Path

from .bot import Bot, KickedOut, StuckError
from .device import DeviceError
from .tasks import Task, TaskFailed

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, bot: Bot, tasks: list[Task], cfg: dict, clock=time.time, sleep=time.sleep,
                 now=datetime.now, rng: random.Random | None = None):
        self.bot = bot
        self.tasks = [t for t in tasks if t.enabled]
        self.s = cfg["schedule"]
        self.r = cfg["recovery"]
        self.clock = clock
        self.sleep = sleep
        self.now = now
        self.rng = rng or random.Random()
        self.state_path = Path(self.s["state_file"])
        self.next_run: dict[str, float] = self._load_state()
        self.session_end: float | None = None

    # -- persistence -------------------------------------------------------

    def _load_state(self) -> dict[str, float]:
        try:
            return {k: float(v) for k, v in json.loads(self.state_path.read_text()).get("next_run", {}).items()}
        except (FileNotFoundError, json.JSONDecodeError, AttributeError):
            return {}

    def _save_state(self) -> None:
        try:
            self.state_path.write_text(json.dumps({"next_run": self.next_run}, indent=2))
        except OSError as e:
            log.warning("could not save state: %s", e)

    # -- timing ------------------------------------------------------------

    def _interval(self, t: Task) -> float:
        base = t.interval_minutes * 60
        return base * (1 + self.rng.uniform(-t.jitter, t.jitter))

    def in_active_hours(self) -> bool:
        start, end = self.s["active_hours"]
        h = self.now().hour
        return start <= h < end if start <= end else (h >= start or h < end)

    def due_tasks(self) -> list[Task]:
        now = self.clock()
        due = [t for t in self.tasks if self.next_run.get(t.name, 0) <= now]
        return sorted(due, key=lambda t: self.next_run.get(t.name, 0))

    def _minutes(self, key: str) -> float:
        lo, hi = self.s[key]
        return self.rng.uniform(lo, hi) * 60

    # -- main loop ---------------------------------------------------------

    def run_task(self, t: Task) -> bool:
        log.info("== task: %s", t.name)
        try:
            self.bot.ready()
            t.run(self.bot)
            self.bot.go_home()
        except KickedOut:
            raise
        except (TaskFailed, StuckError, DeviceError) as e:
            log.warning("task %s failed: %s", t.name, e)
            self.next_run[t.name] = self.clock() + self.s["retry_failed_minutes"] * 60
            self._save_state()
            return False
        self.next_run[t.name] = self.clock() + self._interval(t)
        self._save_state()
        return True

    def handle_kicked(self) -> None:
        wait = self.r["kicked_wait_minutes"] * 60
        log.info("logged in elsewhere; waiting %.0f min before reconnecting", wait / 60)
        self.sleep(wait)
        self.bot.tap(self.r["reconnect_template"], timeout=5)
        self.session_end = None

    def step(self) -> None:
        """One iteration of the loop (separated out for testing)."""
        if not self.in_active_hours():
            self.sleep(self.s["idle_poll_seconds"] * 10)
            return

        now = self.clock()
        if self.session_end is None:
            self.session_end = now + self._minutes("session_minutes")
        elif now >= self.session_end:
            brk = self._minutes("break_minutes")
            log.info("taking a %.0f min break", brk / 60)
            self.sleep(brk)
            self.session_end = None
            return

        due = self.due_tasks()
        if not due:
            self.sleep(self.s["idle_poll_seconds"])
            return
        try:
            self.run_task(due[0])
        except KickedOut:
            self.handle_kicked()

    def run_forever(self) -> None:
        log.info("scheduler started with tasks: %s", ", ".join(t.name for t in self.tasks) or "(none)")
        while True:
            try:
                self.step()
            except KeyboardInterrupt:
                log.info("stopped")
                return
            except DeviceError as e:
                log.error("device error: %s; retrying in 60s", e)
                self.sleep(60)
