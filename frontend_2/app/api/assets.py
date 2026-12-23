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
from frontend_2.app.api.transfer import TransferControl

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
                offset: int = 0, limit: int = 20,
                created_from: str = "", created_to: str = "",
                class_id: str = "", annotation_state: str = "",
                include_annotation_summary: bool = False) -> dict:
    path = f"/projects/{valid_id(project_id)}/assets" if project_id else "/assets"
    # The REST API treats omitted optional filters as "all", but rejects
    # explicit mime_type="" with INVALID_MIME_FILTER (HTTP 422).
    # Never serialize blank filters; keep every supplied real filter.
    params = {"limit": limit, "offset": offset, "sort": sort}
    if q:
        params["q"] = q
    if mime_type:
        params["mime_type"] = mime_type
    if created_from:
        params["created_from"] = created_from
    if created_to:
        params["created_to"] = created_to
    if class_id:
        params["class_id"] = valid_id(class_id)
    if annotation_state:
        params["annotation_state"] = annotation_state
    if include_annotation_summary:
        params["include_annotation_summary"] = "true"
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


def display(client: ApiClient, asset: dict) -> bytes:
    """Full-resolution display PNG, fetched off the GUI thread."""
    url = f"{client.base_url}/api/v1/assets/{valid_id(asset['id'])}/display"
    pixels = int(asset["width"]) * int(asset["height"])
    if not 0 < pixels <= 80_000_000:
        raise ApiError("Размер изображения превышает лимит просмотра")
    limit = pixels * 4 + 4 * CHUNK
    try:
        with urlopen(Request(url, headers={"Authorization": f"Bearer {client.token}"}),
                     timeout=client.timeout) as response:
            if response.headers.get_content_type() != "image/png":
                raise ApiError("Backend вернул не PNG для просмотра")
            raw = response.read(limit + 1)
    except HTTPError as exc:
        with exc:
            raise client._failure(exc) from None
    except (OSError, URLError, TimeoutError):
        raise ApiError("Не удалось загрузить полноразмерное изображение") from None
    if not raw or len(raw) > limit:
        raise ApiError("Некорректный размер изображения для просмотра")
    return raw


def memberships(client: ApiClient, asset_id: str) -> list[dict]:
    items = []
    while True:
        result = client._request(f"/assets/{valid_id(asset_id)}/memberships?limit=100&offset={len(items)}")
        rows = result.get("items")
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ApiError("Некорректный список принадлежностей")
        items.extend(rows)
        if not rows or len(items) >= result.get("total", len(items)):
            return items


def attach(client: ApiClient, project_id: str, asset_id: str) -> dict:
    return client._request(f"/projects/{valid_id(project_id)}/assets/{valid_id(asset_id)}", "POST", {})


def detach(client: ApiClient, project_id: str, asset_id: str) -> dict:
    return client._request(f"/projects/{valid_id(project_id)}/assets/{valid_id(asset_id)}", "DELETE")


def get_metadata(client: ApiClient, asset_id: str) -> dict:
    return client._request(f"/assets/{valid_id(asset_id)}/metadata")


def save_metadata(client: ApiClient, asset_id: str, description: str | None, revision: int) -> dict:
    return client._request(f"/assets/{valid_id(asset_id)}", "PATCH",
                           {"description": description}, revision=revision)


def check_integrity(client: ApiClient, asset_id: str) -> dict:
    return client._request(f"/assets/{valid_id(asset_id)}/integrity")


def previews(client: ApiClient, asset_ids: list[str]) -> dict[str, bytes]:
    images = {}
    for aid in asset_ids[:100]:
        try:
            images[aid] = preview(client, aid)
        except ApiError:
            continue
    return images


def download_original(client: ApiClient, asset_id: str, destination: str,
                      sha256: str, byte_size: int,
                      cancel: TransferControl | None = None) -> dict:
    """Download to a sibling .part, cancel real socket I/O, verify SHA before replace."""
    return download_verified(client, f"/api/v1/assets/{valid_id(asset_id)}/file", destination,
                             sha256, byte_size, cancel)


