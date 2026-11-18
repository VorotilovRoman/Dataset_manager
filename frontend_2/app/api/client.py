"""HTTP-only client for the public v1 backend API (no database/S3 access)."""
from __future__ import annotations

import json
import socket
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class ApiError(Exception):
    """User-facing request error without credentials or raw private responses."""


@dataclass(frozen=True)
class ApiClient:
    base_url: str
    token: str
    timeout: float = 10.0

    def __post_init__(self) -> None:
        normalized = self.base_url.strip().rstrip("/")
        parsed = urlsplit(normalized)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or
                parsed.username or parsed.password or parsed.path not in ("", "/") or
                parsed.query or parsed.fragment):
            raise ValueError("Укажите адрес API, например http://127.0.0.1:8000")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("Некорректный порт API") from exc
        if port is not None and not (1 <= port <= 65535):
            raise ValueError("Некорректный порт API")
        if parsed.scheme == "http" and parsed.hostname.lower() not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Для удалённого сервера требуется HTTPS, чтобы не передавать токен открытым текстом")
        if not self.token.strip():
            raise ValueError("Введите API_TOKEN")
        object.__setattr__(self, "base_url", normalized)

    def _request(self, path: str, method: str = "GET") -> dict[str, Any]:
        req = Request(
            f"{self.base_url}/api/v1{path}",
            data=b"" if method == "POST" else None,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(req, timeout=self.timeout) as response:
                raw = response.read(1024 * 1024)
        except HTTPError as exc:
            # urllib.error.HTTPError is also an open HTTP response.  Without
            # closing it, rejected credentials can leak sockets into GC.
            with exc:
                if exc.code == 401:
                    raise ApiError("Ошибка авторизации (401). Проверьте API_TOKEN в .env") from None
                if exc.code == 403:
                    raise ApiError("Доступ запрещён (403)") from None
                if exc.code == 503:
                    raise ApiError("Хранилище временно недоступно (503). Проверьте backend и Docker") from None
                raise ApiError(f"Сервер вернул HTTP {exc.code}") from None
        except (URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as exc:
            # Deliberately do not include the URL, HTTP headers, or the token in diagnostics.
            raise ApiError(f"Не удалось подключиться к backend: {type(exc).__name__}. Проверьте адрес и запуск сервера") from None
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError("Сервер вернул некорректный JSON") from None
        if not isinstance(value, dict):
            raise ApiError("Неверный формат ответа API")
        return value

    def storage_status(self) -> dict[str, Any]:
        result = self._request("/storage/status")
        required = {"mode", "provider", "state", "schema_version", "records_count", "blobs_count", "details"}
        if not required.issubset(result) or not isinstance(result["details"], dict):
            raise ApiError("Ответ /storage/status не соответствует контракту API v1")
        return result

    def storage_self_test(self) -> dict[str, Any]:
        result = self._request("/storage/self-test", "POST")
        required = {"ok", "sha256", "metadata_valid", "binary_valid"}
        if not required.issubset(result) or not isinstance(result["ok"], bool):
            raise ApiError("Ответ /storage/self-test не соответствует контракту API v1")
        return result
