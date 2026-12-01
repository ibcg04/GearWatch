"""Dobles de prueba para requests.get (sin red real)."""

from typing import Any

from requests.structures import CaseInsensitiveDict

_NOT_JSON = object()


class FakeResponse:
    def __init__(self, status_code: int = 200, body: Any = None, headers: dict[str, str] | None = None):
        self.status_code = status_code
        self._body = body
        self.headers = CaseInsensitiveDict(headers or {})
        self.closed = False

    @classmethod
    def not_json(cls) -> "FakeResponse":
        return cls(200, _NOT_JSON)

    def json(self) -> Any:
        if self._body is _NOT_JSON:
            raise ValueError("Expecting value")
        return self._body

    def close(self) -> None:
        self.closed = True


class FakeHttp:
    """Sustituye requests.get: devuelve (o lanza) cada resultado en orden y registra las llamadas."""

    def __init__(self, *results: FakeResponse | Exception):
        self.results = list(results)
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None,
            timeout: Any = None) -> FakeResponse:
        # Copia de params: así se detecta si el llamador lo modifica después.
        self.calls.append({"url": url, "params": dict(params or {}), "headers": headers, "timeout": timeout})
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result
