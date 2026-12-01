"""Pruebas de fetch_json: reintentos, esperas y errores, sin red real."""

import pytest
import requests

from fakes import FakeResponse
from scraper import FetchError, fetch_json

URL = "https://tienda.test/api"
BACKOFF_FIRST = 1.5  # 2**0 + jitter fijado en 0.5


def test_ok_first_try(http, sleeps):
    fake = http(FakeResponse(200, [{"id": 1}]))

    data, _ = fetch_json(URL, {"page": 1})

    assert data == [{"id": 1}]
    assert len(fake.calls) == 1
    assert fake.calls[0]["params"] == {"page": 1}
    assert sleeps == []


def test_429_with_retry_after_waits_exactly(http, sleeps):
    fake = http(FakeResponse(429, headers={"Retry-After": "2"}), FakeResponse(200, []))

    fetch_json(URL)

    assert len(fake.calls) == 2
    assert sleeps == [2.0]  # sin jitter


def test_429_with_invalid_retry_after_uses_backoff(http, sleeps):
    fake = http(FakeResponse(429, headers={"Retry-After": "pronto"}), FakeResponse(200, []))

    fetch_json(URL)

    assert len(fake.calls) == 2
    assert sleeps == [BACKOFF_FIRST]


def test_5xx_gives_up_after_max_attempts(http, sleeps):
    responses = [FakeResponse(503) for _ in range(4)]
    fake = http(*responses)

    with pytest.raises(FetchError) as exc_info:
        fetch_json(URL)

    assert exc_info.value.status == 503
    assert len(fake.calls) == 4
    assert sleeps == [1.5, 2.5, 4.5]  # 2**n + 0.5, sin esperar tras el último
    assert all(r.closed for r in responses)


def test_timeout_then_ok(http, sleeps):
    fake = http(requests.exceptions.Timeout("lento"), FakeResponse(200, []))

    data, _ = fetch_json(URL)

    assert data == []
    assert len(fake.calls) == 2
    assert sleeps == [BACKOFF_FIRST]


def test_404_fails_without_retry(http, sleeps):
    fake = http(FakeResponse(404))

    with pytest.raises(FetchError) as exc_info:
        fetch_json(URL)

    assert exc_info.value.status == 404
    assert len(fake.calls) == 1
    assert sleeps == []


def test_200_with_invalid_json(http, sleeps):
    http(FakeResponse.not_json())

    with pytest.raises(FetchError) as exc_info:
        fetch_json(URL)

    assert isinstance(exc_info.value.__cause__, ValueError)
