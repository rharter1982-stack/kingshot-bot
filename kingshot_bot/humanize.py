"""Randomness so taps and timing don't look perfectly mechanical.

This lowers the chance of looking like a bot. It does not make botting undetectable.
"""

from __future__ import annotations

import random
import time

from .vision import Match


def jitter_point(m: Match, spread: float = 0.25, rng: random.Random | None = None) -> tuple[int, int]:
    """A random point near the center of a match, kept inside its box."""
    rng = rng or random
    cx, cy = m.center
    x = cx + rng.gauss(0, m.w * spread / 2)
    y = cy + rng.gauss(0, m.h * spread / 2)
    x = min(max(x, m.x + 2), m.x + m.w - 2)
    y = min(max(y, m.y + 2), m.y + m.h - 2)
    return int(x), int(y)


def pause(lo: float = 0.4, hi: float = 1.2, sleep=time.sleep, rng: random.Random | None = None) -> None:
    """Sleep a random time; occasionally (5%) a longer 'distracted' pause."""
    rng = rng or random
    t = rng.uniform(lo, hi)
    if rng.random() < 0.05:
        t += rng.uniform(1.5, 4.0)
    sleep(t)
