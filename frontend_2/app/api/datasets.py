"""Stage 5 REST v1 transport. No Qt or provider dependencies."""
from frontend_2.app.api.assets import valid_id
from frontend_2.app.api.client import ApiError

SPLITS = ("train", "val", "test", "unassigned")
MAX_RESPONSE = 32 * 1024 * 1024


def _ds(identifier):
    return f"/datasets/{valid_id(identifier)}"


def _ver(identifier):
    return f"/dataset-versions/{valid_id(identifier)}"


def _record(client, path, method="GET", payload=None):
    return client._request(path, method, payload, require_etag=True, max_response_bytes=MAX_RESPONSE)


def _conflict(message):
    return ApiError(message, 409, "CLIENT_READ_CONFLICT")


def _check(cancel):
    if cancel is not None and cancel.is_set():
        raise ApiError("Чтение отменено")


def _all(client, path, *, revision=None, cancel=None, **query):
    rows, seen, total = [], set(), None
    while True:
        _check(cancel)
        url = path + client._query(limit=100, offset=len(rows), **query)
        page = client._page(_record(client, url) if revision is not None else client._request(url))
        if (page["offset"] != len(rows) or (total is not None and total != page["total"])
                or (revision is not None and page.get("revision") != revision)):
            raise _conflict("Список изменился при чтении страниц")
        total = page["total"]
        for item in page["items"]:
            identifier = item["asset_id" if revision is not None else "id"]
            if identifier in seen:
                raise _conflict("Повтор записи при чтении страниц")
            seen.add(identifier)
            rows.append(item)
        if len(rows) == total:
            _check(cancel)
            return rows
        if not page["items"] or len(rows) > total:
            raise _conflict("Некорректная страница")


def list_datasets(client, pid, archived=False, cancel=None):
    return _all(client, f"/projects/{valid_id(pid)}/datasets", include_archived=str(archived).lower(), cancel=cancel)


def list_versions(client, did, cancel=None):
    return _all(client, _ds(did) + "/versions", cancel=cancel)


def get_dataset(client, did):
    return _record(client, _ds(did))


def get_version(client, vid):
    return _record(client, _ver(vid))


def create_dataset(client, pid, name, description):
    return _record(client, f"/projects/{valid_id(pid)}/datasets", "POST",
                   {"name": name, "description": description})


def edit_dataset(client, dataset, name, description):
    return _record(client, _ds(dataset["id"]), "PATCH",
                   {"expected_revision": dataset["revision"], "name": name, "description": description})


def archive_dataset(client, dataset):
    return client._request(_ds(dataset["id"]) + client._query(expected_revision=dataset["revision"]), "DELETE")


def create_draft(client, dataset):
    return _record(client, _ds(dataset["id"]) + "/versions", "POST",
                   {"expected_revision": dataset["revision"]})


def read_items(client, version, cancel=None):
    return _all(client, _ver(version["id"]) + "/items", revision=version["revision"], cancel=cancel)


def save_items(client, version, items):
    return _record(client, _ver(version["id"]) + "/items", "PUT",
                   {"expected_revision": version["revision"], "items": items})


def auto_split(client, version, train, val, test, seed):
    return _record(client, _ver(version["id"]) + "/split", "POST",
                   {"expected_revision": version["revision"], "train": train, "val": val, "test": test, "seed": seed})


def validate(client, version, allow):
    return _record(client, _ver(version["id"]) + "/validate", "POST",
                   {"expected_revision": version["revision"], "allow_unannotated": allow})


def publish(client, vid, command):
    return _record(client, _ver(vid) + "/publish", "POST", command)


def stats(client, vid):
    return _record(client, _ver(vid) + "/stats")


def snapshot(client, pid, did, archived=False, preferred=None, cancel=None):
    _check(cancel)
    dataset = get_dataset(client, did)
    if dataset["project_id"] != pid:
        raise _conflict("Датасет принадлежит другому проекту")
    include = archived or bool(dataset["deleted_at"])
    versions = list_versions(client, did, cancel)
    datasets = list_datasets(client, pid, include, cancel)
    selected = (next((v for v in versions if v["id"] == preferred), None)
                or next((v for v in versions if v["state"] == "draft"), None)
                or next(iter(versions), None))
    version, items, summary = None, [], None
    if selected:
        _check(cancel)
        version = get_version(client, selected["id"])
        if version["revision"] != selected["revision"] or version["dataset_id"] != did:
            raise _conflict("Версия изменилась при чтении")
        items = read_items(client, version, cancel)
        summary = stats(client, version["id"])
        if (summary["revision"], summary["version_id"], summary["state"]) != (
                version["revision"], version["id"], version["state"]):
            raise _conflict("Статистика относится к другой ревизии")
    _check(cancel)
    if get_dataset(client, did)["revision"] != dataset["revision"]:
        raise _conflict("Датасет изменился при чтении")
    _check(cancel)
    return dict(dataset=dataset, datasets=datasets, versions=versions, version=version,
                items=items, stats=summary, archived=include)
