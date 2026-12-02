"""HTTP-only Stage 4 annotations. Larger bounds apply only to revision JSON."""
from frontend_2.app.api.assets import valid_id
from frontend_2.app.api.client import ApiClient

MAX_REVISION_RESPONSE = 32 * 1024 * 1024


def _all(client, path):
    rows = []
    while True:
        page = client._page(client._request(path + client._query(limit=100, offset=len(rows))))
        rows.extend(page["items"])
        if len(rows) >= page["total"]:
            return rows
        if not page["items"]:
            raise ValueError("Incomplete annotation page")


def list_sets(client: ApiClient, project_id, asset_id):
    return _all(client, f"/projects/{valid_id(project_id)}/assets/{valid_id(asset_id)}/annotation-sets")


def create_set(client: ApiClient, project_id, asset_id, name, task_kind):
    return client._request("/annotation-sets", "POST", {
        "project_id": valid_id(project_id), "asset_id": valid_id(asset_id),
        "name": name, "task_kind": task_kind,
    })


def get_set(client: ApiClient, set_id):
    return client._request(f"/annotation-sets/{valid_id(set_id)}")


def list_revisions(client: ApiClient, set_id):
    return _all(client, f"/annotation-sets/{valid_id(set_id)}/revisions")


def get_revision(client: ApiClient, revision_id):
    return client._request(f"/annotation-revisions/{valid_id(revision_id)}",
                           max_response_bytes=MAX_REVISION_RESPONSE)


def save_revision(client: ApiClient, set_id, payload):
    return client._request(f"/annotation-sets/{valid_id(set_id)}/revisions", "POST", payload,
                           max_response_bytes=MAX_REVISION_RESPONSE)