def download_verified(client, route, destination, sha256, byte_size, cancel=None, *, no_replace=False):
    """Internal fixed-route binary transfer; no redirect or unverified publication."""
    dest = Path(destination).absolute()
    if no_replace and (dest.exists() or dest.is_symlink()):
        raise ApiError("Файл уже существует; выберите другое имя")
    if not no_replace:
        dest = dest.resolve()
    if not dest.parent.is_dir() or byte_size <= 0 or len(sha256) != 64:
        raise ApiError("Неверные параметры сохранения оригинала")
    control = cancel or TransferControl()
    control.check()
    parsed = urlsplit(client.base_url)
    connection = (
        http.client.HTTPSConnection if parsed.scheme == "https"
        else http.client.HTTPConnection
    )(parsed.hostname, parsed.port, timeout=max(1.0, client.timeout))
    temp: Path | None = None
    response = None
    hasher = hashlib.sha256()
    size = 0
    try:
        control.bind(connection)
        control.check()
        connection.request("GET", route, headers={
            "Authorization": f"Bearer {client.token}",
            "Connection": "close",
        })
        control.track_socket(connection)
        control.wait_for_body_data(idle_seconds=max(1.0, client.timeout))
        response = connection.getresponse()
        control.check()
        if response.status != 200:
            raw = response.read(65536)
            raise client._failure(HTTPError(
                route, response.status, response.reason, response.headers, io.BytesIO(raw),
            ))
        # Reject a server-declared size different from catalog metadata before
        # opening the destination temp file. Supports chunked replies (None).
        if response.length is not None and response.length != byte_size:
            raise ApiError("Длина HTTP-оригинала не совпадает с каталогом")
        if no_replace and (response.length != byte_size or response.headers.get("X-Content-SHA256") != sha256):
            raise ApiError("Заголовки артефакта не совпадают с заданием")
        fd, name = tempfile.mkstemp(prefix=".idm-job-" if no_replace else ".idm-asset-", suffix=".part",
                                    dir=str(dest.parent))
        temp = Path(name)
        with os.fdopen(fd, "wb") as output:
            while True:
                control.check()
                # A fixed Content-Length response closes HTTPResponse.fp as
                # soon as the final byte is consumed. Never select() on the
                # subsequently closed socket merely to ask for another EOF.
                if response.isclosed():
                    break
                control.mark_reading_body()
                control.wait_for_body_data(idle_seconds=max(1.0, client.timeout))
                # read(CHUNK) waits for a full 1 MiB block on Content-Length
                # responses even if the peer delivered just 1 KiB. read1()
                # gives back available data after one raw recv, allowing
                # cancellation checks between short network fragments.
                block = response.read1(CHUNK)
                control.check()
                if not block:
                    break
                size += len(block)
                if size > byte_size:
                    raise ApiError("Размер оригинала превышает заявленный")
                hasher.update(block)
                output.write(block)
        control.check()
        if size != byte_size or hasher.hexdigest() != sha256:
            raise ApiError("SHA-256 или размер оригинала не совпадает")
        control.check()
        if no_replace:
            # Atomic publication without overwrite, including a racing creator.
            # On filesystems without hard links, fail closed.
            os.link(temp, dest)
            temp.unlink()
        else:
            os.replace(temp, dest)
        temp = None
        return {"path": str(dest), "bytes": size}
    except ApiError:
        raise
    except (socket.timeout, TimeoutError):
        control.check()
        raise ApiError("Тайм-аут скачивания оригинала", code="TRANSFER_TIMEOUT") from None
    except (OSError, URLError, http.client.HTTPException, ValueError):
        control.check()
        raise ApiError("Не удалось сохранить оригинал") from None
    finally:
        if response is not None:
            try:
                response.close()
            except OSError:
                pass
        control.release(connection)
        connection.close()
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def upload(client: ApiClient, project_id: str, filenames: list[str],
           cancel: TransferControl | None = None) -> dict:
    """Stream multipart with Content-Length, never buffering source images."""
    control = cancel or TransferControl()
    control.check()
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
    )(parsed.hostname, parsed.port, timeout=max(1.0, client.timeout))
    route = (f"/api/v1/projects/{pid}/assets" +
             ("/batch" if len(paths) > 1 else ""))
    try:
        control.bind(connection)
        control.check()
        connection.putrequest("POST", route)
        connection.putheader("Authorization", f"Bearer {client.token}")
        connection.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        connection.putheader("Content-Length", str(size))
        connection.putheader("Connection", "close")
        connection.endheaders()
        control.track_socket(connection)
        control.check()
        for path, head in entries:
            control.check()
            connection.send(head)
            with path.open("rb") as stream:
                while chunk := stream.read(CHUNK):
                    control.check()
                    connection.send(chunk)
            connection.send(b"\r\n")
        control.check()
        connection.send(tail)
        control.wait_for_body_data(idle_seconds=max(1.0, client.timeout))
        result = connection.getresponse()
        control.check()
        try:
            raw = result.read(CHUNK + 1)
        finally:
            result.close()
        control.check()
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
        control.check()
        return payload
    except ApiError:
        raise
    except (socket.timeout, TimeoutError):
        control.check()
        raise ApiError("Тайм-аут загрузки", code="TRANSFER_TIMEOUT") from None
    except (OSError, http.client.HTTPException):
        control.check()
        raise ApiError("Загрузка прервана или backend недоступен") from None
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        raise ApiError("Backend вернул некорректный JSON после загрузки") from None
    finally:
        control.release(connection)
        connection.close()
