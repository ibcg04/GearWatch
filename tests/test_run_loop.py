"""Bucle periódico de app.run (v0.6, D10), con reloj y sleep simulados."""
import pytest

import app.run as run
from app.sources import IMPORTMUSIC


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def test_rejects_short_interval():
    with pytest.raises(ValueError):
        run.loop(None, [IMPORTMUSIC], 59, iterations=1)
    with pytest.raises(SystemExit):
        run.main(["--every", "30"])


def test_interval_counts_from_start_and_failures_do_not_stop(monkeypatch):
    clock, calls = Clock(), []

    def fake_run_all(engine, sources, collector):
        calls.append(clock.t)
        clock.t += 100  # la corrida tarda 100 s
        if len(calls) == 2:
            raise RuntimeError("fallo inesperado")
        return [run.SourceResult("importmusic-ec", "ok")]

    monkeypatch.setattr(run, "run_all", fake_run_all)
    run.loop(None, [IMPORTMUSIC], 60, iterations=3, clock=clock.now, sleep=clock.sleep)
    assert calls == [0, 3600, 7200]
    assert clock.sleeps == [3500, 3500]


def test_slow_run_does_not_sleep_negative(monkeypatch):
    clock = Clock()

    def slow(engine, sources, collector):
        clock.t += 5000
        return []

    monkeypatch.setattr(run, "run_all", slow)
    run.loop(None, [IMPORTMUSIC], 60, iterations=2, clock=clock.now, sleep=clock.sleep)
    assert clock.sleeps == [0.0]


def test_after_hook_runs_each_iteration(monkeypatch):
    clock, hooks = Clock(), []
    monkeypatch.setattr(run, "run_all", lambda e, s, c: [])
    run.loop(None, [IMPORTMUSIC], 60, iterations=2, clock=clock.now, sleep=clock.sleep,
             after=lambda: hooks.append(clock.t))
    assert len(hooks) == 2
