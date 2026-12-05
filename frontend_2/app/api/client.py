"""HTTP-only v1 client shared by diagnostics and PySide6 catalog CRUD.

No SQL, S3, Qt, local token persistence or UI dependencies.
"""
from __future__ import annotations

import json
import socket
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


class ApiError(Exception):
    """Safe user-facing API error, retaining HTTP status for conflict handling."""

    def __init__(self, message: str, status: int | None = None, code: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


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

    @staticmethod
    def _failure(error: HTTPError) -> ApiError:
        code = ""
        description = ""
        try:
            data = json.loads(error.read(65536))
            if isinstance(data, dict) and isinstance(data.get("error"), dict):
                body = data["error"]
                code = str(body.get("code", ""))[:80]
                description = str(body.get("message", ""))[:300]
        except (ValueError, UnicodeDecodeError):
            pass
        known = {
            401: "Ошибка авторизации (401). Проверьте API_TOKEN в .env",
            403: "Доступ запрещён (403)",
            404: "Запись не найдена (404). Обновите каталог.",
            409: "Конфликт (409): " + (description or "запись связана с другими объектами либо уже существует"),
            412: "Конфликт ревизий (412): запись изменена другим клиентом. Обновите список; ваши данные не перезаписаны.",
            422: "Ошибка проверки данных (422): " + (description or "проверьте заполнение формы"),
            428: "Не указана ревизия (428). Обновите запись перед изменением.",
            503: "Хранилище временно недоступно (503). Проверьте backend и Docker",
        }
        return ApiError(known.get(error.code, f"Сервер вернул HTTP {error.code}"),
                        status=error.code, code=code)

    def _request(self, path: str, method: str = "GET",
                 payload: dict[str, Any] | None = None, revision: int | None = None,
                 *, max_response_bytes: int = 1024 * 1024, require_etag: bool = False,
                 idempotency_key: str | None = None) -> dict[str, Any]:
        if not 1 <= max_response_bytes <= 32 * 1024 * 1024:
            raise ValueError("Invalid API response limit")
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        if idempotency_key is not None:
            from uuid import UUID
            headers["Idempotency-Key"] = str(UUID(idempotency_key))
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if revision is not None:
            if not isinstance(revision, int) or revision < 1:
                raise ValueError("Требуется положительная ревизия записи")
            headers["If-Match"] = f'"rev-{revision}"'
        request = Request(
            f"{self.base_url}/api/v1{path}",
            data=(json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None
                  else b"" if method == "POST" else None),
            method=method, headers=headers,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                if response.status == 204:
                    return {}
                etag = response.headers.get('ETag') if require_etag else None
                raw = response.read(max_response_bytes + 1)
        except HTTPError as exc:
            with exc:
                raise self._failure(exc) from None
        except (URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as exc:
            # No URLs or Authorization header/token appear in error messages.
            raise ApiError(
                f"Не удалось подключиться к backend: {type(exc).__name__}. Проверьте адрес и запуск сервера"
            ) from None
        if len(raw) > max_response_bytes:
            raise ApiError("Ответ API превышает 1 МиБ" if max_response_bytes == 1024 * 1024
                           else "Ответ API превышает допустимый размер")
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError("Сервер вернул некорректный JSON") from None
        if not isinstance(value, dict):
            raise ApiError("Неверный формат ответа API")
        if require_etag and (type(value.get("revision")) is not int or value["revision"] < 1
                             or etag != f'"rev-{value["revision"]}"'):
            raise ApiError("ETag не соответствует revision; обновите данные", 409, "CLIENT_READ_CONFLICT")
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

    @staticmethod
    def _page(result: dict[str, Any]) -> dict[str, Any]:
        if (not isinstance(result.get("items"), list) or
                not all(isinstance(x, dict) for x in result["items"]) or
                not isinstance(result.get("total"), int) or
                not isinstance(result.get("offset"), int) or
                not isinstance(result.get("limit"), int)):
            raise ApiError("Страница каталога не соответствует REST-контракту")
        return result

    @staticmethod
    def _query(**values: Any) -> str:
        arguments = {k: v for k, v in values.items() if v is not None and v != ""}
        return "?" + urlencode(arguments)

    @staticmethod
    def _etag(record: dict[str, Any]) -> int:
        revision = record.get("revision")
        if not isinstance(revision, int) or revision < 1:
            raise ApiError("В ответе нет корректной ревизии записи")
        return revision

    def list_domains(self, *, limit: int = 20, offset: int = 0,
                     q: str = "", sort: str = "name") -> dict[str, Any]:
        return self._page(self._request("/domains" + self._query(
            limit=limit, offset=offset, q=q, sort=sort,
        )))

    def list_projects(self, *, limit: int = 20, offset: int = 0, q: str = "",
                      sort: str = "name", domain_id: str = "") -> dict[str, Any]:
        return self._page(self._request("/projects" + self._query(
            limit=limit, offset=offset, q=q, sort=sort, domain_id=domain_id,
        )))

    def list_classes(self, project_id: str, *, limit: int = 20, offset: int = 0,
                     q: str = "", sort: str = "code", include_inactive: bool = False) -> dict[str, Any]:
        return self._page(self._request(
            f"/projects/{project_id}/classes" + self._query(
                limit=limit, offset=offset, q=q, sort=sort,
                include_inactive=str(include_inactive).lower(),
            ),
        ))

    def _all(self, listing: Any, **options: Any) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        while True:
            page = listing(limit=100, offset=len(result), **options)
            result.extend(page["items"])
            if len(result) >= page["total"]:
                return result
            if not page["items"]:
                raise ApiError("Сервер вернул неполную страницу каталога")

    def all_domains(self) -> list[dict[str, Any]]:
        return self._all(self.list_domains)

    def all_classes(self, project_id: str) -> list[dict[str, Any]]:
        return self._all(self.list_classes, project_id=project_id, include_inactive=True)

    def all_projects(self) -> list[dict[str, Any]]:
        return self._all(self.list_projects)

    def get_domain(self, domain_id: str) -> dict[str, Any]:
        return self._request(f"/domains/{domain_id}")

    def create_domain(self, values: dict[str, Any]) -> dict[str, Any]:
        return self._request("/domains", "POST", values)

    def patch_domain(self, domain_id: str, values: dict[str, Any], revision: int) -> dict[str, Any]:
        return self._request(f"/domains/{domain_id}", "PATCH", values, revision)

    def delete_domain(self, domain_id: str, revision: int) -> dict[str, Any]:
        return self._request(f"/domains/{domain_id}", "DELETE", revision=revision)

    def get_project(self, project_id: str) -> dict[str, Any]:
        return self._request(f"/projects/{project_id}")

    def create_project(self, values: dict[str, Any]) -> dict[str, Any]:
        return self._request("/projects", "POST", values)

    def patch_project(self, project_id: str, values: dict[str, Any], revision: int) -> dict[str, Any]:
        return self._request(f"/projects/{project_id}", "PATCH", values, revision)

    def delete_project(self, project_id: str, revision: int) -> dict[str, Any]:
        return self._request(f"/projects/{project_id}", "DELETE", revision=revision)

    def get_class(self, class_id: str) -> dict[str, Any]:
        return self._request(f"/classes/{class_id}")

    def create_class(self, project_id: str, values: dict[str, Any]) -> dict[str, Any]:
        return self._request(f"/projects/{project_id}/classes", "POST", values)

    def patch_class(self, class_id: str, values: dict[str, Any], revision: int) -> dict[str, Any]:
        return self._request(f"/classes/{class_id}", "PATCH", values, revision)

    def archive_class(self, class_id: str, revision: int) -> dict[str, Any]:
        return self._request(f"/classes/{class_id}", "DELETE", revision=revision)
