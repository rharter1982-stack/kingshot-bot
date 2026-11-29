from datetime import datetime

from conftest import FakeClock
from kingshot_bot.bot import KickedOut
from kingshot_bot.scheduler import Scheduler
from kingshot_bot.tasks import Task, TaskFailed


class FakeBot:
    def __init__(self):
        self.taps = []

    def ready(self):
        pass

    def go_home(self):
        pass

    def tap(self, name, timeout=0, **kw):
        self.taps.append(name)
        return True


class T(Task):
    def __init__(self, name, minutes, behavior=None):
        super().__init__(name, minutes, jitter=0)
        self.runs = 0
        self.behavior = behavior

    def run(self, bot):
        self.runs += 1
        if self.behavior:
            raise self.behavior


def make(cfg, tasks, hour=12):
    clk = FakeClock()
    clk.t = 1_000_000
    s = Scheduler(FakeBot(), tasks, cfg, clock=clk, sleep=clk.sleep, now=lambda: datetime(2026, 1, 1, hour))
    return s, clk


def test_runs_due_tasks_and_reschedules(cfg):
    a = T("a", 10)
    s, clk = make(cfg, [a])
    s.step()
    assert a.runs == 1
    assert s.next_run["a"] == clk.t + 600
    s.step()  # not due: idles
    assert a.runs == 1


def test_failed_task_retries_sooner(cfg):
    a = T("a", 60, TaskFailed("nope"))
    s, clk = make(cfg, [a])
    s.step()
    assert s.next_run["a"] == clk.t + cfg["schedule"]["retry_failed_minutes"] * 60


def test_kicked_waits_then_reconnects(cfg):
    a = T("a", 10, KickedOut())
    s, clk = make(cfg, [a])
    start = clk.t
    s.step()
    assert clk.t - start == cfg["recovery"]["kicked_wait_minutes"] * 60
    assert s.bot.taps == [cfg["recovery"]["reconnect_template"]]


def test_inactive_hours_sleep(cfg):
    a = T("a", 10)
    s, _ = make(cfg, [a], hour=3)
    s.step()
    assert a.runs == 0


def test_overnight_active_hours(cfg):
    cfg["schedule"]["active_hours"] = [20, 2]
    assert make(cfg, [], hour=23)[0].in_active_hours()
    assert make(cfg, [], hour=1)[0].in_active_hours()
    assert not make(cfg, [], hour=12)[0].in_active_hours()


def test_state_persists(cfg):
    a = T("a", 10)
    s, _ = make(cfg, [a])
    s.step()
    s2, _ = make(cfg, [T("a", 10)])
    assert s2.next_run["a"] == s.next_run["a"]


def test_break_after_session(cfg):
    a = T("a", 0.01)
    s, clk = make(cfg, [a])
    s.step()
    clk.t = s.session_end + 1
    runs = a.runs
    s.step()  # break, no task
    assert a.runs == runs and s.session_end is None
