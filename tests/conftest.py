import copy
import random

import cv2
import numpy as np
import pytest

from kingshot_bot.config import DEFAULTS


def make_icon(seed: int, size: int = 40) -> np.ndarray:
    """A distinctive random-pattern icon (BGR)."""
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 255, (5, 5, 3), dtype=np.uint8)
    return cv2.resize(small, (size, size), interpolation=cv2.INTER_NEAREST)


def blank_screen(w: int = 540, h: int = 960) -> np.ndarray:
    return np.full((h, w, 3), 60, dtype=np.uint8)


def paste(screen: np.ndarray, icon: np.ndarray, x: int, y: int) -> None:
    h, w = icon.shape[:2]
    screen[y:y + h, x:x + w] = icon


class FakeDevice:
    """Screen is a list of frames; each tap can advance to a scripted next frame."""

    dry_run = False

    def __init__(self, frame):
        self.frame = frame
        self.taps = []
        self.backs = 0
        self.on_tap = None
        self.on_back = None

    def screenshot(self):
        return self.frame.copy()

    def tap(self, x, y):
        self.taps.append((x, y))
        if self.on_tap:
            self.on_tap(self, x, y)

    def swipe(self, *a):
        pass

    def back(self):
        self.backs += 1
        if self.on_back:
            self.on_back(self)

    def current_package(self):
        return "com.example.game"

    def start_app(self, pkg):
        pass


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


@pytest.fixture
def cfg(tmp_path):
    c = copy.deepcopy(DEFAULTS)
    c["vision"]["templates_dir"] = str(tmp_path / "templates")
    c["vision"]["reference_width"] = 540
    c["schedule"]["state_file"] = str(tmp_path / "state.json")
    c["game"]["package"] = "com.example.game"
    return c


def save_template(cfg, name, icon):
    from pathlib import Path

    p = Path(cfg["vision"]["templates_dir"]) / f"{name}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(p), icon)


@pytest.fixture
def rng():
    return random.Random(1)
