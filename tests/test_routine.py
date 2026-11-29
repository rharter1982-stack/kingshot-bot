import pytest

from conftest import FakeClock, FakeDevice, blank_screen, make_icon, paste, save_template
from kingshot_bot.bot import Bot
from kingshot_bot.tasks import TaskFailed, run_steps, tasks_from_config

BUBBLE, CLAIM = make_icon(20), make_icon(21)


def bot_for(cfg, dev):
    clk = FakeClock()
    return Bot(dev, cfg, sleep=clk.sleep, clock=clk)


def test_tap_all_collects_each_bubble(cfg):
    save_template(cfg, "city/resource_bubble", BUBBLE)
    spots = [(50, 100), (250, 400), (400, 700)]
    state = {"left": list(spots)}

    def render():
        s = blank_screen()
        for x, y in state["left"]:
            paste(s, BUBBLE, x, y)
        return s

    dev = FakeDevice(render())

    def on_tap(d, x, y):  # collecting removes the bubble that was tapped
        state["left"] = [p for p in state["left"] if not (p[0] <= x < p[0] + 40 and p[1] <= y < p[1] + 40)]
        d.frame = render()

    dev.on_tap = on_tap
    run_steps(bot_for(cfg, dev), [{"tap_all": {"template": "city/resource_bubble", "max": 10}}])
    assert len(dev.taps) == 3 and state["left"] == []


def test_required_tap_fails(cfg):
    save_template(cfg, "buttons/claim", CLAIM)
    with pytest.raises(TaskFailed):
        run_steps(bot_for(cfg, FakeDevice(blank_screen())),
                  [{"tap": {"template": "buttons/claim", "required": True}}])


def test_optional_tap_skips(cfg):
    dev = FakeDevice(blank_screen())
    run_steps(bot_for(cfg, dev), [{"tap": "buttons/claim"}, "back", {"wait": [0.1, 0.2]}])
    assert dev.taps == [] and dev.backs == 1


def test_if_present_and_repeat(cfg):
    save_template(cfg, "buttons/claim", CLAIM)
    s = blank_screen()
    paste(s, CLAIM, 100, 100)
    dev = FakeDevice(s)
    run_steps(bot_for(cfg, dev), [
        {"if_present": {"template": "buttons/claim", "then": [{"back": 2}], "else": ["back"]}},
        {"repeat": {"times": 3, "steps": [{"tap_point": [0.5, 0.5]}]}},
    ])
    assert dev.backs == 2 and len(dev.taps) == 3


def test_unknown_step_raises(cfg):
    with pytest.raises(ValueError):
        run_steps(bot_for(cfg, FakeDevice(blank_screen())), [{"dance": 1}])


def test_tasks_from_config():
    ts = tasks_from_config({"tasks": {"a": {"every_minutes": 5, "steps": []}, "b": {"enabled": False}}})
    assert [(t.name, t.interval_minutes, t.enabled) for t in ts] == [("a", 5, True), ("b", 60, False)]


def test_example_config_parses():
    from pathlib import Path

    from kingshot_bot.config import load_config

    cfg = load_config(Path(__file__).parent.parent / "config.example.yaml")
    names = [t.name for t in tasks_from_config(cfg)]
    assert "collect_resources" in names and "alliance_help" in names
