"""Tasks defined as step lists in config.yaml, so new chores need no Python.

Step types (each step is a one-key mapping, or a bare string for `back`/`home`):

  - tap: buttons/claim            # tap if visible (skip silently if not)
  - tap: {template: buttons/claim, timeout: 5, required: true, threshold: 0.9, region: [0, 0.5, 1, 0.5]}
  - tap_all: {template: city/resource_bubble, max: 15}
  - tap_point: [0.5, 0.9]         # fractions of screen width/height
  - swipe: {from: [0.8, 0.5], to: [0.2, 0.5], ms: 400}
  - wait: 2                       # seconds, or [min, max]
  - wait_for: {template: x, timeout: 10, required: true}
  - back                          # Android back (also: {back: 3})
  - home                          # return to city screen
  - if_present: {template: x, then: [...], else: [...]}
  - repeat: {times: 3, steps: [...]}
"""

from __future__ import annotations

import logging
from typing import Any

from .base import Task, TaskFailed

log = logging.getLogger(__name__)


def _norm(arg: Any, key: str = "template") -> dict:
    return arg if isinstance(arg, dict) else {key: arg}


def _match_kw(spec: dict) -> dict:
    kw = {}
    if "threshold" in spec:
        kw["threshold"] = float(spec["threshold"])
    if "region" in spec:
        kw["region"] = tuple(spec["region"])
    return kw


class RoutineTask(Task):
    def __init__(self, name: str, steps: list, interval_minutes: float, jitter: float = 0.15, enabled: bool = True):
        super().__init__(name, interval_minutes, jitter, enabled)
        self.steps = steps

    def run(self, bot) -> None:
        run_steps(bot, self.steps)


def run_steps(bot, steps: list) -> None:
    for step in steps:
        run_step(bot, step)


def run_step(bot, step: Any) -> None:
    if isinstance(step, str):
        kind, arg = step, None
    elif isinstance(step, dict) and len(step) == 1:
        kind, arg = next(iter(step.items()))
    else:
        raise ValueError(f"invalid step: {step!r}")

    if kind == "tap":
        s = _norm(arg)
        ok = bot.tap(s["template"], timeout=float(s.get("timeout", 0)), **_match_kw(s))
        if not ok and s.get("required"):
            raise TaskFailed(f"required button not found: {s['template']}")

    elif kind == "tap_all":
        s = _norm(arg)
        limit = int(s.get("max", 20))
        tapped = 0
        # Re-scan after each tap: things shift on screen when collected.
        while tapped < limit:
            matches = bot.find_all(s["template"], max_results=1, **_match_kw(s))
            if not matches:
                break
            bot.tap_match(matches[0])
            tapped += 1
        log.info("tap_all %s: %d", s["template"], tapped)

    elif kind == "tap_point":
        bot.tap_point(float(arg[0]), float(arg[1]))

    elif kind == "swipe":
        bot.swipe(tuple(arg["from"]), tuple(arg["to"]), int(arg.get("ms", 400)))

    elif kind == "wait":
        if isinstance(arg, (list, tuple)):
            bot.sleep(bot.rng.uniform(float(arg[0]), float(arg[1])))
        else:
            bot.sleep(float(arg))

    elif kind == "wait_for":
        s = _norm(arg)
        m = bot.wait_for(s["template"], timeout=float(s.get("timeout", 10)), **_match_kw(s))
        if not m and s.get("required", True):
            raise TaskFailed(f"timed out waiting for {s['template']}")

    elif kind == "back":
        for _ in range(int(arg or 1)):
            bot.back()

    elif kind == "home":
        bot.go_home()

    elif kind == "if_present":
        branch = "then" if bot.exists(arg["template"], **_match_kw(arg)) else "else"
        run_steps(bot, arg.get(branch, []))

    elif kind == "repeat":
        for _ in range(int(arg["times"])):
            run_steps(bot, arg["steps"])

    else:
        raise ValueError(f"unknown step type: {kind}")


def tasks_from_config(cfg: dict) -> list[RoutineTask]:
    out = []
    for name, spec in (cfg.get("tasks") or {}).items():
        out.append(RoutineTask(
            name=name,
            steps=spec.get("steps", []),
            interval_minutes=float(spec.get("every_minutes", 60)),
            jitter=float(spec.get("jitter", 0.15)),
            enabled=bool(spec.get("enabled", True)),
        ))
    return out
