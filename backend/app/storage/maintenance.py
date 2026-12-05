"""Read-only offline maintenance and drift-aware online integrity reports."""
from contextlib import contextmanager
from app.storage.canonical_backup import BackupWriter, BackupError, require, canonical
from app.storage.inventory import Inventory


def scan(backend, *, writer=None, checkpoint=lambda: None, require_terminal=True):
    from sqlalchemy.exc import SQLAlchemyError
    from botocore.exceptions import BotoCoreError, ClientError
    inv=Inventory(writer,checkpoint,require_terminal=require_terminal)
    try:
        if hasattr(backend,"engine"):
            from app.storage.sql.inventory import scan_sql
            scan_sql(backend,inv)
        else:
            from app.storage.s3.inventory import scan_s3
            scan_s3(backend,inv)
    except BackupError as exc:
        inv.issue(exc.code)
        if exc.code in ("SOURCE_CHANGED","S3_INVENTORY_LIMIT","RECORD_MEMORY_LIMIT","S3_PAGINATION"):
            inv.inconclusive=True
    except (SQLAlchemyError,BotoCoreError,ClientError):
        inv.inconclusive=True
        inv.issue("SOURCE_UNAVAILABLE")
    return inv


def stable(a,b):
    return all(a[k]==b[k] for k in ("status","source_sha256","physical_sha256",
                                    "physical_count","issue_counts","issues"))


def compare_ram(inv,state):
    """Compare primary S3 indexes without reading through their caches.

    Copy/hash only metadata under the shared writer lock. Never hold that
    lock during the executor checkpoint or network I/O.
    """
    from hashlib import sha256
    from app.jobs.records import encode
    from app.storage.s3.annotation_repository import _digest
    from app.storage.canonical_graph import project
    from app.storage.s3.dataset_v2_documents import make_locator
    catalog=state.catalog
    assets=state.assets._repository
    annotations=state.annotations
    datasets=state.datasets
    jobs=state.jobs
    def check(kind,actual,expected):
        if actual!=expected:
            inv.issue("RAM_INDEX_MISMATCH",kind)
    def dig(row):
        return sha256(canonical(row)).hexdigest()
    with catalog.writer_lock:
        for kind,rows in catalog._records.items():
            check(kind,{key:dig(row) for key,row in rows.items()},
                  {key.rsplit("/",1)[-1][:-5]:digest for key,digest in inv.raw_digests.items()
                   if key.startswith(f"records/{kind}/")})
        check("assets",{key:dig(row) for key,row in assets._assets.items()},
              {key.rsplit("/",1)[-1][:-5]:digest for key,digest in inv.raw_digests.items()
               if key.startswith("records/assets/")})
        check("asset_links",{f"records/asset_links/{pid}/{aid}.json":dig(row)
                             for (pid,aid),row in assets._links.items()},
              {key:digest for key,digest in inv.raw_digests.items() if key.startswith("records/asset_links/")})
        check("asset_sha_index",assets._sha_ids,
              {row["facts"]["sha256"]:aid for aid,row in assets._assets.items()})
        check("annotation_sets",{str(key):dig(row) for key,row in annotations._sets.items()},
              {key.rsplit("/",1)[-1][:-5]:digest for key,digest in inv.raw_digests.items()
               if key.startswith("records/annotation_sets/")})
        # Revision digests use the repository's exact canonical serializer.
        check("annotation_revision_ids",{str(key) for key in annotations._revisions},
              set(inv.records["annotation_revisions"]))
        for rid,row in inv.records["annotation_revisions"].items():
            from uuid import UUID
            cached=annotations._revisions.get(UUID(rid))
            raw={**row,"schema_version":1,"image_label_count":len(row["image_labels"]),
                 "object_count":len(row["objects"])}
            # Canonical backup normalizes UTC precision. Durable hash already
            # recorded before normalization, using the same JSON encoder.
            check("annotation_revision",cached[1] if cached else None,
                  inv.raw_digests.get(f"records/annotation_revisions/{rid}.json"))
        check("datasets",{str(key):project("datasets",row) for key,row in datasets._rows.items()},
              inv.records["datasets"])
        if hasattr(datasets,"_locators"):
            check("dataset_version_ids",{str(key) for key in datasets._locators},set(inv.records["dataset_versions"]))
            for loc in datasets._locators.values():
                path=f"{datasets.documents.base()}/version-heads/{loc['dataset_id']}/{loc['version_no']:010d}.json"
                check("dataset_locator",dig(loc),inv.raw_digests.get(path))
        else:
            check("dataset_documents",{str(key):dig(row) for key,row in datasets._rows.items()},
                  {key.rsplit("/",1)[-1][:-5]:digest for key,digest in inv.raw_digests.items()
                   if key.startswith("records/datasets/")})
        check("jobs",{str(key):encode(job) for key,job in jobs._jobs.items()},inv.records["jobs"])


def integrity(backend, *, state=None, checkpoint=lambda: None):
    # Two independent read-only views. Normal online revision/job drift must
    # not produce a false PASS. The diagnostic job's own progress is unchanged
    # until the report has been built; its later completion is outside the view.
    online=state is not None
    first=scan(backend,checkpoint=checkpoint,require_terminal=not online)
    a=first.report()
    second=scan(backend,checkpoint=checkpoint,require_terminal=not online)
    b=second.report()
    if not stable(a,b):
        second.inconclusive=True
        second.issue("SOURCE_CHANGED")
    elif online and not hasattr(backend,"engine") and b["status"]=="pass":
        compare_ram(second,state)
        # A writer may have changed RAM after the second physical scan.
        # Confirm a mismatch against a fresh read before treating it as damage.
        if any(x["code"]=="RAM_INDEX_MISMATCH" for x in second.issues):
            third=scan(backend,checkpoint=checkpoint,require_terminal=False)
            if not stable(b,third.report()):
                third.inconclusive=True
                third.issue("SOURCE_CHANGED")
                second=third
    result=second.report()
    result["mode"]="online" if online else "offline"
    result["consistency"]="two_read_views"
    return result


def export_backup(backend,output,*,offline_confirmed=False,checkpoint=lambda: None):
    # Caller owns the administrative exclusion of all source writers,
    # including remote S3 clients and multiple backend processes.
    require(offline_confirmed is True,"OFFLINE_CONFIRMATION_REQUIRED")
    with BackupWriter(output,source_version=1,checkpoint=checkpoint) as writer:
        first=scan(backend,writer=writer,checkpoint=checkpoint)
        a=first.report()
        require(a["status"]=="pass","SOURCE_INTEGRITY_FAILED")
        b=scan(backend,checkpoint=checkpoint).report()
        require(stable(a,b),"SOURCE_CHANGED")
        result=writer.finish()
        return result,a
