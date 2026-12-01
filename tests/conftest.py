"""Fixtures compartidas: red y esperas falsas."""

import pytest

import scraper
from fakes import FakeHttp, FakeResponse


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Sustituye time.sleep por un espía y fija el jitter del backoff en 0.5 s."""
    waits: list[float] = []
    monkeypatch.setattr(scraper.time, "sleep", waits.append)
    monkeypatch.setattr(scraper.random, "uniform", lambda a, b: 0.5)
    return waits


@pytest.fixture
def http(monkeypatch: pytest.MonkeyPatch):
    """Devuelve una función que instala un FakeHttp con los resultados dados."""

    def install(*results: FakeResponse | Exception) -> FakeHttp:
        fake = FakeHttp(*results)
        monkeypatch.setattr(scraper.requests, "get", fake.get)
        return fake

    return install

