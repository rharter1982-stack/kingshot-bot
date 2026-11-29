import pytest

from conftest import FakeClock, FakeDevice, blank_screen, make_icon, paste, save_template
from kingshot_bot.bot import Bot, KickedOut, StuckError

HOME, CLOSE, KICK = make_icon(10), make_icon(11), make_icon(12)


def home_screen():
    s = blank_screen()
    paste(s, HOME, 20, 900)
    return s


def make_bot(cfg, dev, ai=None):
    clk = FakeClock()
    return Bot(dev, cfg, ai=ai, sleep=clk.sleep, clock=clk)


def test_go_home_closes_popup(cfg):
    save_template(cfg, "system/home_anchor", HOME)
    save_template(cfg, "popups/close_x", CLOSE)
    popup = home_screen()
    paste(popup, CLOSE, 400, 100)
    dev = FakeDevice(popup)
    dev.on_tap = lambda d, x, y: setattr(d, "frame", home_screen())
    bot = make_bot(cfg, dev)
    bot.go_home()
    assert len(dev.taps) == 1 and 400 <= dev.taps[0][0] <= 440


def test_go_home_presses_back_then_gives_up(cfg):
    save_template(cfg, "system/home_anchor", HOME)
    dev = FakeDevice(blank_screen())
    with pytest.raises(StuckError):
        make_bot(cfg, dev).go_home()
    assert dev.backs == cfg["recovery"]["max_dismiss_attempts"]


def test_kicked_detected(cfg):
    save_template(cfg, "system/home_anchor", HOME)
    save_template(cfg, "system/logged_in_elsewhere", KICK)
    s = blank_screen()
    paste(s, KICK, 200, 400)
    with pytest.raises(KickedOut):
        make_bot(cfg, FakeDevice(s)).go_home()


def test_ai_fallback_used_when_stuck(cfg):
    from kingshot_bot.ai_fallback import AiDecision

    save_template(cfg, "system/home_anchor", HOME)

    class FakeAi:
        calls = 0

        def decide(self, screen):
            self.calls += 1
            return AiDecision("tap", 0.5, 0.5, "close")

    dev = FakeDevice(blank_screen())
    taps_needed = []

    def on_tap(d, x, y):
        taps_needed.append((x, y))
        d.frame = home_screen()

    dev.on_tap = on_tap
    ai = FakeAi()
    make_bot(cfg, dev, ai=ai).go_home()
    assert ai.calls == 1 and dev.backs == 2  # two backs before the AI is consulted
    assert abs(taps_needed[0][0] - 270) <= 5


def test_missing_template_is_not_found(cfg):
    assert make_bot(cfg, FakeDevice(blank_screen())).find("nope") is None
