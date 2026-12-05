"""Durable jobs REST transport, independent of Qt and provider."""
from frontend_2.app.api.assets import valid_id, download_verified
from frontend_2.app.api.client import ApiError


def _path(job_id):
    return "/jobs/" + valid_id(job_id)


def list_jobs(client, offset=0, state=""):
    return client._page(client._request("/jobs"+client._query(limit=20,offset=offset,state=state)))


def get_job(client, job_id):
    return client._request(_path(job_id),require_etag=True)


def admit(client, pending):
    path=("/dataset-versions/"+valid_id(pending["version_id"])+"/exports"
          if "version_id" in pending else "/admin/integrity-check")
    return client._request(path,"POST",pending.get("command"),
                           require_etag=True,idempotency_key=pending["key"])


def mutate(client, job, action):
    if action not in ("cancel","retry"):
        raise ValueError("Unknown job action")
    return client._request(_path(job["id"])+"/"+action,"POST",
                           {"expected_revision":job["revision"]},require_etag=True)


def detail(client, job, offset=0):
    suffix="/issues" if job["kind"]=="integrity_check" else "/export-summary"
    return client._page(client._request(_path(job["id"])+suffix+client._query(limit=20,offset=offset),
                                        max_response_bytes=4*1024*1024))


def download(client, job, destination, cancel=None):
    import re
    artifact=job.get("artifact")
    if (job["state"]!="completed" or not artifact or type(artifact.get("byte_size")) is not int
            or artifact["byte_size"]<=0 or not re.fullmatch("[a-f0-9]{64}",artifact.get("sha256",""))):
        raise ApiError("Артефакт недоступен")
    return download_verified(client,"/api/v1"+_path(job["id"])+"/download",destination,
                             artifact["sha256"],artifact["byte_size"],cancel,no_replace=True)
