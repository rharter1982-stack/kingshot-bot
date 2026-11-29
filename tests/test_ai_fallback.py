import json
from types import SimpleNamespace

import numpy as np

from kingshot_bot.ai_fallback import AiFallback


class FakeClient:
    def __init__(self, payload, stop_reason="end_turn"):
        self.payload, self.stop_reason, self.calls = payload, stop_reason, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop_reason,
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


SCREEN = np.zeros((1920, 1080, 3), dtype=np.uint8)


def test_decision_parsed_and_request_shape():
    c = FakeClient({"action": "tap", "x": 0.9, "y": 0.1, "reason": "close X"})
    d = AiFallback(client=c).decide(SCREEN)
    assert d.action == "tap" and d.x == 0.9
    kw = c.calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"


def test_out_of_range_tap_rejected():
    c = FakeClient({"action": "tap", "x": 1.5, "y": 0.1, "reason": ""})
    assert AiFallback(client=c).decide(SCREEN) is None


def test_refusal_returns_none():
    c = FakeClient({"action": "back", "x": 0, "y": 0, "reason": ""}, stop_reason="refusal")
    assert AiFallback(client=c).decide(SCREEN) is None


def test_rate_limit():
    c = FakeClient({"action": "back", "x": 0, "y": 0, "reason": ""})
    ai = AiFallback(client=c, max_calls_per_hour=2, clock=lambda: 0.0)
    assert ai.decide(SCREEN) and ai.decide(SCREEN)
    assert ai.decide(SCREEN) is None and len(c.calls) == 2
