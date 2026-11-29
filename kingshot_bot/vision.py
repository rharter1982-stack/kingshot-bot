"""Template matching: find saved button images on a screenshot."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class Match:
    name: str
    x: int  # top-left
    y: int
    w: int
    h: int
    score: float

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2


Region = tuple[float, float, float, float]  # x, y, w, h as fractions of the screen (0-1)


class TemplateLibrary:
    """Loads PNGs from a folder. Names are paths without extension, e.g. 'popups/close_x'.

    Templates are captured at `reference_width` screen width and rescaled automatically
    if the emulator runs at a different resolution.
    """

    def __init__(self, root: str | Path, reference_width: int = 1080):
        self.root = Path(root)
        self.reference_width = reference_width
        self._raw: dict[str, np.ndarray] = {}
        self._scaled: dict[tuple[str, int], np.ndarray] = {}

    def names(self, prefix: str = "") -> list[str]:
        if not self.root.exists():
            return []
        out = []
        for p in sorted(self.root.rglob("*.png")):
            name = p.relative_to(self.root).with_suffix("").as_posix()
            if name.startswith(prefix):
                out.append(name)
        return out

    def has(self, name: str) -> bool:
        return (self.root / f"{name}.png").exists()

    def path(self, name: str) -> Path:
        return self.root / f"{name}.png"

    def get(self, name: str, screen_width: int) -> np.ndarray:
        key = (name, screen_width)
        if key in self._scaled:
            return self._scaled[key]
        if name not in self._raw:
            p = self.path(name)
            img = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if img is None:
                raise FileNotFoundError(f"Template not found: {p}")
            self._raw[name] = img
        img = self._raw[name]
        if screen_width != self.reference_width:
            s = screen_width / self.reference_width
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        self._scaled[key] = img
        return img


def to_gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _crop(gray: np.ndarray, region: Region | None) -> tuple[np.ndarray, int, int]:
    if region is None:
        return gray, 0, 0
    H, W = gray.shape[:2]
    fx, fy, fw, fh = region
    x0, y0 = int(fx * W), int(fy * H)
    x1, y1 = min(W, int((fx + fw) * W)), min(H, int((fy + fh) * H))
    return gray[y0:y1, x0:x1], x0, y0


def match_scores(screen: np.ndarray, template: np.ndarray, region: Region | None = None):
    gray, ox, oy = _crop(to_gray(screen), region)
    th, tw = template.shape[:2]
    if gray.shape[0] < th or gray.shape[1] < tw:
        return None, ox, oy
    return cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED), ox, oy


def find(screen: np.ndarray, template: np.ndarray, name: str = "", threshold: float = 0.85,
         region: Region | None = None) -> Match | None:
    """Best single match above threshold, or None."""
    res, ox, oy = match_scores(screen, template, region)
    if res is None:
        return None
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val < threshold:
        return None
    th, tw = template.shape[:2]
    return Match(name, max_loc[0] + ox, max_loc[1] + oy, tw, th, float(max_val))


def best_score(screen: np.ndarray, template: np.ndarray, region: Region | None = None) -> tuple[float, tuple[int, int]]:
    """Best score regardless of threshold (for debugging templates)."""
    res, ox, oy = match_scores(screen, template, region)
    if res is None:
        return 0.0, (0, 0)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    return float(max_val), (max_loc[0] + ox, max_loc[1] + oy)


def find_all(screen: np.ndarray, template: np.ndarray, name: str = "", threshold: float = 0.85,
             region: Region | None = None, max_results: int = 20) -> list[Match]:
    """All non-overlapping matches above threshold, best first."""
    res, ox, oy = match_scores(screen, template, region)
    if res is None:
        return []
    th, tw = template.shape[:2]
    ys, xs = np.where(res >= threshold)
    candidates = sorted(zip(res[ys, xs], xs, ys), reverse=True)
    picked: list[Match] = []
    for score, x, y in candidates:
        if any(abs(int(x) + ox - m.x) < tw * 0.6 and abs(int(y) + oy - m.y) < th * 0.6 for m in picked):
            continue
        picked.append(Match(name, int(x) + ox, int(y) + oy, tw, th, float(score)))
        if len(picked) >= max_results:
            break
    return picked
