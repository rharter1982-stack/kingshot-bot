"""Optional: ask Claude what to do when the bot is stuck on a screen it doesn't recognize.

Only used as a last resort (unknown popup, odd event screen). Costs money per call,
so it is rate-limited and off by default.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass

import cv2
import numpy as np

log = logging.getLogger(__name__)

PROMPT = """You are helping an automation script for a mobile city-building game recover from an unexpected screen.
The script's goal is to get back to the main city view so it can continue routine chores.

Look at the screenshot and choose ONE action:
- "tap": tap a close (X) button, "OK", "Confirm", "Later", "Skip", or an empty area that dismisses the popup.
- "back": press the Android back button.
- "wait": the screen is loading or animating.
- "none": already on the main city view.

Hard rules:
- NEVER tap anything that buys, purchases, spends gems/diamonds, opens a store/pack/bundle offer, or costs real money.
  If the only visible button does that, choose "back" instead.
- Never tap anything that deletes, resets, or transfers an account, or that leaves an alliance.

Give x and y as fractions of image width and height (0.0-1.0). Use 0 for both unless the action is "tap"."""

SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["tap", "back", "wait", "none"]},
        "x": {"type": "number"},
        "y": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["action", "x", "y", "reason"],
    "additionalProperties": False,
}


@dataclass
class AiDecision:
    action: str
    x: float
    y: float
    reason: str


class AiFallback:
    def __init__(self, model: str = "claude-opus-5-5", effort: str = "low", max_calls_per_hour: int = 10,
                 client=None, clock=time.monotonic):
        self.model = model
        self.effort = effort
        self.max_calls_per_hour = max_calls_per_hour
        self._client = client
        self._clock = clock
        self._calls: list[float] = []

    @property
    def client(self):
        if self._client is None:
            import anthropic  # imported lazily so the bot works without it installed

            self._client = anthropic.Anthropic()
        return self._client

    def _allowed(self) -> bool:
        now = self._clock()
        self._calls = [t for t in self._calls if now - t < 3600]
        return len(self._calls) < self.max_calls_per_hour

    def decide(self, screen: np.ndarray) -> AiDecision | None:
        if not self._allowed():
            log.warning("AI fallback rate limit reached; skipping")
            return None
        self._calls.append(self._clock())

        # Downscale + JPEG to keep the request small and cheap.
        h, w = screen.shape[:2]
        scale = min(1.0, 1024 / max(h, w))
        small = cv2.resize(screen, None, fx=scale, fy=scale) if scale < 1 else screen
        ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return None
        b64 = base64.standard_b64encode(buf.tobytes()).decode()

        import anthropic

        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=2000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                        {"type": "text", "text": PROMPT},
                    ],
                }],
            )
        except anthropic.RateLimitError:
            log.warning("Claude API rate limited")
            return None
        except anthropic.APIStatusError as e:
            log.error("Claude API error %s: %s", e.status_code, e.message)
            return None
        except anthropic.APIConnectionError:
            log.error("Could not reach the Claude API")
            return None

        if response.stop_reason in ("refusal", "max_tokens"):
            log.warning("AI fallback stopped: %s", response.stop_reason)
            return None
        text = next((b.text for b in response.content if b.type == "text"), None)
        if not text:
            return None
        try:
            data = json.loads(text)
            d = AiDecision(data["action"], float(data["x"]), float(data["y"]), data.get("reason", ""))
        except (json.JSONDecodeError, KeyError, ValueError, TypeError):
            log.error("AI fallback returned unparseable output")
            return None
        if d.action == "tap" and not (0 <= d.x <= 1 and 0 <= d.y <= 1):
            return None
        log.info("AI fallback: %s (%.2f, %.2f) - %s", d.action, d.x, d.y, d.reason)
        return d
