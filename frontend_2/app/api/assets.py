"""Stage 3-G: HTTP-only Asset transport for PySide6 (no Qt, SQL or S3).

Multipart upload and original download are streamed; thumbnails are bounded.
"""
from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
import secrets
import socket
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import UUID

from frontend_2.app.api.client import ApiClient, ApiError

CHUNK = 1024 * 1024
MIMES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".tif": "image/tiff", ".tiff": "image/tiff", ".webp": "image/webp"}


def valid_id(value: str) -> str:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        raise ApiError("Неверный идентификатор проекта или изображения") from None


def list_assets(client: ApiClient, *, project_id: str = "", q: str = "",
                mime_type: str = "", sort: str = "-created_at",
                offset: int = 0, limit: int = 20) -> dict:
    path = f"/projects/{valid_id(project_id)}/assets" if project_id else "/assets"
    # The REST API treats omitted optional filters as "all", but rejects
    # explicit mime_type="" with INVALID_MIME_FILTER (HTTP 422).
    # Never serialize blank filters; keep every supplied real filter.
    params = {"limit": limit, "offset": offset, "sort": sort}
    if q:
        params["q"] = q
    if mime_type:
        params["mime_type"] = mime_type
    result = client._page(client._request(path + "?" + urlencode(params)))
    for item in result["items"]:
        if not isinstance(item.get("asset"), dict):
            raise ApiError("Неверный формат списка изображений")
    return result


def preview(client: ApiClient, asset_id: str) -> bytes:
    url = f"{client.base_url}/api/v1/assets/{valid_id(asset_id)}/thumbnail"
    try:
        with urlopen(Request(url, headers={"Authorization": f"Bearer {client.token}"}),
                     timeout=client.timeout) as response:
            if response.headers.get_content_type() != "image/webp":
                raise ApiError("Backend вернул не WebP-превью")
            raw = response.read(4 * CHUNK + 1)
    except HTTPError as exc:
        with exc:
            raise client._failure(exc) from None
    except (OSError, URLError, TimeoutError):
        raise ApiError("Не удалось скачать превью") from None
    if not raw or len(raw) > 4 * CHUNK:
        raise ApiError("Превью пустое или превышает 4 МиБ")
    return raw


def previews(client: ApiClient, asset_ids: list[str]) -> dict[str, bytes]:
    images = {}
    for aid in asset_ids[:100]:
        try:
            images[aid] = preview(client, aid)
        except ApiError:
            continue
    return images


def download_original(client: ApiClient, asset_id: str, destination: str,
                      sha256: str, byte_size: int) -> dict:
    """Download into a temp sibling, validate SHA/length, then atomic replace."""
    dest = Path(destination).resolve()
    if not dest.parent.is_dir() or byte_size <= 0 or len(sha256) != 64:
        raise ApiError("Неверные параметры сохранения оригинала")
    url = f"{client.base_url}/api/v1/assets/{valid_id(asset_id)}/file"
    temp: Path | None = None
    hasher = hashlib.sha256()
    size = 0
    try:
        with urlopen(Request(url, headers={"Authorization": f"Bearer {client.token}"}),
                     timeout=client.timeout) as response:
            fd, name = tempfile.mkstemp(prefix=".idm-asset-", suffix=".part",
                                        dir=str(dest.parent))
            temp = Path(name)
            with os.fdopen(fd, "wb") as output:
                while block := response.read(CHUNK):
                    size += len(block)
                    if size > byte_size:
                        raise ApiError("Размер оригинала превышает заявленный")
                    hasher.update(block)
                    output.write(block)
        if size != byte_size or hasher.hexdigest() != sha256:
            raise ApiError("SHA-256 или размер оригинала не совпадает")
        os.replace(temp, dest)
        temp = None
        return {"path": str(dest), "bytes": size}
    except HTTPError as exc:
        with exc:
            raise client._failure(exc) from None
    except (OSError, URLError, TimeoutError):
        raise ApiError("Не удалось сохранить оригинал") from None
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def upload(client: ApiClient, project_id: str, filenames: list[str]) -> dict:
    """Stream multipart with Content-Length, never buffering source images."""
    if not 1 <= len(filenames) <= 100:
        raise ApiError("Для загрузки выберите от 1 до 100 файлов")
    paths = [Path(name).resolve() for name in filenames]
    boundary = "idm-" + secrets.token_hex(16)
    entries = []
    size = 0
    for path in paths:
        mime = MIMES.get(path.suffix.casefold())
        if not path.is_file() or mime is None:
            raise ApiError(f"Недоступный файл или формат: {path.name}")
        length = path.stat().st_size
        if not 0 < length <= 128 * CHUNK:
            raise ApiError(f"Файл пустой или превышает 128 МиБ: {path.name}")
        if any(c in path.name for c in ('"', "\r", "\n", "\\")):
            raise ApiError("Неподдерживаемые символы в имени файла")
        field = "file" if len(paths) == 1 else "files"
        head = (f'--{boundary}\r\nContent-Disposition: form-data; '
                f'name="{field}"; filename="{path.name}"\r\n'
                f'Content-Type: {mime}\r\n\r\n').encode("utf-8")
        size += len(head) + length + 2
        entries.append((path, head))
    tail = f"--{boundary}--\r\n".encode("ascii")
    size += len(tail)
    if size > 512 * CHUNK:
        raise ApiError("Загрузка превышает лимит пачки 512 МиБ")
    pid = valid_id(project_id)
    parsed = urlsplit(client.base_url)
    connection = (
        http.client.HTTPSConnection if parsed.scheme == "https"
        else http.client.HTTPConnection
    )(parsed.hostname, parsed.port, timeout=max(client.timeout, 30))
    route = (f"/api/v1/projects/{pid}/assets" +
             ("/batch" if len(paths) > 1 else ""))
    try:
        connection.putrequest("POST", route)
        connection.putheader("Authorization", f"Bearer {client.token}")
        connection.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        connection.putheader("Content-Length", str(size))
        connection.endheaders()
        for path, head in entries:
            connection.send(head)
            with path.open("rb") as stream:
                while chunk := stream.read(CHUNK):
                    connection.send(chunk)
            connection.send(b"\r\n")
        connection.send(tail)
        result = connection.getresponse()
        raw = result.read(CHUNK + 1)
        if len(raw) > CHUNK:
            raise ApiError("Ответ загрузки превышает 1 МиБ")
        if result.status >= 400:
            raise client._failure(HTTPError(
                route, result.status, result.reason, result.headers, io.BytesIO(raw),
            ))
        payload = json.loads(raw)
        if not isinstance(payload, dict) or (
                len(paths) > 1 and not isinstance(payload.get("items"), list)) or (
                len(paths) == 1 and not isinstance(payload.get("asset"), dict)):
            raise ApiError("Некорректный ответ загрузки")
        return payload
    except ApiError:
        raise
    except (OSError, TimeoutError, socket.timeout, http.client.HTTPException):
        raise ApiError("Загрузка прервана или backend недоступен") from None
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        raise ApiError("Backend вернул некорректный JSON после загрузки") from None
    finally:
        connection.close()
