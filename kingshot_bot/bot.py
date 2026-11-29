"""The Bot: screen helpers (find/tap/wait) plus recovery (popups, kicked out, crashed game)."""

from __future__ import annotations

import logging
import random
import time
from typing import Any

import numpy as np

from . import humanize, vision
from .vision import Match, Region, TemplateLibrary

log = logging.getLogger(__name__)


class KickedOut(Exception):
    """The account was logged in on another device (e.g. someone opened it on the iPhone)."""


class StuckError(Exception):
    """Couldn't get back to the city screen."""


class Bot:
    def __init__(self, device, config: dict[str, Any], ai=None, sleep=time.sleep, clock=time.monotonic,
                 rng: random.Random | None = None):
        self.device = device
        self.cfg = config
        self.ai = ai
        self.sleep = sleep
        self.clock = clock
        self.rng = rng or random.Random()
        v = config["vision"]
        self.library = TemplateLibrary(v["templates_dir"], v["reference_width"])
        self.threshold = v["threshold"]
        self._screen: np.ndarray | None = None

    # -- screen ------------------------------------------------------------

    def screen(self, fresh: bool = False) -> np.ndarray:
        if fresh or self._screen is None:
            self._screen = self.device.screenshot()
        return self._screen

    def invalidate(self) -> None:
        self._screen = None

    def find(self, name: str, threshold: float | None = None, region: Region | None = None,
             fresh: bool = True) -> Match | None:
        if not self.library.has(name):
            log.debug("template missing: %s", name)
            return None
        scr = self.screen(fresh)
        tpl = self.library.get(name, scr.shape[1])
        return vision.find(scr, tpl, name, threshold or self.threshold, region)

    def find_all(self, name: str, threshold: float | None = None, region: Region | None = None,
                 max_results: int = 20) -> list[Match]:
        if not self.library.has(name):
            return []
        scr = self.screen(fresh=True)
        tpl = self.library.get(name, scr.shape[1])
        return vision.find_all(scr, tpl, name, threshold or self.threshold, region, max_results)

    def exists(self, name: str, **kw) -> bool:
        return self.find(name, **kw) is not None

    def wait_for(self, name: str, timeout: float = 10, interval: float = 1.0, **kw) -> Match | None:
        deadline = self.clock() + timeout
        while True:
            m = self.find(name, **kw)
            if m or self.clock() >= deadline:
                return m
            self.sleep(interval)

    # -- input -------------------------------------------------------------

    def pause(self) -> None:
        h = self.cfg["humanize"]
        humanize.pause(h["pause_min"], h["pause_max"], sleep=self.sleep, rng=self.rng)

    def tap_match(self, m: Match) -> None:
        x, y = humanize.jitter_point(m, self.cfg["humanize"]["tap_spread"], self.rng)
        log.info("tap %s (score %.2f) at %d,%d", m.name, m.score, x, y)
        self.device.tap(x, y)
        self.invalidate()
        self.pause()

    def tap(self, name: str, timeout: float = 0, **kw) -> bool:
        m = self.wait_for(name, timeout, **kw) if timeout else self.find(name, **kw)
        if not m:
            return False
        self.tap_match(m)
        return True

    def tap_point(self, fx: float, fy: float) -> None:
        h, w = self.screen().shape[:2]
        x = int(fx * w + self.rng.uniform(-4, 4))
        y = int(fy * h + self.rng.uniform(-4, 4))
        log.info("tap point %d,%d", x, y)
        self.device.tap(x, y)
        self.invalidate()
        self.pause()

    def swipe(self, f1: tuple[float, float], f2: tuple[float, float], duration_ms: int = 400) -> None:
        h, w = self.screen().shape[:2]
        self.device.swipe(int(f1[0] * w), int(f1[1] * h), int(f2[0] * w), int(f2[1] * h),
                          duration_ms + self.rng.randint(-60, 60))
        self.invalidate()
        self.pause()

    def back(self) -> None:
        self.device.back()
        self.invalidate()
        self.pause()

    # -- recovery ----------------------------------------------------------

    def at_home(self) -> bool:
        return self.exists(self.cfg["game"]["home_template"])

    def check_kicked(self) -> None:
        if self.exists(self.cfg["recovery"]["kicked_template"]):
            raise KickedOut()

    def ensure_game_running(self) -> None:
        pkg = self.cfg["game"]["package"]
        if not pkg:
            raise RuntimeError("game.package is not set in config.yaml (see README: find-package)")
        if getattr(self.device, "dry_run", False):
            return
        current = self.device.current_package()
        if current != pkg:
            log.info("game not in foreground (%s); launching %s", current, pkg)
            self.device.start_app(pkg)
            self.invalidate()
            if not self.wait_for(self.cfg["game"]["home_template"], timeout=self.cfg["game"]["launch_timeout"],
                                 interval=3):
                # Splash/news screens often need a few dismissals.
                self.go_home()

    def dismiss_popups(self) -> bool:
        """Tap any known close/OK button. Returns True if something was tapped."""
        for name in self.library.names("popups/"):
            if self.tap(name):
                return True
        return False

    def go_home(self) -> None:
        """Get back to the city screen: close popups, press back, ask AI as a last resort."""
        attempts = self.cfg["recovery"]["max_dismiss_attempts"]
        for i in range(attempts):
            self.check_kicked()
            # Close popups first: the city screen is often still visible behind them.
            if self.dismiss_popups():
                continue
            if self.at_home():
                return
            if self.ai is not None and i >= 2:
                d = self.ai.decide(self.screen(fresh=True))
                if d is not None:
                    if d.action == "none":
                        return
                    if d.action == "tap":
                        self.tap_point(d.x, d.y)
                        continue
                    if d.action == "wait":
                        self.sleep(3)
                        continue
            self.back()
            # Pressing back on the city screen opens an "exit game?" dialog; popups/ should
            # contain its cancel button so the next loop closes it.
        if not self.at_home():
            raise StuckError("could not return to the city screen")

    def ready(self) -> None:
        """Call before each task."""
        self.ensure_game_running()
        self.go_home()
